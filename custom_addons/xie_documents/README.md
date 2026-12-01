# Xie Documents

Arsip dokumen desain terpusat untuk Odoo 17 Community, pengganti fungsi inti Odoo Documents (Enterprise).

- Folder workspace bertingkat, kategori tag, tag, tampilan galeri dengan panel folder/tag (FR-04)
- Unggah Massal + tag "Migrasi" + daftar verifikasi (ukuran, checksum SHA-1, pengunggah) (FR-09)
- Supplier & tanggal pemeriksaan harga wajib untuk tag "Penawaran Supplier" (FR-10)
- Tautan berbagi publik: token acak, hak lihat/unduh, kedaluwarsa, cabut, jumlah akses (`/xie/share/<token>`) (FR-11)
- Riwayat versi: unggah versi baru, unduh, pulihkan (FR-12)
- Arsip (bukan hapus) untuk Pengguna; hapus permanen hanya Pengelola (QR-01)
- Dialog konfirmasi sebelum arsip, pulihkan, hapus permanen, dan versi baru; notifikasi hasil setelah setiap tindakan pada berkas; dokumen terarsip hanya-baca (QR-05, QR-01)

Grup: **Pengguna** (unggah, tag, bagikan, arsip) dan **Pengelola** (folder, tag, hapus, semua tautan).
Berkas disimpan sebagai `ir.attachment` (filestore); `xie.document` hanya merujuknya.
