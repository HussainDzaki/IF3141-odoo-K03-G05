{
    "name": "Xie Frontend",
    "summary": "Tema antarmuka CV Xie Interior, halaman login, dan dasbor progres proyek",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141",
    "category": "Themes/Backend",
    "depends": ["web", "xie_project"],
    "application": True,
    "data": [
        "views/webclient_templates.xml",
        "views/dashboard_views.xml",
    ],
    "assets": {
        # Variabel dimuat SEBELUM variabel bawaan agar nilai !default milik Odoo tidak dipakai.
        "web._assets_primary_variables": [
            ("before", "web/static/src/scss/primary_variables.scss",
             "xie_frontend/static/src/scss/primary_variables.scss"),
        ],
        "web.assets_backend": [
            "xie_frontend/static/src/scss/backend.scss",
            "xie_frontend/static/src/dashboard/**/*",
        ],
        "web.assets_frontend": [
            "xie_frontend/static/src/scss/login.scss",
        ],
    },
}
