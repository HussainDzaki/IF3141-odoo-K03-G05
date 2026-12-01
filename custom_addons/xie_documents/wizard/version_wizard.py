from odoo import fields, models


class XieDocumentVersionWizard(models.TransientModel):
    _name = "xie.document.version.wizard"
    _description = "Unggah Versi Baru Dokumen"

    document_id = fields.Many2one("xie.document", string="Dokumen", required=True)
    current_version = fields.Integer(related="document_id.version_no", string="Versi Aktif")
    datas = fields.Binary(string="Berkas Versi Baru", required=True)
    filename = fields.Char(string="Nama Berkas")
    note = fields.Char(string="Catatan Perubahan")

    def action_confirm(self):
        self.ensure_one()
        doc = self.document_id
        doc._xie_add_version(self.datas, self.filename or doc.name)
        if self.note:
            doc.message_post(body=self.note)
        return {"type": "ir.actions.act_window_close"}
