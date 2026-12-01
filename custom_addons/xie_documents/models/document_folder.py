from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class XieDocumentFolder(models.Model):
    _name = "xie.document.folder"
    _description = "Folder Workspace Dokumen"
    _parent_name = "parent_id"
    # _parent_store mengisi parent_path sehingga pencarian child_of cepat.
    _parent_store = True
    _order = "sequence, complete_name"
    _rec_name = "complete_name"

    name = fields.Char(string="Nama Folder", required=True)
    complete_name = fields.Char(
        string="Path Lengkap", compute="_compute_complete_name", store=True, recursive=True
    )
    parent_id = fields.Many2one(
        "xie.document.folder", string="Folder Induk", index=True, ondelete="restrict"
    )
    parent_path = fields.Char(index=True, unaccent=False)
    child_ids = fields.One2many("xie.document.folder", "parent_id", string="Subfolder")
    sequence = fields.Integer(default=10)
    description = fields.Text(string="Keterangan")
    owner_id = fields.Many2one(
        "res.users", string="Pemilik Workspace", default=lambda self: self.env.user
    )
    color = fields.Integer(string="Warna")
    active = fields.Boolean(default=True)
    document_ids = fields.One2many("xie.document", "folder_id", string="Dokumen")
    document_count = fields.Integer(string="Jumlah Dokumen", compute="_compute_document_count")

    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for folder in self:
            if folder.parent_id:
                folder.complete_name = f"{folder.parent_id.complete_name} / {folder.name}"
            else:
                folder.complete_name = folder.name

    def _compute_document_count(self):
        Document = self.env["xie.document"]
        for folder in self:
            # Termasuk dokumen di subfolder agar angka pada kartu folder bermakna.
            folder.document_count = Document.search_count([("folder_id", "child_of", folder.id)])

    @api.constrains("parent_id")
    def _check_parent(self):
        if not self._check_recursion():
            raise ValidationError(_("Folder tidak boleh menjadi induk dari dirinya sendiri."))

    def action_share(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bagikan Folder"),
            "res_model": "xie.document.share",
            "view_mode": "form",
            "views": [(self.env.ref("xie_documents.xie_document_share_view_form_dialog").id, "form")],
            "target": "new",
            "context": {"default_share_type": "folder", "default_folder_id": self.id},
        }

    def action_open_documents(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("xie_documents.xie_document_action")
        action["context"] = {
            "searchpanel_default_folder_id": self.id,
            "default_folder_id": self.id,
        }
        return action
