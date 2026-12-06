# NALAR Development Hub (`/development`)

Papan monitoring pengembangan aplikasi ekosistem NALAR / Bangkit Beruang di **`https://nalar.bangkit.io/development`**.

## Arsitektur Hybrid & Akses
- **Publik (Read-Only):** Siapa pun dapat membuka `/development/` dan `/development/api/board` untuk memantau 6 kolom Kanban, riwayat commit Git, aktivitas thread T3 NALAR, serta hasil health check HTTP/SSL domain `*.bangkit.io`.
- **Admin (Terkunci Authelia 2FA):** Route `/development/login` dan `/development/api/admin/*` dilindungi middleware `nalar-authelia` di Traefik sekaligus diverifikasi ulang oleh server Python ke `http://nalar-authelia:9091/api/authz/forward-auth`. Setelah login 2FA, admin dapat menggeser kartu antar kolom, menambah ide/aplikasi baru, menyunting deskripsi & catatan error manual, serta menambahkan catatan fitur/riwayat ke database SQLite (`dev_board.sqlite`).

## 6 Kolom Kanban
1. `brainstorm` — Brainstorming & Ide
2. `ui_design` — Desain UI
3. `development` — Development
4. `testing` — Testing & Audit
5. `production` — Production (Live)
6. `issue` — Issue / Error

## Pemakaian Lokal
```bash
# JSON snapshot
python3 nalar_development.py --json

# Web server lokal dengan akses admin untuk uji coba di 127.0.0.1
python3 nalar_development.py --serve --host 127.0.0.1 --port 8788 --base-path /development --local-dev-admin
```
