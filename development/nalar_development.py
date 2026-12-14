#!/usr/bin/env python3
"""NALAR Development Hub.

Auto-discovers ecosystem applications across /workspace, /data/t3/projects,
and NALAR's SQLite state (read-only), pulls Git feature history, probes live
HTTPS/SSL endpoints for errors, and exposes a hybrid 6-column Kanban board:
- Public read-only view at /development
- Authelia 2FA-protected edits/drag-and-drop/notes at /development/api/admin/*
"""

import argparse
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "v1.0.0"
HERE = Path(__file__).resolve().parent

COLUMNS = [
    {
        "id": "brainstorm",
        "title": "Brainstorming & Ide",
        "short": "Brainstorm",
        "accent": "sky",
        "description": "Riset awal, eksplorasi konsep, dan bank ide sebelum masuk desain UI.",
    },
    {
        "id": "ui_design",
        "title": "Desain UI",
        "short": "Desain UI",
        "accent": "teal",
        "description": "Pembuatan blueprint visual, DESIGN.md, dan komposisi antarmuka.",
    },
    {
        "id": "development",
        "title": "Development",
        "short": "Development",
        "accent": "emerald",
        "description": "Implementasi fitur inti, integrasi API/database, dan pipeline kode.",
    },
    {
        "id": "testing",
        "title": "Testing & Audit",
        "short": "Testing",
        "accent": "amber",
        "description": "Pengujian unit/E2E, audit keamanan SOP-02, dan verifikasi UI.",
    },
    {
        "id": "production",
        "title": "Production (Live)",
        "short": "Live",
        "accent": "green",
        "description": "Aplikasi berjalan aktif di domain produksi dan lolos health check.",
    },
    {
        "id": "issue",
        "title": "Issue / Error",
        "short": "Error",
        "accent": "red",
        "description": "Layanan mengalami HTTP 5xx, error SSL/TLS, unreachable, atau run gagal.",
    },
]
VALID_STAGES = {col["id"] for col in COLUMNS}
VALID_HISTORY_KINDS = {"fitur", "perbaikan", "desain", "ide", "bug", "rilis", "keamanan"}

COMMIT_KIND_MAP = [
    (re.compile(r"^(feat|feature)(\([^)]*\))?:", re.I), "Fitur"),
    (re.compile(r"^(fix|bugfix|hotfix)(\([^)]*\))?:", re.I), "Perbaikan"),
    (re.compile(r"^(security|sec)(\([^)]*\))?:", re.I), "Keamanan"),
    (re.compile(r"^(perf)(\([^)]*\))?:", re.I), "Performa"),
    (re.compile(r"^(refactor)(\([^)]*\))?:", re.I), "Refactor"),
    (re.compile(r"^(docs|doc)(\([^)]*\))?:", re.I), "Dokumentasi"),
    (re.compile(r"^(chore|ci|build|style|test)(\([^)]*\))?:", re.I), "Maintenance"),
]

SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-[0-9A-Za-z_-]{16,}"),
    re.compile(r"ms_live_[0-9A-Za-z_-]{8,}"),
    re.compile(r"gh[pousr]_[0-9A-Za-z_]{16,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._-]{12,}", re.I),
    re.compile(r"((?:api[_-]?key|token|secret|password)\s*[:=]\s*)([^\s,;'\"]{6,})", re.I),
]

IGNORE_WORKSPACE_DIRS = {
    "karakter-jabar",
    "nalar-sop",
    "ui-references",
}

CURATED_APPS = {
    "nalar-stack": {
        "title": "NALAR Stack & Monitor",
        "tagline": "AI Coding Harness, Authelia 2FA & Provider Monitor",
        "description": "Platform orkestrasi AI coding agent NALAR di nalar.bangkit.io dengan proteksi Google Authenticator 2FA, dashboard monitor provider publik, dan Development Hub.",
        "category": "Core Platform",
        "stack": "Docker · Traefik · Authelia · Python",
        "public_url": "https://nalar.bangkit.io/monitor/",
        "default_stage": "production",
    },
    "gentra": {
        "title": "GENTRA",
        "tagline": "Generator Voice Over Natural & Studio ILM",
        "description": "Aplikasi generator voice-over Bahasa Indonesia natural, voice cloning, studio iklan layanan masyarakat, dan manajemen key vault terisolasi.",
        "category": "AI Audio & Studio",
        "stack": "React · Vite · Node.js · Docker",
        "public_url": "https://gentra.bangkit.io",
        "default_stage": "production",
    },
    "sawala": {
        "title": "SAWALA",
        "tagline": "Media Intelligence, Social Listening & Hoax Radar",
        "description": "Platform pemantauan pemberitaan media, social listening lintas kanal, penjadwalan crawl otomatis, dan deteksi topik tren harian.",
        "category": "GovComms & Intel",
        "stack": "Python · Scraper · Scheduler · Docker",
        "public_url": "https://sawala.bangkit.io",
        "default_stage": "production",
    },
    "tandang": {
        "title": "TANDANG",
        "tagline": "Tata Kelola Perjalanan Dinas & Laporan Kegiatan",
        "description": "Sistem manajemen perjalanan dinas, verifikasi SPPD, integrasi webhook WAWAR/TRK, serta penyusunan laporan kegiatan instansi.",
        "category": "GovOps & ERP",
        "stack": "Next.js · Supabase · React · Docker",
        "public_url": "https://tandang.bangkit.io",
        "default_stage": "production",
    },
    "jagat": {
        "title": "JAGAT",
        "tagline": "Jabar Asesmen & Guardrail Asset Terpadu (v2.0)",
        "description": "Platform asesmen keamanan web & guardrail aset terpadu dengan crawler, JS secret scanner, active DAST, role-diff BAC, dan asset graph.",
        "category": "Cyber Security",
        "stack": "Node.js · Security DAST · Docker",
        "public_url": "https://jagat.bangkit.io",
        "default_stage": "issue",
    },
    "rampes": {
        "title": "RAMPES",
        "tagline": "Perencanaan, Kalender Terpusat & Pelaporan TA 2027",
        "description": "Aplikasi manajemen kerja, jadwal terpusat, dan pelaporan PDF/tabel enterprise untuk perencanaan program lintas tahun anggaran.",
        "category": "GovOps & ERP",
        "stack": "React · Vite · jsPDF · Docker",
        "public_url": "https://rampes.bangkit.io",
        "default_stage": "issue",
    },
    "wawar": {
        "title": "WAWAR",
        "tagline": "Platform Publishing, Kalender Konten & Diseminasi",
        "description": "Ruang kerja publikasi dan diseminasi konten multi-kanal (IG, Threads, WhatsApp) dengan kalender konten terpadu dan auto-notifikasi.",
        "category": "Publishing & Social",
        "stack": "Node.js · Webhook · Docker",
        "public_url": "https://wawar.bangkit.io",
        "default_stage": "issue",
    },
    "parabot": {
        "title": "PARABOT",
        "tagline": "Katalog Karya, Portal Ekosistem & Orkestrasi Layanan",
        "description": "Etalase resmi karya aplikasi Bangkit Beruang Ecosystem serta endpoint katalog terstruktur untuk navigasi layanan publik.",
        "category": "Core Platform",
        "stack": "Next.js · Supabase · Tailwind · Docker",
        "public_url": "https://parabot.bangkit.io",
        "default_stage": "issue",
    },
    "donat": {
        "title": "DONAT",
        "tagline": "Download and Convert Studio Deck Multimedia",
        "description": "Aplikasi pengunduh dan konverter media dengan antarmuka studio dual-theme, estimator ukuran dinamis, dan cinema stage.",
        "category": "Media & Video",
        "stack": "Node.js · Express · Docker",
        "public_url": "https://donat.bangkit.io",
        "default_stage": "issue",
    },
    "rayi": {
        "title": "RAYI",
        "tagline": "Humas Online 24/7 Pemerintah & Integrasi TRK",
        "description": "Asisten layanan informasi kehumasan 24/7 dengan pemrosesan dokumen PDF/OCR dan integrasi webhook KOMPAK TRK.",
        "category": "GovComms & Intel",
        "stack": "Express · Tesseract · PDF · Docker",
        "public_url": "https://rayi.bangkit.io",
        "default_stage": "issue",
    },
    "waditra": {
        "title": "WADITRA",
        "tagline": "Manajemen Layanan & Database Terpadu",
        "description": "Aplikasi operasional layanan terpadu dengan skema migrasi SQL terpusat di Supabase dan deployment Docker.",
        "category": "GovOps & ERP",
        "stack": "Node.js · Supabase · Docker",
        "public_url": "https://waditra.bangkit.io",
        "default_stage": "issue",
    },
    "wangun": {
        "title": "WANGUN",
        "tagline": "NALAR UI Manager & WYSIWYG Design Blueprint Studio",
        "description": "Studio penyusun sistem desain dan kontrak MASTER.md, tokens.css, serta ui-blueprint.json berbasis 17 pustaka UI standar NALAR.",
        "category": "Design & UI",
        "stack": "React · Express · Design System · Docker",
        "public_url": "",
        "default_stage": "ui_design",
    },
    "galur": {
        "title": "GALUR",
        "tagline": "Diagram, Arsitektur & Flowchart Studio",
        "description": "Editor diagram interaktif berbasis React Flow dengan ekspor gambar/PDF serta komponen referensi standar EcosystemFooter.",
        "category": "Design & UI",
        "stack": "Next.js · React Flow · Supabase",
        "public_url": "",
        "default_stage": "testing",
    },
    "kanvas": {
        "title": "KERTAS / KANVAS",
        "tagline": "Kreasi Visual dalam Canvas & 162 Template",
        "description": "Editor desain grafis berbasis Fabric.js dengan 10 bentuk vektor, Text Inspector khusus, ekspor PDF, dan 162 template resmi.",
        "category": "Design & UI",
        "stack": "Next.js · Fabric.js · Supabase",
        "public_url": "",
        "default_stage": "ui_design",
    },
    "iki-composer": {
        "title": "IKicomposer (KOMPAK)",
        "tagline": "Penyusun Laporan IKI & Bot WhatsApp / Telegram",
        "description": "Otomasi penyusunan laporan kinerja IKI dan deck PPTX lengkap dengan onboarding bot WhatsApp 7 langkah dan alternatif bot Telegram.",
        "category": "GovOps & ERP",
        "stack": "React · Express · PptxGenJS · Docker",
        "public_url": "",
        "default_stage": "testing",
    },
    "soca": {
        "title": "SOCA V.I.R.A.L.",
        "tagline": "GovComms 5.0 Diskominfo Jawa Barat",
        "description": "Platform analitik komunikasi publik dan sinkronisasi artikel intelijen media Diskominfo Provinsi Jawa Barat.",
        "category": "GovComms & Intel",
        "stack": "Docker · PostgreSQL · Analytics",
        "public_url": "",
        "default_stage": "testing",
    },
    "siap-diklat-uploader": {
        "title": "SIAP Diklat Uploader",
        "tagline": "Hybrid AI Vision Sertifikat & Konverter PDF v1.1.0",
        "description": "Alat ekstraksi data sertifikat diklat berbasis Hybrid AI Vision serta konversi JPG/PNG ke PDF langsung di sisi klien.",
        "category": "GovOps & ERP",
        "stack": "JavaScript · PDF.js · AI Vision",
        "public_url": "",
        "default_stage": "testing",
    },
    "erase-ai": {
        "title": "HapusBG (erase-ai)",
        "tagline": "AI Background Remover Berbasis Browser",
        "description": "Penghapus latar belakang foto bertenaga model Transformers/@imgly tanpa upload ke server berbayar.",
        "category": "AI Tools",
        "stack": "Next.js · React · Transformers.js",
        "public_url": "",
        "default_stage": "testing",
    },
    "aktipiti-kompozer": {
        "title": "Aktipiti Kompozer (Ext)",
        "tagline": "Ekstensi Chrome Otomasi Pengisian Aktivitas EYD V",
        "description": "Ekstensi Chrome untuk membantu penyusunan entri aktivitas harian sesuai kaidah EYD V.",
        "category": "GovOps & ERP",
        "stack": "Chrome Extension · Manifest v3",
        "public_url": "",
        "default_stage": "development",
    },
    "aktipiti-kompozer-web": {
        "title": "Aktipiti Kompozer Web",
        "tagline": "Versi Web v1.7 EYD V (Docker / GitHub Pages)",
        "description": "Antarmuka web mandiri untuk Aktipiti Kompozer v1.7 dengan deployment Traefik dan GitHub Pages.",
        "category": "GovOps & ERP",
        "stack": "Web App · Docker · EYD V",
        "public_url": "",
        "default_stage": "development",
    },
    "orkes-jabar": {
        "title": "ORKES JABAR",
        "tagline": "Orkestrasi Pipeline Audio & Video Jawa Barat",
        "description": "Pipeline produksi konten suara dan video berbasis FFmpeg dan Edge TTS untuk otomasi fase awal.",
        "category": "Media & Video",
        "stack": "Node.js · Python · FFmpeg · Docker",
        "public_url": "",
        "default_stage": "development",
    },
    "deskdrop": {
        "title": "DeskDrop",
        "tagline": "Transfer File, Screen Mirroring & Remote Wi-Fi",
        "description": "Utilitas transfer file/teks lintas perangkat, screen mirroring, dan kendali jarak jauh melalui jaringan lokal.",
        "category": "Desktop & Utility",
        "stack": "WebRTC · Local Network",
        "public_url": "",
        "default_stage": "development",
    },
    "pridustn": {
        "title": "PRIDUSTN",
        "tagline": "Generator Modul Usulan, Buku & Presentasi WCAG",
        "description": "Workspace riset & generator materi presentasi 16:9 dengan mode Storyboard, Visual Bible, dan 6 tema WCAG.",
        "category": "AI Content & Docs",
        "stack": "T3 Project · Storyboard · WCAG",
        "public_url": "",
        "default_stage": "development",
    },
    "bank-ide-inspirasi": {
        "title": "Bank Ide & Inspirasi Project",
        "tagline": "Katalog Master 90+ Referensi, 8 Pilar, Graphify 181 Node & Vector RAG",
        "description": "Repositori kurasi terindeks Graphify dan nalar-vector berisi referensi arsitektur, AI agent, UI anti-slop, produksi musik AI, keamanan, dan otomasi video.",
        "category": "Riset & Ide",
        "stack": "Markdown · Graphify · nalar-vector",
        "public_url": "",
        "default_stage": "brainstorm",
    },
    "nyari-duit": {
        "title": "NYARI DUIT",
        "tagline": "Riset Monetisasi Produk AI, Affiliate & Video",
        "description": "Eksplorasi ide monetisasi, SaaS affiliate, kloning suara, dan pipeline video AI open-source.",
        "category": "Riset & Ide",
        "stack": "T3 Project · Research",
        "public_url": "",
        "default_stage": "brainstorm",
    },
    "animasi-dan-motion": {
        "title": "ANIMASI dan MOTION",
        "tagline": "Eksplorasi Pipeline Motion Graphic & Video 3D",
        "description": "Workspace riset animasi kode, motion graphics, dan workflow pembuatan video otomatis.",
        "category": "Media & Video",
        "stack": "T3 Project · Motion Research",
        "public_url": "",
        "default_stage": "brainstorm",
    },
    "grafis": {
        "title": "GRAFIS",
        "tagline": "Eksplorasi Aset Grafis & Visual Brand",
        "description": "Ruang eksplorasi desain grafis, aset visual, dan inspirasi komposisi gambar.",
        "category": "Design & UI",
        "stack": "T3 Project · Visual Design",
        "public_url": "",
        "default_stage": "ui_design",
    },
    "ppt-makers": {
        "title": "PPT Makers",
        "tagline": "Eksplorasi Generator Slide & Presentasi Otomatis",
        "description": "Workspace riset dan perancangan alur pembuatan deck presentasi otomatis berbasis AI.",
        "category": "AI Content & Docs",
        "stack": "T3 Project · Presentation",
        "public_url": "",
        "default_stage": "ui_design",
    },
    "motnud": {
        "title": "MOTNUD",
        "tagline": "Riset Ide & Eksperimen Otomasi",
        "description": "Workspace catatan ide dan eksplorasi referensi teknis baru dari thread diskusi.",
        "category": "Riset & Ide",
        "stack": "T3 Project · Research",
        "public_url": "",
        "default_stage": "brainstorm",
    },
    "google": {
        "title": "Google Ecosystem Notes",
        "tagline": "Catatan Riset Stack Google, Gemini & Stitch",
        "description": "Workspace pengujian integrasi layanan, skill, dan utilitas ekosistem Google.",
        "category": "Riset & Ide",
        "stack": "T3 Project · Research",
        "public_url": "",
        "default_stage": "brainstorm",
    },
    "ai-music-studio": {
        "title": "AI Music Studio (Suno-Class)",
        "tagline": "Studio Generasi Lagu Penuh Vokal + Instrumen Berbasis Open-Source Gratis",
        "description": "Blueprint aplikasi studio musik AI pembuat lagu utuh berlirik ([Verse]/[Chorus], 48 kHz stereo, cover, & stem split) berbasis ACE-Step 1.5 (MIT), ACE-Music-V1-Flash, HeartMuLa (Apache-2.0), dan VoltAgent suno/DESIGN.md.",
        "category": "AI Audio & Studio",
        "stack": "ACE-Step 1.5 MIT · ACE-Music-V1-Flash · HeartMuLa · Suno DESIGN.md",
        "public_url": "",
        "repo_path": "/data/t3/scratch/2026-11-20-bank-ide-inspirasi-project-739838b0",
        "default_stage": "brainstorm",
        "seed_idea": True,
        "seed_position": -1,
        "seed_history": [
            {
                "id": "seed-suno-research-20261214",
                "source": "seed",
                "kind": "Ide",
                "title": "Riset Suno-Class Full-Song AI: ACE-Step 1.5 (15.9k stars MIT gratis komersial), ACE-Music-V1-Flash (#1 WildSongBench), HeartMuLa (Apache-2.0) & YuE2",
                "detail": "Pilar 05 Bagian 16 | Terindeks di KATALOG-INSPIRASI.md, Graphify (181 node) & nalar-vector",
                "date": "2026-12-14T03:45:00Z",
                "author": "NALAR Research",
            }
        ],
    },
}


def sanitize_text(value):
    if value is None:
        return ""
    text = str(value)
    for pat in SECRET_PATTERNS:
        text = pat.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", text)
    return text


def now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def slugify(value):
    s = re.sub(r"[^a-z0-9-]+", "-", str(value or "").strip().lower()).strip("-")
    return s[:64]


def validate_public_url(raw_url):
    url = (raw_url or "").strip()
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL publik harus diawali http:// atau https:// yang valid.")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "ip6-localhost") or host.endswith(".local"):
        raise ValueError("URL publik tidak boleh mengarah ke localhost atau host internal.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("URL publik tidak boleh menggunakan alamat IP privat atau loopback.")
    except ValueError as exc:
        if "URL publik" in str(exc):
            raise
    return url


def classify_commit(subject):
    clean = sanitize_text(subject).strip()
    for pat, label in COMMIT_KIND_MAP:
        if pat.match(clean):
            return label
    lower = clean.lower()
    if any(w in lower for w in ("error", "bug", "perbaiki", "cegah", "fix")):
        return "Perbaikan"
    if any(w in lower for w in ("ui", "desain", "logo", "layout", "theme", "footer")):
        return "Desain UI"
    if any(w in lower for w in ("tambah", "add ", "fitur", "support", "upgrade")):
        return "Fitur"
    return "Update"


def resolve_db_path(requested):
    candidates = [Path(requested), Path("/tmp/nalar-dev/dev_board.sqlite")]
    for cand in candidates:
        try:
            cand.parent.mkdir(parents=True, exist_ok=True)
            test_conn = sqlite3.connect(str(cand), timeout=5)
            test_conn.execute("PRAGMA journal_mode=WAL")
            test_conn.close()
            return cand
        except OSError:
            continue
    raise RuntimeError("Tidak ada path writable untuk dev_board.sqlite")


def init_db(db_path):
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_overrides (
            slug TEXT PRIMARY KEY,
            title TEXT,
            tagline TEXT,
            description TEXT,
            category TEXT,
            stage TEXT,
            position INTEGER DEFAULT 0,
            public_url TEXT,
            repo_path TEXT,
            stack TEXT,
            manual_error_note TEXT,
            is_custom INTEGER DEFAULT 0,
            archived INTEGER DEFAULT 0,
            updated_by TEXT,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS manual_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            detail TEXT DEFAULT '',
            author TEXT DEFAULT 'admin',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def detect_stack(path: Path):
    tags = []
    pkg_file = path / "package.json"
    if pkg_file.exists():
        try:
            pkg = json.loads(pkg_file.read_text(encoding="utf-8", errors="ignore"))
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            if "next" in deps:
                tags.append("Next.js")
            elif "react" in deps:
                tags.append("React")
            if "vite" in deps:
                tags.append("Vite")
            if "express" in deps:
                tags.append("Express")
            if "@supabase/supabase-js" in deps:
                tags.append("Supabase")
            if "tailwindcss" in deps:
                tags.append("Tailwind")
            if not tags:
                tags.append("Node.js")
        except Exception:
            tags.append("Node.js")
    if (path / "requirements.txt").exists() or (path / "pyproject.toml").exists():
        tags.append("Python")
    if (path / "Dockerfile").exists() or (path / "docker-compose.yml").exists():
        tags.append("Docker")
    if (path / "manifest.json").exists():
        tags.append("Chrome Ext")
    return " · ".join(tags[:4]) or "Workspace"


def read_readme_summary(path: Path):
    for name in ("README.md", "readme.md"):
        rp = path / name
        if not rp.exists():
            continue
        lines = []
        for raw in rp.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith(("<", "![", "[![", "---", "```")):
                continue
            line = re.sub(r"^#+\s*", "", line)
            line = re.sub(r"[*_`]+", "", line)
            if len(line) >= 12:
                lines.append(line)
            if len(lines) >= 2:
                break
        if lines:
            return sanitize_text(" — ".join(lines)[:240])
    return ""


def collect_git_info(repo_path: Path):
    if not (repo_path / ".git").exists():
        return {"hasGit": False, "totalCommits": 0, "branch": None, "commits": []}
    try:
        total_raw = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "-C", str(repo_path), "rev-list", "--count", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        total = int(total_raw or "0")
    except Exception:
        total = 0

    branch = None
    try:
        branch = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "-C", str(repo_path), "rev-parse", "--abbrev-ref", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
    except Exception:
        pass

    commits = []
    if total > 0:
        try:
            log_raw = subprocess.check_output(
                [
                    "git",
                    "-c",
                    "safe.directory=*",
                    "-C",
                    str(repo_path),
                    "log",
                    "-n",
                    "20",
                    "--date=iso-strict",
                    "--format=%H%x1f%h%x1f%cI%x1f%an%x1f%s",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=4,
            )
            for row in log_raw.splitlines():
                parts = row.split("\x1f")
                if len(parts) < 5:
                    continue
                full_hash, short_hash, committed_at, author, subject = parts[:5]
                clean_subj = sanitize_text(subject.strip())
                commits.append(
                    {
                        "id": full_hash,
                        "short": short_hash,
                        "date": committed_at,
                        "author": sanitize_text(author.strip()),
                        "kind": classify_commit(clean_subj),
                        "title": clean_subj,
                    }
                )
        except Exception:
            pass
    return {"hasGit": True, "totalCommits": total, "branch": branch, "commits": commits}


def collect_t3_activity(t3_dir: Path):
    db_path = t3_dir / "userdata" / "statev2.sqlite"
    by_root = {}
    bank_ide_threads = []
    if not db_path.exists():
        return by_root, bank_ide_threads

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        projects = conn.execute(
            "SELECT project_id, title, workspace_root FROM projection_projects WHERE deleted_at IS NULL"
        ).fetchall()
        proj_map = {p["project_id"]: dict(p) for p in projects}

        threads = conn.execute(
            """
            SELECT t.thread_id, t.project_id, t.title, t.updated_at, t.created_at,
                   (SELECT count(*) FROM orchestration_v2_projection_runs r WHERE r.thread_id = t.thread_id) AS run_count,
                   (SELECT count(*) FROM orchestration_v2_projection_runs r WHERE r.thread_id = t.thread_id AND r.status = 'failed') AS failed_runs,
                   (SELECT r.status FROM orchestration_v2_projection_runs r WHERE r.thread_id = t.thread_id ORDER BY r.ordinal DESC LIMIT 1) AS last_status,
                   (SELECT r.requested_at FROM orchestration_v2_projection_runs r WHERE r.thread_id = t.thread_id ORDER BY r.ordinal DESC LIMIT 1) AS last_run_at
            FROM orchestration_v2_projection_threads t
            WHERE t.deleted_at IS NULL
            ORDER BY t.updated_at DESC
            """
        ).fetchall()

        for row in threads:
            item = {
                "threadId": row["thread_id"],
                "title": sanitize_text(row["title"] or "Thread tanpa judul"),
                "updatedAt": row["updated_at"],
                "runCount": row["run_count"] or 0,
                "failedRuns": row["failed_runs"] or 0,
                "lastStatus": row["last_status"] or "idle",
                "lastRunAt": row["last_run_at"],
            }
            if row["thread_id"] == "mcp:launch:3cc240cbcbbb71d71f9f02431cbd8126397b8c6019c334d82e7b4567739838b0":
                bank_ide_threads.append(item)
                continue
            proj = proj_map.get(row["project_id"])
            if not proj:
                continue
            root = str(Path(proj["workspace_root"]).resolve()) if proj["workspace_root"] else ""
            if root:
                by_root.setdefault(root, []).append(item)
    finally:
        conn.close()
    return by_root, bank_ide_threads


def probe_single_url(url):
    if not url:
        return {
            "status": "unconfigured",
            "label": "Belum live (lokal)",
            "httpCode": None,
            "latencyMs": None,
            "detail": "Belum dipublikasikan ke subdomain publik.",
            "checkedAt": now_iso(),
        }

    try:
        validate_public_url(url)
    except ValueError as exc:
        return {
            "status": "http_error",
            "label": "URL tidak valid",
            "httpCode": None,
            "latencyMs": None,
            "detail": str(exc),
            "checkedAt": now_iso(),
        }

    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query

    started = time.monotonic()
    conn = None
    try:
        if parsed.scheme == "https":
            ctx = ssl.create_default_context()
            conn = http.client.HTTPSConnection(host, port, timeout=4.0, context=ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=4.0)

        headers = {"User-Agent": "NALAR-Development-Probe/1.0", "Accept": "text/html,application/json,*/*"}
        conn.request("HEAD", path, headers=headers)
        resp = conn.getresponse()
        resp.read()
        if resp.status in (405, 501):
            conn.close()
            if parsed.scheme == "https":
                conn = http.client.HTTPSConnection(host, port, timeout=4.0, context=ssl.create_default_context())
            else:
                conn = http.client.HTTPConnection(host, port, timeout=4.0)
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            resp.read(512)

        latency = int((time.monotonic() - started) * 1000)
        code = resp.status
        location = resp.getheader("Location") or ""

        if 200 <= code < 300:
            return {
                "status": "healthy",
                "label": f"HTTP {code} OK",
                "httpCode": code,
                "latencyMs": latency,
                "detail": f"Layanan merespons normal ({latency} ms).",
                "checkedAt": now_iso(),
            }
        if code in (301, 302, 303, 307, 308):
            if "auth.bangkit.io" in location or "/login" in location:
                return {
                    "status": "healthy",
                    "label": f"HTTP {code} (SSO)",
                    "httpCode": code,
                    "latencyMs": latency,
                    "detail": f"Aktif di balik gerbang autentikasi ({location[:80]}).",
                    "checkedAt": now_iso(),
                }
            return {
                "status": "healthy",
                "label": f"HTTP {code} Redirect",
                "httpCode": code,
                "latencyMs": latency,
                "detail": f"Mengarahkan ke {location[:90] or 'tujuan'}.",
                "checkedAt": now_iso(),
            }
        if code in (502, 503, 504):
            return {
                "status": "http_error",
                "label": f"HTTP {code}",
                "httpCode": code,
                "latencyMs": latency,
                "detail": f"Reverse proxy aktif, namun container/upstream gagal merespons (HTTP {code}).",
                "checkedAt": now_iso(),
            }
        return {
            "status": "http_error",
            "label": f"HTTP {code}",
            "httpCode": code,
            "latencyMs": latency,
            "detail": f"Server mengembalikan kode status error HTTP {code}.",
            "checkedAt": now_iso(),
        }
    except ssl.SSLCertVerificationError as exc:
        return {
            "status": "ssl_error",
            "label": "SSL Error",
            "httpCode": None,
            "latencyMs": None,
            "detail": sanitize_text(f"Sertifikat SSL tidak valid: {getattr(exc, 'verify_message', exc)}"),
            "checkedAt": now_iso(),
        }
    except ssl.SSLError as exc:
        return {
            "status": "ssl_error",
            "label": "SSL Error",
            "httpCode": None,
            "latencyMs": None,
            "detail": sanitize_text(f"Kesalahan TLS/SSL: {exc}"),
            "checkedAt": now_iso(),
        }
    except socket.gaierror:
        return {
            "status": "dns_unconfigured",
            "label": "DNS Belum Ada",
            "httpCode": None,
            "latencyMs": None,
            "detail": f"Domain {host} belum terdaftar di DNS.",
            "checkedAt": now_iso(),
        }
    except (TimeoutError, socket.timeout):
        return {
            "status": "timeout",
            "label": "Timeout",
            "httpCode": None,
            "latencyMs": None,
            "detail": f"Server {host} tidak merespons dalam 4 detik.",
            "checkedAt": now_iso(),
        }
    except OSError as exc:
        return {
            "status": "unreachable",
            "label": "Tidak Terjangkau",
            "httpCode": None,
            "latencyMs": None,
            "detail": sanitize_text(f"Koneksi gagal: {exc}"),
            "checkedAt": now_iso(),
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


class HealthCache:
    def __init__(self, ttl=90):
        self.ttl = ttl
        self.lock = threading.Lock()
        self.entries = {}  # url -> (timestamp, result)

    def probe_many(self, urls, force=False):
        now = time.monotonic()
        results = {}
        to_fetch = []
        with self.lock:
            for url in urls:
                if not url:
                    continue
                cached = self.entries.get(url)
                if not force and cached and (now - cached[0]) < self.ttl:
                    results[url] = cached[1]
                else:
                    to_fetch.append(url)
        if to_fetch:
            with ThreadPoolExecutor(max_workers=8) as pool:
                fetched = list(pool.map(probe_single_url, to_fetch))
            stamp = time.monotonic()
            with self.lock:
                for url, res in zip(to_fetch, fetched):
                    self.entries[url] = (stamp, res)
                    results[url] = res
        return results


def discover_raw_apps(workspace_dir: Path, t3_dir: Path, t3_by_root: dict, bank_ide_threads: list):
    discovered = {}

    if workspace_dir.exists():
        for entry in sorted(workspace_dir.iterdir()):
            if not entry.is_dir():
                continue
            name = entry.name
            if name.startswith((".", "backup_")) or name in IGNORE_WORKSPACE_DIRS:
                continue
            slug = slugify(name)
            seed = CURATED_APPS.get(slug, {})
            resolved = str(entry.resolve())
            threads = list(t3_by_root.get(resolved, []))
            discovered[slug] = {
                "slug": slug,
                "title": seed.get("title") or name.upper(),
                "tagline": seed.get("tagline") or "",
                "description": seed.get("description") or read_readme_summary(entry) or f"Proyek di {resolved}.",
                "category": seed.get("category") or "Aplikasi",
                "stack": seed.get("stack") or detect_stack(entry),
                "public_url": seed.get("public_url") or "",
                "repo_path": str(entry),
                "default_stage": seed.get("default_stage"),
                "threads": threads,
                "is_custom": False,
            }

    t3_projects_dir = t3_dir / "projects"
    if t3_projects_dir.exists():
        for entry in sorted(t3_projects_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            slug = slugify(entry.name)
            resolved = str(entry.resolve())
            threads = list(t3_by_root.get(resolved, []))
            if slug in discovered:
                discovered[slug]["threads"].extend(threads)
                continue
            # Skip empty scratch duplicates like ppt/ppt-2 with zero commits and zero threads
            git_probe = collect_git_info(entry)
            if slug not in CURATED_APPS and git_probe["totalCommits"] == 0 and not threads:
                continue
            seed = CURATED_APPS.get(slug, {})
            discovered[slug] = {
                "slug": slug,
                "title": seed.get("title") or entry.name.upper(),
                "tagline": seed.get("tagline") or "",
                "description": seed.get("description") or read_readme_summary(entry) or f"Workspace T3 di {resolved}.",
                "category": seed.get("category") or "Riset & Ide",
                "stack": seed.get("stack") or detect_stack(entry),
                "public_url": seed.get("public_url") or "",
                "repo_path": str(entry),
                "default_stage": seed.get("default_stage") or "brainstorm",
                "threads": threads,
                "is_custom": False,
            }

    bank_path = t3_dir / "scratch" / "2026-11-20-bank-ide-inspirasi-project-739838b0"
    if bank_path.exists() or bank_ide_threads:
        seed = CURATED_APPS["bank-ide-inspirasi"]
        discovered["bank-ide-inspirasi"] = {
            "slug": "bank-ide-inspirasi",
            "title": seed["title"],
            "tagline": seed["tagline"],
            "description": seed["description"],
            "category": seed["category"],
            "stack": seed["stack"],
            "public_url": "",
            "repo_path": str(bank_path),
            "default_stage": "brainstorm",
            "threads": bank_ide_threads,
            "is_custom": False,
        }

    for slug, seed in CURATED_APPS.items():
        if seed.get("seed_idea") and slug not in discovered:
            discovered[slug] = {
                "slug": slug,
                "title": seed["title"],
                "tagline": seed.get("tagline") or "",
                "description": seed.get("description") or "",
                "category": seed.get("category") or "Riset & Ide",
                "stack": seed.get("stack") or "Direncanakan",
                "public_url": seed.get("public_url") or "",
                "repo_path": seed.get("repo_path") or "",
                "default_stage": seed.get("default_stage") or "brainstorm",
                "position": seed.get("seed_position", 0),
                "seed_history": list(seed.get("seed_history") or []),
                "threads": [],
                "is_custom": False,
            }

    return discovered


def parse_catalog_milestones(bank_path: Path):
    items = []
    katalog = bank_path / "KATALOG-INSPIRASI.md"
    if not katalog.exists():
        return items
    for line in katalog.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"^(\d+)\.\s+\*\*\[([^\]]+)\]\(([^)]+)\)\*\*", line.strip())
        if m:
            items.append(
                {
                    "id": f"pilar-{m.group(1)}",
                    "source": "catalog",
                    "kind": "Ide",
                    "title": f"Pilar {m.group(1)}: {sanitize_text(m.group(2))}",
                    "detail": m.group(3),
                    "date": None,
                    "author": "NALAR Research",
                }
            )
    return items


class BoardStore:
    def __init__(self, workspace_dir: Path, t3_dir: Path, db_path: Path, probe_ttl=90, skip_probe=False):
        self.workspace_dir = workspace_dir
        self.t3_dir = t3_dir
        self.db_path = db_path
        self.health_cache = HealthCache(ttl=probe_ttl)
        self.skip_probe = skip_probe
        self._git_lock = threading.Lock()
        self._git_cache = {}
        self._git_at = 0.0

    def _get_git_cached(self, repo_path: str):
        if not repo_path:
            return {"hasGit": False, "totalCommits": 0, "branch": None, "commits": []}
        now = time.monotonic()
        with self._git_lock:
            if (now - self._git_at) > 30:
                self._git_cache.clear()
                self._git_at = now
            if repo_path in self._git_cache:
                return self._git_cache[repo_path]
        info = collect_git_info(Path(repo_path))
        with self._git_lock:
            self._git_cache[repo_path] = info
        return info

    def build_board(self, auth_info, force_probe=False):
        conn = init_db(self.db_path)
        try:
            ov_rows = conn.execute("SELECT * FROM app_overrides").fetchall()
            overrides = {r["slug"]: dict(r) for r in ov_rows}
            manual_rows = conn.execute(
                "SELECT * FROM manual_history ORDER BY created_at DESC, id DESC"
            ).fetchall()
        finally:
            conn.close()

        manual_by_slug = {}
        for mr in manual_rows:
            manual_by_slug.setdefault(mr["slug"], []).append(
                {
                    "id": f"manual-{mr['id']}",
                    "source": "manual",
                    "kind": mr["kind"].capitalize(),
                    "title": sanitize_text(mr["title"]),
                    "detail": sanitize_text(mr["detail"] or ""),
                    "author": sanitize_text(mr["author"] or "admin"),
                    "date": mr["created_at"],
                }
            )

        t3_by_root, bank_ide_threads = collect_t3_activity(self.t3_dir)
        apps_raw = discover_raw_apps(self.workspace_dir, self.t3_dir, t3_by_root, bank_ide_threads)

        # Include custom apps saved in SQLite
        for slug, ov in overrides.items():
            if ov.get("is_custom") and not ov.get("archived") and slug not in apps_raw:
                apps_raw[slug] = {
                    "slug": slug,
                    "title": ov.get("title") or slug.upper(),
                    "tagline": ov.get("tagline") or "",
                    "description": ov.get("description") or "",
                    "category": ov.get("category") or "Ide Baru",
                    "stack": ov.get("stack") or "Direncanakan",
                    "public_url": ov.get("public_url") or "",
                    "repo_path": ov.get("repo_path") or "",
                    "default_stage": ov.get("stage") or "brainstorm",
                    "threads": [],
                    "is_custom": True,
                }

        # Apply override metadata before probing URLs
        for slug, item in list(apps_raw.items()):
            ov = overrides.get(slug)
            if not ov:
                continue
            if ov.get("archived"):
                del apps_raw[slug]
                continue
            for field in ("title", "tagline", "description", "category", "public_url", "repo_path", "stack"):
                if ov.get(field) is not None and ov.get(field) != "":
                    item[field] = ov[field]
            item["manual_error_note"] = ov.get("manual_error_note") or ""
            item["override_stage"] = ov.get("stage") if ov.get("stage") in VALID_STAGES else None
            item["position"] = ov.get("position") or 0
            item["updated_at"] = ov.get("updated_at")
            item["updated_by"] = ov.get("updated_by")

        urls = [a["public_url"] for a in apps_raw.values() if a.get("public_url")]
        if self.skip_probe:
            health_map = {
                u: {
                    "status": "unconfigured",
                    "label": "Probe dilewati",
                    "httpCode": None,
                    "latencyMs": None,
                    "detail": "Probe jaringan dinonaktifkan pada mode ini.",
                    "checkedAt": now_iso(),
                }
                for u in urls
            }
        else:
            health_map = self.health_cache.probe_many(urls, force=force_probe)

        apps_out = []
        global_feed = []

        for slug, item in apps_raw.items():
            repo_path = item.get("repo_path") or ""
            git_info = self._get_git_cached(repo_path)
            health = (
                health_map.get(item["public_url"])
                if item.get("public_url")
                else {
                    "status": "unconfigured",
                    "label": "Lokal / Belum Live",
                    "httpCode": None,
                    "latencyMs": None,
                    "detail": "Belum terpasang di subdomain publik.",
                    "checkedAt": now_iso(),
                }
            )

            threads = sorted(item.get("threads") or [], key=lambda t: t.get("updatedAt") or "", reverse=True)
            total_runs = sum(t.get("runCount", 0) for t in threads)
            failed_runs = sum(t.get("failedRuns", 0) for t in threads)
            latest_run_failed = any(t.get("lastStatus") == "failed" for t in threads[:1])

            has_live_error = health["status"] in ("http_error", "ssl_error", "timeout", "unreachable")
            has_manual_error = bool((item.get("manual_error_note") or "").strip())

            # Determine stage: explicit admin stage wins, otherwise smart inference
            if item.get("override_stage"):
                stage = item["override_stage"]
            elif has_live_error or latest_run_failed or has_manual_error:
                stage = "issue"
            elif health["status"] == "healthy":
                stage = "production"
            elif item.get("default_stage") in VALID_STAGES:
                stage = item["default_stage"]
            elif git_info["totalCommits"] >= 5:
                stage = "development"
            else:
                stage = "brainstorm"

            # Unified development history timeline
            history = list(manual_by_slug.get(slug, []))
            for c in git_info["commits"]:
                history.append(
                    {
                        "id": f"git-{c['short']}",
                        "source": "git",
                        "kind": c["kind"],
                        "title": c["title"],
                        "detail": f"Commit {c['short']}",
                        "author": c["author"],
                        "date": c["date"],
                    }
                )
            for t in threads:
                status_txt = "Gagal" if t["lastStatus"] == "failed" else t["lastStatus"]
                history.append(
                    {
                        "id": f"t3-{hashlib.sha1(t['threadId'].encode()).hexdigest()[:8]}",
                        "source": "t3",
                        "kind": "Agent Run",
                        "title": t["title"],
                        "detail": f"{t['runCount']} run · status terakhir: {status_txt}",
                        "author": "NALAR Agent",
                        "date": t.get("lastRunAt") or t.get("updatedAt"),
                    }
                )
            if slug == "bank-ide-inspirasi" and repo_path:
                history.extend(parse_catalog_milestones(Path(repo_path)))
            if item.get("seed_history"):
                history.extend(item["seed_history"])

            history.sort(key=lambda h: h.get("date") or "", reverse=True)

            latest_feature = None
            for h in history:
                if h["source"] in ("manual", "git", "t3", "seed"):
                    latest_feature = h
                    break

            last_activity = latest_feature["date"] if latest_feature else item.get("updated_at")
            has_error = has_live_error or latest_run_failed or has_manual_error or stage == "issue"

            error_summary = ""
            if has_manual_error:
                error_summary = item["manual_error_note"].strip()
            elif has_live_error:
                error_summary = health["detail"]
            elif latest_run_failed:
                error_summary = "Run terakhir di agent NALAR berstatus gagal."

            app_obj = {
                "slug": slug,
                "title": sanitize_text(item["title"]),
                "tagline": sanitize_text(item.get("tagline") or ""),
                "description": sanitize_text(item.get("description") or ""),
                "category": sanitize_text(item.get("category") or "Aplikasi"),
                "stack": sanitize_text(item.get("stack") or ""),
                "stage": stage,
                "position": item.get("position") or 0,
                "publicUrl": item.get("public_url") or "",
                "repoPath": repo_path,
                "branch": git_info["branch"],
                "totalCommits": git_info["totalCommits"],
                "threadCount": len(threads),
                "totalRuns": total_runs,
                "failedRuns": failed_runs,
                "health": health,
                "hasError": has_error,
                "errorSummary": sanitize_text(error_summary),
                "manualErrorNote": sanitize_text(item.get("manual_error_note") or ""),
                "isCustom": bool(item.get("is_custom")),
                "latestFeature": latest_feature,
                "lastActivityAt": last_activity,
                "history": history[:40],
                "threads": threads,
            }
            apps_out.append(app_obj)

            for h in history[:5]:
                if h.get("date"):
                    global_feed.append({**h, "appSlug": slug, "appTitle": app_obj["title"]})

        apps_out.sort(key=lambda a: (a["position"], -(a["totalCommits"]), a["title"].lower()))
        global_feed.sort(key=lambda h: h.get("date") or "", reverse=True)

        stage_counts = {c["id"]: 0 for c in COLUMNS}
        for app in apps_out:
            stage_counts[app["stage"]] = stage_counts.get(app["stage"], 0) + 1

        summary = {
            "totalApps": len(apps_out),
            "liveHealthy": sum(1 for a in apps_out if a["health"]["status"] == "healthy"),
            "withErrors": sum(1 for a in apps_out if a["hasError"]),
            "totalCommits": sum(a["totalCommits"] for a in apps_out),
            "totalRuns": sum(a["totalRuns"] for a in apps_out),
            "stageCounts": stage_counts,
        }

        return {
            "generatedAt": now_iso(),
            "timezone": "Asia/Jakarta",
            "version": VERSION,
            "auth": auth_info,
            "columns": COLUMNS,
            "summary": summary,
            "apps": apps_out,
            "recentFeed": global_feed[:60],
        }


def verify_authelia_cookie(cookie_header, authelia_url, original_url):
    if not cookie_header or "nalar_session" not in cookie_header:
        return {"authenticated": False, "user": None, "mode": "public"}

    parsed = urllib.parse.urlparse(authelia_url)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/api/authz/forward-auth"
    if parsed.query:
        path += "?" + parsed.query

    conn = None
    try:
        if parsed.scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=2.5)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=2.5)
        conn.request(
            "GET",
            path,
            headers={
                "Cookie": cookie_header,
                "X-Original-URL": original_url,
                "X-Forwarded-Method": "GET",
                "X-Forwarded-Proto": "https",
                "X-Forwarded-Host": "nalar.bangkit.io",
            },
        )
        resp = conn.getresponse()
        resp.read()
        if resp.status == 200:
            user = resp.getheader("Remote-User") or resp.getheader("Remote-Name") or "admin"
            return {"authenticated": True, "user": sanitize_text(user), "mode": "authelia"}
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return {"authenticated": False, "user": None, "mode": "public"}


def load_static_assets(base_dir: Path):
    icons = {}
    for icon_dir in (Path("/icons"), base_dir.parent / "monitor" / "icons", base_dir / "icons"):
        if icon_dir.exists():
            for p in icon_dir.glob("*.png"):
                icons.setdefault(p.name, p.read_bytes())

    logo = b""
    for lp in (Path("/assets/nalar-logo.png"), base_dir.parent / "assets" / "nalar-logo.png"):
        if lp.exists():
            logo = lp.read_bytes()
            break

    return {
        "page": (base_dir / "dashboard.html").read_bytes(),
        "manifest": (base_dir / "manifest.webmanifest").read_bytes(),
        "sw": (base_dir / "sw.js").read_bytes(),
        "offline": (base_dir / "offline.html").read_bytes(),
        "icons": icons,
        "logo": logo,
        "robots": b"User-agent: *\nDisallow: /\n",
    }


class StaticAssetCache:
    TRACKED_FILES = {
        "page": "dashboard.html",
        "manifest": "manifest.webmanifest",
        "sw": "sw.js",
        "offline": "offline.html",
    }

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self._lock = threading.Lock()
        self._mtimes = {}
        self._data = load_static_assets(base_dir)
        for key, filename in self.TRACKED_FILES.items():
            fp = base_dir / filename
            try:
                st = fp.stat()
                self._mtimes[key] = (st.st_mtime_ns, st.st_size)
            except OSError:
                self._mtimes[key] = None

    def get(self, key: str):
        filename = self.TRACKED_FILES.get(key)
        if filename is not None:
            fp = self.base_dir / filename
            try:
                st = fp.stat()
                sig = (st.st_mtime_ns, st.st_size)
                with self._lock:
                    if sig != self._mtimes.get(key):
                        self._data[key] = fp.read_bytes()
                        self._mtimes[key] = sig
                    return self._data[key]
            except OSError:
                pass
        with self._lock:
            return self._data[key]

    def __getitem__(self, key: str):
        return self.get(key)


def make_handler(
    store: BoardStore,
    base_path="",
    authelia_url="",
    local_dev_admin=False,
    bind_host="127.0.0.1",
    auth_verifier=None,
    assets_dir: Path = None,
):
    base = base_path.rstrip("/")
    assets = StaticAssetCache(assets_dir or HERE)
    security_headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "script-src 'self' 'unsafe-inline'; connect-src 'self'; manifest-src 'self'; "
            "worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        ),
    }

    def check_auth(headers, request_path):
        if local_dev_admin and bind_host in ("127.0.0.1", "localhost"):
            return {"authenticated": True, "user": "admin (local)", "mode": "local-dev"}
        cookie = headers.get("Cookie", "")
        if auth_verifier is not None:
            return auth_verifier(headers, request_path)
        original_url = f"https://nalar.bangkit.io{request_path}"
        return verify_authelia_cookie(cookie, authelia_url, original_url)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype, cache_control="no-store", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            for name, value in security_headers.items():
                self.send_header(name, value)
            for name, value in (extra or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code, payload):
            self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _strip_base(self):
            raw_path = self.path.split("?", 1)[0]
            if base:
                if raw_path == base:
                    self.send_response(308)
                    self.send_header("Location", base + "/")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                if not raw_path.startswith(base + "/"):
                    self._send(404, b"not found", "text/plain")
                    return None
                return raw_path[len(base):]
            return raw_path

        def _read_json_body(self):
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                raise ValueError("Content-Length tidak valid.")
            if length <= 0 or length > 65536:
                raise ValueError("Ukuran payload JSON harus antara 1 byte dan 64 KB.")
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                raise ValueError("Body JSON tidak valid.")
            if not isinstance(data, dict):
                raise ValueError("Payload harus berupa JSON object.")
            return data

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            raw_path = self.path.split("?", 1)[0]
            path = self._strip_base()
            if path is None:
                return

            if path in ("/", "/index.html"):
                self._send(200, assets["page"], "text/html; charset=utf-8")
            elif path == "/login":
                target = (base + "/") if base else "/"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif path == "/api/board":
                try:
                    auth_info = check_auth(self.headers, raw_path)
                    self._json(200, store.build_board(auth_info))
                except Exception as exc:
                    self._json(500, {"error": sanitize_text(str(exc))})
            elif path == "/manifest.webmanifest":
                self._send(200, assets["manifest"], "application/manifest+json; charset=utf-8", "no-cache")
            elif path == "/sw.js":
                scope = (base or "") + "/"
                self._send(200, assets["sw"], "text/javascript; charset=utf-8", "no-cache", {"Service-Worker-Allowed": scope})
            elif path == "/offline.html":
                self._send(200, assets["offline"], "text/html; charset=utf-8", "no-cache")
            elif path.startswith("/icons/"):
                name = path[len("/icons/"):]
                if "/" not in name and name in assets["icons"]:
                    self._send(200, assets["icons"][name], "image/png", "public, max-age=86400")
                else:
                    self._send(404, b"not found", "text/plain")
            elif path == "/logo.png" and assets["logo"]:
                self._send(200, assets["logo"], "image/png", "public, max-age=86400")
            elif path == "/favicon.ico" and "favicon-32.png" in assets["icons"]:
                self._send(200, assets["icons"]["favicon-32.png"], "image/png", "public, max-age=86400")
            elif path == "/robots.txt":
                self._send(200, assets["robots"], "text/plain; charset=utf-8")
            elif path == "/healthz":
                self._send(200, b"ok", "text/plain")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            raw_path = self.path.split("?", 1)[0]
            path = self._strip_base()
            if path is None:
                return

            auth_info = check_auth(self.headers, raw_path)
            if not auth_info.get("authenticated"):
                self._json(401, {"error": "Autentikasi 2FA Authelia diperlukan untuk mengubah data."})
                return

            try:
                if path == "/api/admin/probe":
                    self._json(200, store.build_board(auth_info, force_probe=True))
                    return

                body = self._read_json_body()

                if path == "/api/admin/move":
                    slug = slugify(body.get("slug"))
                    stage = (body.get("stage") or "").strip()
                    position = int(body.get("position") or 0)
                    if not slug or stage not in VALID_STAGES:
                        self._json(400, {"error": "Slug atau kolom tujuan tidak valid."})
                        return
                    conn = init_db(store.db_path)
                    try:
                        conn.execute(
                            """
                            INSERT INTO app_overrides (slug, stage, position, updated_by, updated_at)
                            VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT(slug) DO UPDATE SET
                                stage = excluded.stage,
                                position = excluded.position,
                                updated_by = excluded.updated_by,
                                updated_at = excluded.updated_at
                            """,
                            (slug, stage, position, auth_info["user"], now_iso()),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    self._json(200, {"ok": True, "board": store.build_board(auth_info)})
                    return

                if path == "/api/admin/apps":
                    raw_slug = body.get("slug") or body.get("title")
                    slug = slugify(raw_slug)
                    title = sanitize_text((body.get("title") or "").strip())
                    if not slug or not title:
                        self._json(400, {"error": "Nama aplikasi wajib diisi."})
                        return
                    stage = (body.get("stage") or "brainstorm").strip()
                    if stage not in VALID_STAGES:
                        self._json(400, {"error": "Kolom tahap pengembangan tidak valid."})
                        return
                    public_url = validate_public_url(body.get("publicUrl") or body.get("public_url") or "")
                    tagline = sanitize_text((body.get("tagline") or "").strip())[:160]
                    description = sanitize_text((body.get("description") or "").strip())[:1000]
                    category = sanitize_text((body.get("category") or "Aplikasi").strip())[:60]
                    stack = sanitize_text((body.get("stack") or "").strip())[:120]
                    manual_error_note = sanitize_text((body.get("manualErrorNote") or body.get("manual_error_note") or "").strip())[:500]
                    is_custom = 1 if body.get("isCustom") else 0

                    conn = init_db(store.db_path)
                    try:
                        existing = conn.execute("SELECT is_custom FROM app_overrides WHERE slug = ?", (slug,)).fetchone()
                        if existing is not None:
                            is_custom = existing["is_custom"]
                        elif slug not in CURATED_APPS and not (store.workspace_dir / slug).exists() and not (store.t3_dir / "projects" / slug).exists():
                            is_custom = 1

                        conn.execute(
                            """
                            INSERT INTO app_overrides (
                                slug, title, tagline, description, category, stage,
                                public_url, stack, manual_error_note, is_custom, archived, updated_by, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                            ON CONFLICT(slug) DO UPDATE SET
                                title = excluded.title,
                                tagline = excluded.tagline,
                                description = excluded.description,
                                category = excluded.category,
                                stage = excluded.stage,
                                public_url = excluded.public_url,
                                stack = excluded.stack,
                                manual_error_note = excluded.manual_error_note,
                                archived = 0,
                                updated_by = excluded.updated_by,
                                updated_at = excluded.updated_at
                            """,
                            (
                                slug, title, tagline, description, category, stage,
                                public_url, stack, manual_error_note, is_custom,
                                auth_info["user"], now_iso(),
                            ),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    self._json(200, {"ok": True, "slug": slug, "board": store.build_board(auth_info)})
                    return

                if path == "/api/admin/history":
                    slug = slugify(body.get("slug"))
                    kind = (body.get("kind") or "fitur").strip().lower()
                    title = sanitize_text((body.get("title") or "").strip())[:220]
                    detail = sanitize_text((body.get("detail") or "").strip())[:600]
                    if not slug or not title:
                        self._json(400, {"error": "Slug app dan judul catatan wajib diisi."})
                        return
                    if kind not in VALID_HISTORY_KINDS:
                        kind = "fitur"
                    conn = init_db(store.db_path)
                    try:
                        conn.execute(
                            """
                            INSERT INTO manual_history (slug, kind, title, detail, author, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (slug, kind, title, detail, auth_info["user"], now_iso()),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    self._json(200, {"ok": True, "board": store.build_board(auth_info)})
                    return

                self._json(404, {"error": "Endpoint tidak ditemukan."})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:
                self._json(500, {"error": sanitize_text(str(exc))})

        def do_DELETE(self):
            raw_path = self.path.split("?", 1)[0]
            path = self._strip_base()
            if path is None:
                return
            auth_info = check_auth(self.headers, raw_path)
            if not auth_info.get("authenticated"):
                self._json(401, {"error": "Autentikasi 2FA Authelia diperlukan."})
                return
            if path != "/api/admin/apps":
                self._json(404, {"error": "Endpoint tidak ditemukan."})
                return

            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            slug = slugify((qs.get("slug") or [""])[0])
            if not slug:
                self._json(400, {"error": "Parameter slug wajib diisi."})
                return

            conn = init_db(store.db_path)
            try:
                row = conn.execute("SELECT is_custom FROM app_overrides WHERE slug = ?", (slug,)).fetchone()
                if row and row["is_custom"]:
                    conn.execute("DELETE FROM app_overrides WHERE slug = ?", (slug,))
                    conn.execute("DELETE FROM manual_history WHERE slug = ?", (slug,))
                else:
                    conn.execute(
                        """
                        INSERT INTO app_overrides (slug, archived, updated_by, updated_at)
                        VALUES (?, 1, ?, ?)
                        ON CONFLICT(slug) DO UPDATE SET archived = 1, updated_by = excluded.updated_by, updated_at = excluded.updated_at
                        """,
                        (slug, auth_info["user"], now_iso()),
                    )
                conn.commit()
            finally:
                conn.close()
            self._json(200, {"ok": True, "board": store.build_board(auth_info)})

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description="NALAR Development Hub (6-column Kanban + Git/T3/Health monitor).")
    ap.add_argument("--workspace-dir", type=Path, default=Path(os.environ.get("NALAR_WORKSPACE_DIR", "/workspace")))
    ap.add_argument("--t3-dir", type=Path, default=Path(os.environ.get("T3CODE_HOME", "/data/t3")))
    ap.add_argument("--db-path", default=os.environ.get("NALAR_DEV_DB", "/var/lib/nalar-dev/dev_board.sqlite"))
    ap.add_argument("--authelia-url", default=os.environ.get("NALAR_AUTHELIA_URL", "http://nalar-authelia:9091/api/authz/forward-auth?authelia_url=https%3A%2F%2Fauth.bangkit.io%2F"))
    ap.add_argument("--serve", action="store_true", help="Jalankan dashboard web")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--base-path", default="")
    ap.add_argument("--json", action="store_true", help="Cetak snapshot board JSON ke stdout")
    ap.add_argument("--skip-probe", action="store_true", help="Lewati probe HTTP/SSL live")
    ap.add_argument("--local-dev-admin", action="store_true", help="Izinkan mode admin lokal saat bind ke 127.0.0.1")
    args = ap.parse_args()

    db_path = resolve_db_path(args.db_path)
    store = BoardStore(args.workspace_dir, args.t3_dir, db_path, skip_probe=args.skip_probe)

    if args.json or not args.serve:
        data = store.build_board({"authenticated": False, "user": None, "mode": "cli"})
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    server = ThreadingHTTPServer(
        (args.host, args.port),
        make_handler(
            store,
            base_path=args.base_path,
            authelia_url=args.authelia_url,
            local_dev_admin=args.local_dev_admin,
            bind_host=args.host,
        ),
    )
    print(f"NALAR Development Hub {VERSION} listening on http://{args.host}:{args.port}{args.base_path}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
