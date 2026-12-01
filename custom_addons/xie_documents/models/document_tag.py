from odoo import fields, models


class XieDocumentTagCategory(models.Model):
    _name = "xie.document.tag.category"
    _description = "Kategori Tag Dokumen"
    _order = "sequence, name"

    name = fields.Char(string="Kategori", required=True)
    sequence = fields.Integer(default=10)
    tag_ids = fields.One2many("xie.document.tag", "category_id", string="Daftar Tag")

    _sql_constraints = [
        ("name_uniq", "unique(name)", "Nama kategori tag harus unik."),
    ]


class XieDocumentTag(models.Model):
    _name = "xie.document.tag"
    _description = "Tag Dokumen"
    _order = "category_id, sequence, name"

    name = fields.Char(string="Tag", required=True)
    category_id = fields.Many2one(
        "xie.document.tag.category", string="Kategori", required=True, ondelete="cascade"
    )
    sequence = fields.Integer(default=10)
    color = fields.Integer(string="Warna")

    _sql_constraints = [
        ("name_category_uniq", "unique(name, category_id)", "Tag sudah ada pada kategori ini."),
    ]
