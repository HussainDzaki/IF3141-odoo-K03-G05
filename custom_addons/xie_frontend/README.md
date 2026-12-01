# Xie Frontend

Antarmuka kustom di dalam klien web Odoo (tanpa aplikasi terpisah, sesuai AR-05).

- Tema "Linen & Walnut": variabel warna/font Odoo, navbar, kartu kanban, form, list, search panel.
- Halaman login dua kolom.
- Aplikasi **Beranda** (`ir.actions.client` tag `xie_dashboard`, komponen OWL): KPI, progres proyek,
  tugas per tahap & status, linimasa (proyek / tugas per proyek / per penanggung jawab), tugas terlambat,
  beban kerja Design Team dengan filter periode, dokumen terbaru. Mencakup FR-06, FR-08, FR-14.
- Data dasbor dari `xie.dashboard.get_dashboard_data` memakai hak akses pengguna (tanpa `sudo`).
