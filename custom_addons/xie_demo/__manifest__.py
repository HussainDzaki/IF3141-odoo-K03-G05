{
    "name": "Xie Demo Data",
    "summary": "Data contoh CV Xie Interior untuk presentasi dan UAT (pengguna per peran, proyek, tugas, dokumen)",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141",
    "category": "Hidden",
    "depends": ["xie_frontend"],
    # Template memakai --without-demo=all, jadi data contoh dimuat sebagai data biasa
    # di modul terpisah yang hanya dipasang bila dibutuhkan.
    "data": ["data/demo_users.xml"],
    "post_init_hook": "post_init_hook",
}
