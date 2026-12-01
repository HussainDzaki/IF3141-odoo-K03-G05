from odoo import _, fields, models

from .notify import xie_label, xie_notify


class XieDocumentVersion(models.Model):
    _name = "xie.document.version"
    _description = "Riwayat Versi Dokumen"
    _order = "document_id, version_no desc"

    document_id = fields.Many2one(
        "xie.document", string="Dokumen", required=True, ondelete="cascade", index=True
    )
    version_no = fields.Integer(string="Versi", required=True)
    attachment_id = fields.Many2one(
        "ir.attachment", string="Berkas", required=True, ondelete="cascade"
    )
    name = fields.Char(related="attachment_id.name", string="Nama Berkas")
    file_size = fields.Integer(related="attachment_id.file_size", string="Ukuran (byte)")
    checksum = fields.Char(related="attachment_id.checksum", string="Checksum SHA-1")
    uploaded_by = fields.Many2one("res.users", string="Diunggah oleh")
    uploaded_on = fields.Datetime(string="Waktu Unggah")

    def action_download(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def action_restore(self):
        """Pulihkan versi ini sebagai versi aktif baru; riwayat tetap linear."""
        self.ensure_one()
        doc = self.document_id
        doc.with_context(xie_no_notify=True)._xie_add_version(self.attachment_id.datas, self.name)
        doc.message_post(body=_(
            "Versi %(old)s dipulihkan menjadi versi %(new)s.",
            old=self.version_no, new=doc.version_no,
        ))
        xie_notify(self.env, _(
            "Versi %(old)s dari %(doc)s dipulihkan sebagai versi aktif (versi %(new)s).",
            old=self.version_no, doc=xie_label(doc, _("dokumen")), new=doc.version_no,
        ), title=_("Versi dipulihkan"))
        return {"type": "ir.actions.act_window_close"}
