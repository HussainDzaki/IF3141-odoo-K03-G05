{
    "name": "Xie Project",
    "summary": "Alur kerja desain CV Xie Interior: peran, Kanban, feedback klien, pengingat tenggat, dan integrasi dokumen",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141",
    "category": "Services/Project",
    "depends": ["project", "mail", "xie_documents"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/project_data.xml",
        "data/cron.xml",
        "views/task_feedback_views.xml",
        "views/project_task_type_views.xml",
        "views/project_project_views.xml",
        "views/project_task_views.xml",
        "views/xie_document_views.xml",
        "views/project_closure_views.xml",
        "views/client_review_views.xml",
        "views/res_users_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "xie_project/static/src/scss/project.scss",
        ],
    },
}
