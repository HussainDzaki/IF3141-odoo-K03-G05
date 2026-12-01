from odoo import _, fields, models
from odoo.exceptions import UserError


class XieDocumentUploadWizard(models.TransientModel):
    _name = "xie.document.upload.wizard"
    _description = "Unggah Massal Dokumen"

    folder_id = fields.Many2one("xie.document.folder", string="Folder Tujuan", required=True)
    tag_ids = fields.Many2many("xie.document.tag", string="Tag Dokumen")
    attachment_ids = fields.Many2many(
        "ir.attachment", "xie_upload_wizard_attachment_rel", "wizard_id", "attachment_id",
        string="Berkas",
    )
    is_migration = fields.Boolean(
        string="Migrasi Dokumen Proyek Aktif",
        help="Tambahkan tag 'Migrasi' agar hasil unggahan dapat diverifikasi terhadap data asal.",
    )

    def _xie_document_vals(self, attachment):
        tags = self.tag_ids
        if self.is_migration:
            tags |= self.env.ref("xie_documents.tag_migration")
        return {
            "name": attachment.name,
            "folder_id": self.folder_id.id,
            "tag_ids": [(6, 0, tags.ids)],
            "attachment_id": attachment.id,
        }

    def action_upload(self):
        self.ensure_one()
        if not self.attachment_ids:
            raise UserError(_("Pilih minimal satu berkas untuk diunggah."))
        docs = self.env["xie.document"].create(
            [self._xie_document_vals(att) for att in self.attachment_ids]
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Hasil Unggahan (%s berkas)", len(docs)),
            "res_model": "xie.document",
            "view_mode": "tree,form",
            "views": [(self.env.ref("xie_documents.xie_document_view_tree_verify").id, "tree"),
                      (False, "form")],
            "domain": [("id", "in", docs.ids)],
        }
