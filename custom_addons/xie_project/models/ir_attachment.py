from odoo import api, models


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        attachments._xie_sync_task_documents()
        return attachments

    def write(self, vals):
        res = super().write(vals)
        if "res_model" in vals or "res_id" in vals:
            self._xie_sync_task_documents()
        return res

    def _xie_sync_task_documents(self):
        """FR-05: lampiran pada tugas otomatis terarsip di folder proyek modul Documents.

        Dokumen merujuk ir.attachment yang sama sehingga berkas tidak disimpan dua kali.
        Lampiran dengan nama yang sama pada tugas yang sama dianggap versi baru (FR-12).
        """
        if self.env.context.get("xie_skip_sync"):
            return
        candidates = self.filtered(
            lambda a: a.res_model == "project.task" and a.res_id and not a.res_field
            and a.type == "binary"
        )
        if not candidates:
            return
        # sudo: sinkronisasi adalah pencatatan sistem; pengunggah sudah berhak atas tugasnya,
        # dan tidak semua pengguna Project memiliki hak membuat dokumen secara langsung.
        Document = self.env["xie.document"].sudo().with_context(active_test=False)
        tag = self.env.ref("xie_documents.tag_task_attachment", raise_if_not_found=False)
        for attachment in candidates:
            if Document.search_count([("attachment_id", "=", attachment.id)]):
                continue
            task = self.env["project.task"].sudo().browse(attachment.res_id).exists()
            if not task or not task.project_id:
                continue
            existing = Document.search([
                ("task_id", "=", task.id), ("name", "=", attachment.name), ("active", "=", True),
            ], limit=1)
            if existing:
                existing._xie_replace_attachment(attachment)
                continue
            Document.create({
                "name": attachment.name,
                "folder_id": task.project_id._xie_ensure_folder().id,
                "task_id": task.id,
                "attachment_id": attachment.id,
                "owner_id": attachment.create_uid.id or self.env.uid,
                "tag_ids": [(4, tag.id)] if tag else [],
            })
