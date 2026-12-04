#!/usr/bin/env python3
"""NALAR provider monitor.

Reads NALAR's (t3code) local state read-only and reports, per provider
instance: enabled flag, quota blocks parsed from provider messages
("... quota reached ... Resets in 153h45m39s"), recent run outcomes and
current activity.

Usage:
  python3 nalar_monitor.py                 # terminal table
  python3 nalar_monitor.py --json          # machine-readable
  python3 nalar_monitor.py --serve         # web dashboard on 127.0.0.1:8787
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from zoneinfo import ZoneInfo

    LOCAL_TZ = ZoneInfo("Asia/Jakarta")
except Exception:
    LOCAL_TZ = timezone(timedelta(hours=7), "WIB")

VERSION = "v1.0.0"
HERE = Path(__file__).resolve().parent
QUOTA_RE = re.compile(r"(Individual|Third-party) quota reached", re.I)
RESET_RE = re.compile(r"Resets in\s+(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+)s)?", re.I)
# Quota resets observed so far are at most ~7 days away; scan a bit wider.
QUOTA_LOOKBACK = timedelta(days=10)


def parse_ts(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def default_userdata():
    home = os.environ.get("T3CODE_HOME", "/data/t3")
    return Path(home) / "userdata"


def connect(db_path):
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def load_instances(userdata):
    settings_path = userdata / "settings.json"
    try:
        settings = json.loads(settings_path.read_text())
    except (OSError, json.JSONDecodeError):
        settings = {}
    instances = {}
    for inst_id, cfg in (settings.get("providerInstances") or {}).items():
        instances[inst_id] = {
            "id": inst_id,
            "driver": cfg.get("driver") or inst_id,
            "displayName": cfg.get("displayName") or inst_id,
            "enabled": cfg.get("enabled", True) is not False,
            "registered": True,
        }
    return instances


def collect(userdata, now=None):
    now = now or datetime.now(timezone.utc)
    instances = load_instances(userdata)
    conn = connect(userdata / "statev2.sqlite")
    try:
        runs = conn.execute(
            """select run_id, provider_instance_id as inst, provider, status,
                      requested_at, completed_at,
                      json_extract(payload_json, '$.modelSelection.model') as model
               from orchestration_v2_projection_runs"""
        ).fetchall()

        cutoff = iso(now - QUOTA_LOOKBACK)
        recent_run_ids = [r["run_id"] for r in runs if (r["requested_at"] or "") >= cutoff]
        quota_rows = []
        for i in range(0, len(recent_run_ids), 200):
            chunk = recent_run_ids[i : i + 200]
            marks = ",".join("?" * len(chunk))
            quota_rows += conn.execute(
                f"""select run_id, updated_at, json_extract(payload_json, '$.text') as text
                    from orchestration_v2_projection_turn_items
                    where run_id in ({marks}) and type = 'assistant_message'
                      and payload_json like '%quota reached%'""",
                chunk,
            ).fetchall()
    finally:
        conn.close()

    run_by_id = {r["run_id"]: r for r in runs}
    per = {}

    def bucket(inst_id, driver=None):
        if inst_id not in per:
            meta = instances.get(inst_id) or {
                "id": inst_id,
                "driver": driver or inst_id,
                "displayName": inst_id,
                "enabled": False,
                "registered": False,
            }
            per[inst_id] = {
                **meta,
                "runs": [],
                "quotaEvents": [],
            }
        return per[inst_id]

    for inst_id, meta in instances.items():
        bucket(inst_id, meta["driver"])
    for r in runs:
        if r["inst"]:
            bucket(r["inst"], r["provider"])["runs"].append(r)

    for q in quota_rows:
        run = run_by_id.get(q["run_id"])
        text = q["text"] or ""
        kind_m = QUOTA_RE.search(text)
        reset_m = RESET_RE.search(text)
        if not run or not kind_m or not reset_m:
            continue
        h, m, s = (int(x or 0) for x in reset_m.groups())
        seen_at = parse_ts(q["updated_at"])
        if not seen_at:
            continue
        bucket(run["inst"], run["provider"])["quotaEvents"].append(
            {
                "kind": "third_party" if kind_m.group(1).lower().startswith("third") else "individual",
                "model": run["model"],
                "seenAt": seen_at,
                "resetAt": seen_at + timedelta(hours=h, minutes=m, seconds=s),
                "message": text.strip().lstrip("⚠").strip(),
            }
        )

    day_ago, week_ago = now - timedelta(days=1), now - timedelta(days=7)
    result = []
    for inst in per.values():
        runs_sorted = sorted(inst["runs"], key=lambda r: r["requested_at"] or "")
        completed = [r for r in runs_sorted if r["status"] == "completed"]
        running = [r for r in runs_sorted if r["status"] in ("queued", "preparing", "starting", "running", "waiting")]
        last_run = runs_sorted[-1] if runs_sorted else None
        last_ok = completed[-1] if completed else None

        def window(since):
            stats = {"completed": 0, "failed": 0, "cancelled": 0}
            for r in runs_sorted:
                ts = parse_ts(r["requested_at"])
                if ts and ts >= since and r["status"] in stats:
                    stats[r["status"]] += 1
            return stats

        # A quota block stays active until its reset time, unless a later run
        # with the same model on the same instance completed successfully.
        latest = {}
        for ev in sorted(inst["quotaEvents"], key=lambda e: e["seenAt"]):
            latest[(ev["kind"], ev["model"])] = ev
        blocks = []
        for ev in latest.values():
            if ev["resetAt"] <= now:
                continue
            cleared = any(
                r["model"] == ev["model"] and (parse_ts(r["requested_at"]) or now) > ev["seenAt"]
                for r in completed
            )
            if not cleared:
                blocks.append(ev)
        blocks.sort(key=lambda e: e["resetAt"])

        recent_models = {
            r["model"]
            for r in runs_sorted
            if r["model"] and (parse_ts(r["requested_at"]) or now) >= week_ago
        }
        blocked_models = {b["model"] for b in blocks if b["model"]}
        # "Quota sebagian": only some of the models used this week are blocked,
        # so the provider is still usable for the remaining models.
        partial_quota = (
            bool(blocks)
            and all(b["model"] for b in blocks)
            and any(model not in blocked_models for model in recent_models)
        )

        if not inst["enabled"]:
            status = "disabled"
        elif running:
            status = "busy"
        elif blocks:
            status = "partial" if partial_quota else "quota"
        elif last_run and last_run["status"] == "failed":
            status = "error"
        elif not runs_sorted:
            status = "unused"
        else:
            status = "ready"

        result.append(
            {
                "id": inst["id"],
                "driver": inst["driver"],
                "displayName": inst["displayName"],
                "enabled": inst["enabled"],
                "registered": inst["registered"],
                "status": status,
                "running": len(running),
                "lastRunAt": iso(parse_ts(last_run["requested_at"])) if last_run else None,
                "lastRunStatus": last_run["status"] if last_run else None,
                "lastModel": last_run["model"] if last_run else None,
                "lastSuccessAt": iso(parse_ts(last_ok["completed_at"] or last_ok["requested_at"])) if last_ok else None,
                "last24h": window(day_ago),
                "last7d": window(week_ago),
                "totalRuns": len(runs_sorted),
                "quotaBlocks": [
                    {
                        "kind": b["kind"],
                        "model": b["model"],
                        "seenAt": iso(b["seenAt"]),
                        "resetAt": iso(b["resetAt"]),
                        "secondsLeft": int((b["resetAt"] - now).total_seconds()),
                        "message": b["message"],
                    }
                    for b in blocks
                ],
            }
        )

    order = {"busy": 0, "ready": 1, "partial": 2, "unused": 3, "error": 4, "quota": 5, "disabled": 6}
    result.sort(key=lambda x: (order.get(x["status"], 9), x["id"]))
    enabled = [x for x in result if x["enabled"]]
    return {
        "generatedAt": iso(now),
        "timezone": "Asia/Jakarta",
        "version": VERSION,
        "summary": {
            "instances": len(result),
            "enabled": len(enabled),
            "usable": sum(1 for x in enabled if x["status"] in ("ready", "busy", "unused", "partial")),
            "quotaBlocked": sum(1 for x in result if x["quotaBlocks"]),
            "quotaPartial": sum(1 for x in result if x["status"] == "partial"),
            "busy": sum(1 for x in result if x["status"] == "busy"),
        },
        "instances": result,
    }


STATUS_LABEL = {
    "ready": "Siap",
    "busy": "Sedang dipakai",
    "partial": "Kuota sebagian",
    "quota": "Kuota habis",
    "error": "Gagal terakhir",
    "unused": "Belum dipakai",
    "disabled": "Nonaktif",
}
KIND_LABEL = {"individual": "kuota individu", "third_party": "kuota pihak ketiga"}


def human_left(seconds):
    seconds = max(0, int(seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d} hari {h} jam"
    if h:
        return f"{h} jam {m} mnt"
    return f"{m} mnt"


def local_str(value):
    dt = parse_ts(value)
    return dt.astimezone(LOCAL_TZ).strftime("%d %b %H:%M") if dt else "-"


def print_table(data):
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    tint = {"ready": "32", "busy": "36", "partial": "33", "quota": "33", "error": "31", "unused": "37", "disabled": "90"}

    def paint(text, code):
        return f"\033[{code}m{text}\033[0m" if color else text

    s = data["summary"]
    print(
        f"NALAR provider monitor {data['version']} - {local_str(data['generatedAt'])} WIB\n"
        f"{s['usable']} dari {s['enabled']} provider aktif siap dipakai, "
        f"{s['quotaBlocked']} terkena kuota"
        + (f" ({s['quotaPartial']} sebagian)" if s.get("quotaPartial") else "")
        + f", {s['busy']} sedang jalan.\n"
    )
    header = f"{'PROVIDER':<26} {'STATUS':<16} {'24J ok/gagal':<13} {'SUKSES TERAKHIR':<16} MODEL TERAKHIR"
    print(header)
    print("-" * len(header))
    for x in data["instances"]:
        name = f"{x['displayName']} ({x['id']})"[:26]
        label = STATUS_LABEL.get(x["status"], x["status"])
        d = x["last24h"]
        print(
            f"{name:<26} {paint(f'{label:<16}', tint.get(x['status'], '0'))} "
            f"{str(d['completed']) + '/' + str(d['failed']):<13} "
            f"{local_str(x['lastSuccessAt']):<16} {x['lastModel'] or '-'}"
        )
        for b in x["quotaBlocks"]:
            print(
                f"{'':<26}   - {KIND_LABEL[b['kind']]} {b['model'] or ''}: reset {local_str(b['resetAt'])} WIB "
                f"(dalam {human_left(b['secondsLeft'])})"
            )


class Cache:
    def __init__(self, userdata, ttl=20):
        self.userdata, self.ttl = userdata, ttl
        self.lock = threading.Lock()
        self.value, self.at = None, 0.0

    def get(self):
        with self.lock:
            if self.value is None or time.time() - self.at > self.ttl:
                self.value, self.at = collect(self.userdata), time.time()
            return self.value


def make_handler(cache, base_path=""):
    base = base_path.rstrip("/")
    page = (HERE / "dashboard.html").read_bytes()
    manifest = (HERE / "manifest.webmanifest").read_bytes()
    service_worker = (HERE / "sw.js").read_bytes()
    offline = (HERE / "offline.html").read_bytes()
    icons = {p.name: p.read_bytes() for p in (HERE / "icons").glob("*.png")}
    logo_path = HERE.parent / "assets" / "nalar-logo.png"
    logo = logo_path.read_bytes() if logo_path.exists() else b""
    robots = b"User-agent: *\nDisallow: /\n"
    security_headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; connect-src 'self'; manifest-src 'self'; "
            "worker-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        ),
    }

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
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if base:
                if path == base:
                    self.send_response(308)
                    self.send_header("Location", base + "/")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if not path.startswith(base + "/"):
                    self._send(404, b"not found", "text/plain")
                    return
                path = path[len(base) :]

            if path in ("/", "/index.html"):
                self._send(200, page, "text/html; charset=utf-8")
            elif path == "/api/status":
                try:
                    body = json.dumps(cache.get()).encode()
                    self._send(200, body, "application/json")
                except Exception as exc:
                    print(f"monitor: status error: {exc}", file=sys.stderr)
                    self._send(500, json.dumps({"error": str(exc)}).encode(), "application/json")
            elif path == "/manifest.webmanifest":
                self._send(200, manifest, "application/manifest+json; charset=utf-8", "no-cache")
            elif path == "/sw.js":
                scope = (base or "") + "/"
                self._send(
                    200,
                    service_worker,
                    "text/javascript; charset=utf-8",
                    "no-cache",
                    {"Service-Worker-Allowed": scope},
                )
            elif path == "/offline.html":
                self._send(200, offline, "text/html; charset=utf-8", "no-cache")
            elif path.startswith("/icons/"):
                name = path[len("/icons/") :]
                if "/" not in name and name in icons:
                    self._send(200, icons[name], "image/png", "public, max-age=86400")
                else:
                    self._send(404, b"not found", "text/plain")
            elif path == "/logo.png" and logo:
                self._send(200, logo, "image/png", "public, max-age=86400")
            elif path == "/favicon.ico" and "favicon-32.png" in icons:
                self._send(200, icons["favicon-32.png"], "image/png", "public, max-age=86400")
            elif path == "/robots.txt":
                self._send(200, robots, "text/plain; charset=utf-8")
            elif path == "/healthz":
                self._send(200, b"ok", "text/plain")
            else:
                self._send(404, b"not found", "text/plain")

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Monitor provider NALAR (read-only).")
    ap.add_argument("--userdata", type=Path, default=default_userdata(), help="Folder userdata NALAR (default: $T3CODE_HOME/userdata)")
    ap.add_argument("--json", action="store_true", help="Cetak status sebagai JSON")
    ap.add_argument("--serve", action="store_true", help="Jalankan dashboard web")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--base-path", default="", help="Prefix publik dashboard, mis. /monitor")
    args = ap.parse_args()

    if not (args.userdata / "statev2.sqlite").exists():
        sys.exit(f"statev2.sqlite tidak ditemukan di {args.userdata}")

    base_path = args.base_path.strip()
    if base_path and not base_path.startswith("/"):
        base_path = "/" + base_path
    base_path = base_path.rstrip("/")
    if base_path == "/":
        base_path = ""

    if args.serve:
        server = ThreadingHTTPServer((args.host, args.port), make_handler(Cache(args.userdata), base_path))
        print(f"Dashboard monitor provider NALAR: http://{args.host}:{args.port}{base_path}/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    data = collect(args.userdata)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print_table(data)


if __name__ == "__main__":
    main()
