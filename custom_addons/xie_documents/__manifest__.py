{
    "name": "Xie Documents",
    "summary": "Arsip dokumen desain terpusat: folder workspace, tag, versi, unggah massal, dan tautan berbagi",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141",
    "category": "Productivity/Documents",
    "depends": ["base", "mail"],
    "application": True,
    # Urutan penting: security dulu, lalu data yang dirujuk view (tag), lalu view dan menu.
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/document_data.xml",
        "views/document_folder_views.xml",
        "views/document_tag_views.xml",
        "views/document_views.xml",
        "views/document_share_views.xml",
        "views/share_templates.xml",
        "wizard/upload_wizard_views.xml",
        "wizard/version_wizard_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "xie_documents/static/src/scss/documents.scss",
        ],
    },
}
