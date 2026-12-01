from odoo import fields, models

STAGE_ROLES = [
    ("moodboard", "Mood Board"),
    ("design", "Desain"),
    ("revision", "Revisi"),
    ("approval", "Persetujuan Klien"),
    ("material", "Validasi Material"),
    ("production", "Kirim ke Produksi"),
    ("done", "Selesai"),
]


class ProjectTaskType(models.Model):
    _inherit = "project.task.type"

    xie_stage_role = fields.Selection(
        STAGE_ROLES, string="Fungsi Tahap",
        help="Dipakai sistem untuk memindahkan tugas otomatis, mis. saat klien menyetujui desain.",
    )
    xie_default = fields.Boolean(
        string="Tahap Standar Proyek Baru",
        help="Tahap ini otomatis dipasang pada setiap proyek baru.",
    )
