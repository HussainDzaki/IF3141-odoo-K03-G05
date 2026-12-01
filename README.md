# Sistem Manajemen Proyek dan Dokumen Terpusat — CV Xie Interior

Sistem ERP berbasis **Odoo 17 Community** untuk CV Xie Interior (tugas besar IF3141 Sistem Informasi). Sistem ini menggantikan koordinasi tugas lewat grup WhatsApp dan penyimpanan berkas di perangkat pribadi dengan satu tempat terpusat untuk:

- mengelola proyek desain interior, tahapan kerja, dan penugasan Design Team;
- mencatat feedback dan persetujuan klien beserta batas revisi;
- menyimpan berkas desain dengan folder, tag, riwayat versi, dan tautan berbagi;
- memantau progres, tenggat, dan beban kerja melalui dasbor.

## Kelompok 05 - K03

| NIM | Nama |
|---|---|
| 13524045 | Ahmad Zaky Robbani |
| 13524051 | Mikhael Andrian Yonatan |
| 13524060 | Steven Tan |
| 13524084 | Dzaki Ahmad Al Hussainy |
| 13524129 | Eduard Daniel Ariajaya |

## Fitur

**Proyek dan tugas** (Odoo Project + `xie_project`)
- Empat peran berjenjang dengan hak akses berbeda, plus menu Daftar Hak Akses (FR-01).
- Tahapan standar otomatis pada proyek baru: Mood Board, Desain, Revisi, Persetujuan Klien, Validasi Material, Kirim ke Produksi, Selesai. Setiap tugas punya rencana mulai dan indikator tenggat aman/mendekati/terlambat (FR-02).
- Tab **Feedback Klien** pada tugas dengan nomor putaran otomatis. Revisi mayor dibatasi 3 kali (FR-03).
- Keputusan klien memindahkan tahap dan status tugas, dan berkas bukti ditandai (FR-13).
- Notifikasi penugasan, pengingat H-1, dan pengingat terlambat melalui Inbox, serta surel bila SMTP diatur (FR-07).
- Tugas "Validasi Harga Material" dibuat otomatis untuk setiap proyek (FR-10).
- Kalender proyek dan kalender tugas (FR-14).
- **Penutupan proyek** (FR-16):
  - Proyek bisa ditandai Selesai atau Dibatalkan.
  - Proyek yang sudah ditutup bisa diarsipkan bersama tugas dan dokumennya.
  - Proyek terarsip bisa ditinjau ulang dalam mode hanya-baca.
  - Hapus permanen hanya oleh Operational/Director.

**Dokumen** (`xie_documents`, pengganti Odoo Documents yang hanya ada di Enterprise)
- Folder workspace bertingkat. Setiap proyek otomatis mendapat folder sendiri (FR-04).
- Tag dan tampilan galeri dengan panel folder dan tag (FR-04).
- Lampiran pada kartu tugas otomatis masuk ke folder proyek (FR-05).
- Unggah Massal dengan tag "Migrasi" dan daftar verifikasi checksum SHA-1 (FR-09).
- Riwayat versi: unggah versi baru, unduh, dan pulihkan versi lama (FR-12).
- Tautan berbagi publik dengan hak lihat/unduh, masa kedaluwarsa, pencabutan, dan jumlah akses (FR-11).
- Dokumen diarsipkan, bukan langsung dihapus, sehingga bisa dipulihkan (QR-01).
- Dialog konfirmasi sebelum tindakan berisiko dan notifikasi hasil setelahnya (QR-05).

**Klien**
- Klien membuka tautan peninjauan tanpa login, melihat berkas, lalu memilih **Setujui** atau **Minta Revisi**. Satu tautan hanya menerima satu keputusan (FR-15).

**Antarmuka** (`xie_frontend`)
- Tema kustom dan halaman login dua kolom.
- Aplikasi **Beranda** (dasbor OWL) berisi:
  - KPI dan progres per proyek (FR-06);
  - tugas per tahap dan status, serta tugas terlambat (FR-06);
  - linimasa proyek/tugas (FR-14);
  - beban kerja Design Team per periode (FR-08);
  - dokumen terbaru.

## Peran pengguna

| Peran | Hak utama |
|---|---|
| **Director** | Semua hak Operational; memantau seluruh proyek dari Beranda |
| **Operational** | Membuat proyek, mengatur pengguna (akun demo juga Administrator Sistem), validasi harga supplier, hapus permanen proyek terarsip |
| **Designer Supervisor** | Mengatur tahapan, tugas, folder dan tag, mencatat/mengubah feedback, menutup dan mengarsipkan proyek |
| **Design Team** | Mengerjakan tugas, mengunggah berkas dan versi, mencatat feedback, membuat tautan berbagi |
| **Klien** (tanpa akun) | Melihat berkas dan memberi keputusan melalui tautan peninjauan |

Grup bersifat berantai: setiap peran mewarisi hak peran di bawahnya.

## Modul

| Modul | Jenis | Isi |
|---|---|---|
| `xie_documents` | Dibuat dari nol | Folder, tag, dokumen, versi, unggah massal, tautan berbagi, halaman publik `/xie/share/<token>` |
| `xie_project` | Kustomisasi Odoo Project | Peran, tahapan, feedback/persetujuan klien, sinkronisasi lampiran, pengingat, kalender, beban kerja, penutupan proyek |
| `xie_frontend` | Antarmuka | Tema, halaman login, aplikasi Beranda |
| `xie_demo` | Data contoh | Akun per peran, 4 proyek, tugas, feedback, dokumen. **Hanya untuk demo/UAT** |
| `starter_cats` | Contoh template | Acuan struktur modul dari template IF3141; tidak dipakai sistem |

Urutan dependensi: `xie_documents` → `xie_project` → `xie_frontend` → `xie_demo`.

## Menjalankan

Prasyarat:
- Docker (Docker Desktop di Windows/Mac) dan Git.
- Python 3.11, hanya untuk lint/IDE.

```bash
cp .env.example .env        # Windows: copy .env.example .env, lalu ubah POSTGRES_PASSWORD
docker compose up -d
# pasang sistem + data contoh (tanpa data contoh: -i xie_frontend)
docker compose run --rm web odoo -d odoo_app -i xie_demo --stop-after-init
docker compose restart web
```

Buka http://localhost:8069.

### Akun demo

Semua akun memakai kata sandi `xie12345`.

| Login | Nama | Peran |
|---|---|---|
| `director` | Lina Hartono | Director |
| `operational` | Rudi Santoso | Operational + Administrator Sistem |
| `supervisor` | Maya Wijaya | Designer Supervisor |
| `dewi`, `bayu`, `nadia` | Dewi Lestari, Bayu Pratama, Nadia Putri | Design Team |

Akun bawaan `admin`/`admin` juga tersedia. **Ganti kata sandinya** dan jangan pakai akun demo di produksi.

### Di mana fiturnya

| Kebutuhan | Menu |
|---|---|
| Ringkasan progres, tenggat, beban kerja | **Beranda** |
| Proyek, papan Kanban tugas, kalender | **Project** |
| Feedback klien semua tugas | Project → Feedback Klien |
| Proyek selesai/dibatalkan yang diarsipkan | Project → Project → **Arsip Proyek** |
| Laporan beban kerja | Project → Laporan → Beban Kerja Design Team |
| Berkas, unggah massal, tautan berbagi | **Documents** |
| Hak akses pengguna | Settings → Users → Daftar Hak Akses |

### Alur singkat persetujuan klien

1. Design Team mengunggah mood board atau desain sebagai lampiran tugas. Berkas otomatis masuk ke folder proyek di Documents.
2. Di tugas, Design Team klik **Minta Persetujuan Klien**, lalu **Buat Tautan**, dan mengirim tautannya ke klien.
3. Klien memilih **Setujui** atau **Minta Revisi**. Sistem mencatat feedback, memindahkan tahap tugas, dan memberi tahu tim.
4. Setelah proyek selesai, Supervisor klik **Tandai Selesai** lalu **Arsipkan**. Proyek tetap bisa ditinjau di Arsip Proyek.

## Perintah

| Keperluan | Perintah |
|---|---|
| Mulai / berhenti (data tetap) | `docker compose up -d` / `docker compose down` |
| Berhenti dan **MENGHAPUS data** | `docker compose down -v` |
| Lihat log | `docker compose logs -f web` |
| Setelah mengubah Python | `docker compose restart web` |
| Upgrade modul sistem | `docker compose run --rm web odoo -d odoo_app -u xie_documents,xie_project,xie_frontend --stop-after-init` |
| Test sistem | `docker compose run --rm web odoo -d odoo_test -i xie_project --test-enable --test-tags /xie_documents,/xie_project --stop-after-init --without-demo=all` |
| Backup / restore database | `./scripts/export_db.sh` / `./scripts/import_db.sh` (Windows: `.cmd`) |

Catatan:
- **Pakai `run`, bukan `exec`.** Gunakan `docker compose run --rm web odoo ...`, karena hanya `run` yang memasang koneksi database dari `.env`.
- **Kapan perlu upgrade modul.** Perubahan XML dan Python dimuat ulang otomatis (`--dev=reload,xml`). Perubahan model, security, dan menu tetap perlu **upgrade modul**.
- **Menjalankan test kedua kali.** Pada `odoo_test` yang sama, ganti `-i` dengan `-u`.
- **Backup dan restore.** Backup menyimpan dump database dan filestore ke `dump/`, yang tidak di-commit.
  - Restore **menimpa** database `ODOO_DB_NAME`.
  - Dump harus dipulihkan ke nama database yang sama dengan saat di-export.
- **Data bersama tim** ditulis sebagai XML di modul (`data/`) atau sebagai data contoh di `xie_demo`, bukan sebagai dump database.

## Struktur repository

| Path | Isi |
|---|---|
| `spec.md` | Spesifikasi kebutuhan sistem (FR, QR, IW/OW, batasan) |
| `context/` | Konteks untuk programmer: arsitektur, peran, model, alur, keterlacakan ke pemodelan, debugging, dan aturan perubahan |
| `CHANGELOG.md` | Log perubahan sistem |
| `.mcp.json` | Server MCP draw.io untuk Claude Code |
| `custom_addons/` | Modul Odoo (di-mount ke `/mnt/extras-addons`); README di setiap modul |
| `config/odoo.conf` | Konfigurasi development |
| `config/odoo.prod.conf.example` | Contoh konfigurasi deployment |
| `scripts/` | Skrip backup/restore |
| `dump/` | Hasil backup (di-ignore git) |

## IDE dan lint

Salin source Odoo agar editor bisa melakukan autocomplete (±70 MB, di-ignore git):

```bash
mkdir .odoo-src
docker compose run --rm -T --no-deps --entrypoint tar web cf - -C /usr/lib/python3/dist-packages --exclude=static --exclude=i18n --exclude=i18n_extra --exclude='l10n_*' --exclude='*.po' --exclude='*.pot' --exclude=demo --exclude=__pycache__ odoo | tar xf - -C .odoo-src
```

Di VS Code, tambahkan `{ "python.analysis.extraPaths": ["./.odoo-src"] }`. Untuk lint:

```bash
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pylint --rcfile=.pylintrc custom_addons/xie_documents custom_addons/xie_project custom_addons/xie_frontend custom_addons/xie_demo
```

## Troubleshooting

- **Tidak bisa login dengan akun demo**: database belum berisi `xie_demo`. Jalankan perintah install `-i xie_demo` di atas.
- **Tampilan belum berubah setelah update**: muat ulang paksa browser dengan Ctrl/Cmd + Shift + R.
- **Port 8069 terpakai**: ubah `ODOO_PORT` di `.env`, lalu jalankan `docker compose up -d`.
- **`variable is missing a value`**: `.env` belum dibuat atau belum diisi.
- **Skrip `.sh` error `Permission denied` atau `\r`**: jalankan `chmod +x scripts/*.sh` dan pastikan line ending LF.
- **Modul tidak muncul di Apps**: aktifkan Developer Mode, lalu **Apps → Update Apps List**.

## Deployment dan keamanan

Konfigurasi repository ini untuk development lokal: kredensial diambil dari `.env`, port database tidak dibuka, dan `admin_passwd` tidak diset. Untuk deployment:

- mulai dari `config/odoo.prod.conf.example`, lalu set `admin_passwd`, `list_db = False`, `proxy_mode`, jumlah worker, dan batas memori;
- jangan memakai `--dev`;
- pasang reverse proxy HTTPS (QR-02);
- atur Outgoing Mail Server agar pengingat juga terkirim lewat surel (FR-07);
- jangan memasang `xie_demo`.
