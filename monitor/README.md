# Monitor Provider NALAR

Alat baca-saja untuk memantau akun/provider AI yang terpasang di NALAR:
status aktif, run 24 jam/7 hari, model terakhir, dan sisa waktu reset kuota
yang diparsing dari pesan provider ("Resets in …").

Tidak menulis apa pun ke database NALAR dan tidak butuh dependensi Python
eksternal (cukup Python 3.9+).

## Pemakaian

```bash
# Tabel di terminal
python3 nalar_monitor.py

# JSON (untuk skrip/lark)
python3 nalar_monitor.py --json

# Dashboard web
python3 nalar_monitor.py --serve --port 8787
```

Dashboard: <http://127.0.0.1:8787> — diperbarui otomatis tiap 30 detik.

Jika NALAR berjalan di VPS, buka dari laptop lewat SSH tunnel:

```bash
ssh -L 8787:127.0.0.1:8787 root@<vps-nalar>
# lalu buka http://127.0.0.1:8787 di browser
```

Untuk menjalankan terus di latar belakang:

```bash
nohup python3 nalar_monitor.py --serve --port 8787 \
  >/tmp/nalar-monitor.log 2>&1 &
```

## Opsi

| Opsi | Default | Keterangan |
|---|---|---|
| `--userdata` | `$T3CODE_HOME/userdata` (`/data/t3/userdata`) | Folder data NALAR |
| `--json` | – | Cetak status sebagai JSON |
| `--serve` | – | Jalankan dashboard web |
| `--host` | `127.0.0.1` | Alamat bind dashboard |
| `--port` | `8787` | Port dashboard |

## Status

- **Siap** — tidak ada kuota aktif dan run terakhir tidak gagal.
- **Sedang dipakai** — ada run yang sedang berjalan.
- **Kuota sebagian** — hanya sebagian model yang kena batas; model lain masih bisa dipakai.
- **Kuota habis** — semua model yang dipakai seminggu terakhir sedang kena batas.
- **Gagal terakhir** — run terakhir gagal bukan karena kuota.
- **Belum dipakai / Nonaktif** — belum ada run, atau dimatikan di settings NALAR.

Kuota dianggap pulih lebih awal bila run berikutnya dengan model yang sama
di akun itu berhasil, tanpa menunggu waktu reset yang tertulis di pesan.
