import os

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .notify import xie_label, xie_notify

FILE_KINDS = [
    ("image", "Gambar"),
    ("pdf", "PDF"),
    ("cad", "CAD / 3D"),
    ("spreadsheet", "Spreadsheet"),
    ("document", "Dokumen Teks"),
    ("presentation", "Presentasi"),
    ("archive", "Arsip"),
    ("video", "Video"),
    ("other", "Lainnya"),
]

EXTENSION_KINDS = {
    "cad": {".dwg", ".dxf", ".skp", ".3ds", ".max", ".rvt", ".obj", ".fbx", ".ifc"},
    "spreadsheet": {".xls", ".xlsx", ".csv", ".ods"},
    "document": {".doc", ".docx", ".odt", ".txt", ".rtf", ".md"},
    "presentation": {".ppt", ".pptx", ".odp", ".key"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
}


class XieDocument(models.Model):
    _name = "xie.document"
    _description = "Dokumen"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(string="Nama Berkas", required=True, tracking=True)
    folder_id = fields.Many2one(
        "xie.document.folder", string="Folder Workspace", required=True, index=True,
        ondelete="restrict", tracking=True,
    )
    tag_ids = fields.Many2many("xie.document.tag", string="Tag Dokumen")
    owner_id = fields.Many2one(
        "res.users", string="Pemilik", default=lambda self: self.env.user, tracking=True
    )
    description = fields.Text(string="Keterangan")
    active = fields.Boolean(default=True, tracking=True)

    # Berkas fisik disimpan sebagai ir.attachment (filestore). Dokumen hanya merujuknya
    # sehingga lampiran tugas dapat diarsipkan tanpa disimpan dua kali (FR-05).
    attachment_id = fields.Many2one(
        "ir.attachment", string="Berkas", ondelete="cascade", copy=False, index=True
    )
    datas = fields.Binary(
        string="Isi Berkas", compute="_compute_datas", inverse="_inverse_datas", attachment=False
    )
    mimetype = fields.Char(related="attachment_id.mimetype", string="Tipe MIME")
    file_size = fields.Integer(related="attachment_id.file_size", string="Ukuran (byte)")
    checksum = fields.Char(related="attachment_id.checksum", string="Checksum SHA-1")
    file_kind = fields.Selection(
        FILE_KINDS, string="Jenis Berkas", compute="_compute_file_kind", store=True
    )
    version_no = fields.Integer(string="Versi", default=1, readonly=True, copy=False)
    version_ids = fields.One2many("xie.document.version", "document_id", string="Riwayat Versi")
    version_count = fields.Integer(compute="_compute_version_count")

    # Dipakai FR-10: sumber harga dan tanggal pemeriksaan untuk penawaran supplier.
    partner_id = fields.Many2one("res.partner", string="Supplier / Kontak", tracking=True)
    price_check_date = fields.Date(string="Tanggal Pemeriksaan Harga", tracking=True)

    @api.depends("attachment_id")
    def _compute_datas(self):
        for doc in self:
            doc.datas = doc.attachment_id.datas

    def _inverse_datas(self):
        for doc in self.filtered("datas"):
            if doc.attachment_id and doc.datas == doc.attachment_id.datas:
                continue
            if doc.attachment_id:
                doc._xie_add_version(doc.datas, doc.name)
            else:
                target_model, target_id = doc._xie_attachment_res()
                attachment = self.env["ir.attachment"].with_context(xie_skip_sync=True).create({
                    "name": doc.name,
                    "datas": doc.datas,
                    "res_model": target_model,
                    "res_id": target_id,
                })
                doc.attachment_id = attachment

    @api.depends("attachment_id.mimetype", "name")
    def _compute_file_kind(self):
        for doc in self:
            mimetype = doc.attachment_id.mimetype or ""
            ext = os.path.splitext(doc.attachment_id.name or doc.name or "")[1].lower()
            kind = "other"
            # Ekstensi CAD dicek dulu: mis. .dxf terdeteksi sebagai image/vnd.dxf.
            if ext in EXTENSION_KINDS["cad"]:
                kind = "cad"
            elif mimetype.startswith("image/"):
                kind = "image"
            elif mimetype == "application/pdf":
                kind = "pdf"
            elif mimetype.startswith("video/"):
                kind = "video"
            else:
                kind = next((k for k, exts in EXTENSION_KINDS.items() if ext in exts), "other")
            doc.file_kind = kind

    @api.depends("version_ids")
    def _compute_version_count(self):
        for doc in self:
            doc.version_count = len(doc.version_ids)

    @api.constrains("tag_ids", "partner_id", "price_check_date")
    def _check_supplier_quote(self):
        quote_tag = self.env.ref("xie_documents.tag_supplier_quote", raise_if_not_found=False)
        if not quote_tag:
            return
        for doc in self:
            if quote_tag in doc.tag_ids and not (doc.partner_id and doc.price_check_date):
                raise ValidationError(_(
                    "Dokumen bertag '%(tag)s' wajib mencantumkan supplier dan tanggal "
                    "pemeriksaan harga.", tag=quote_tag.name,
                ))

    @api.model_create_multi
    def create(self, vals_list):
        # Penulisan lanjutan saat membuat berkas (inverse datas) tidak perlu notifikasi sendiri.
        docs = super(XieDocument, self.with_context(xie_no_notify=True)).create(vals_list)
        docs = docs.with_env(self.env)
        for doc in docs.filtered("attachment_id"):
            doc._xie_link_attachment(doc.attachment_id)
        folders = docs.mapped("folder_id")
        if not docs:
            return docs
        if len(folders) == 1:
            message = _("%(docs)s diunggah ke folder %(folder)s.",
                        docs=xie_label(docs, _("dokumen")), folder=folders.display_name)
        else:
            message = _("%s diunggah.", xie_label(docs, _("dokumen")))
        xie_notify(self.env, message, title=_("Unggahan tersimpan"))
        return docs

    def _xie_archived_writable_fields(self):
        """Field yang boleh berubah pada dokumen terarsip (memulihkan, pencatatan sistem)."""
        return {"active", "message_main_attachment_id"}

    def _xie_silent_fields(self):
        """Field yang diubah sistem sendiri, tanpa notifikasi 'perubahan disimpan'."""
        return {"attachment_id", "version_no", "message_main_attachment_id"}

    def _xie_check_archived_readonly(self, vals):
        if self.env.su or vals.get("active") or not set(vals) - self._xie_archived_writable_fields():
            return
        archived = self.filtered(lambda d: not d.active)
        if archived:
            raise UserError(_(
                "Dokumen '%s' sedang diarsipkan sehingga hanya dapat dibaca. "
                "Pulihkan dokumen terlebih dulu untuk mengubahnya.", archived[0].name,
            ))

    def _xie_write_notice(self, vals):
        """(judul, pesan) toast untuk sebuah penulisan, atau None."""
        docs = xie_label(self, _("dokumen"))
        if "active" in vals:
            if vals["active"]:
                return _("Dokumen dipulihkan"), _("%s dipulihkan dari arsip.", docs)
            return _("Dokumen diarsipkan"), _(
                "%s diarsipkan. Pulihkan kapan saja melalui filter Diarsipkan.", docs)
        if vals.get("folder_id"):
            folder = self.env["xie.document.folder"].browse(vals["folder_id"])
            return _("Dokumen dipindahkan"), _(
                "%(docs)s dipindahkan ke folder %(folder)s.", docs=docs, folder=folder.display_name)
        if set(vals) - self._xie_silent_fields():
            return _("Perubahan disimpan"), _("Perubahan pada %s disimpan.", docs)
        return None

    def write(self, vals):
        self._xie_check_archived_readonly(vals)
        notice = self._xie_write_notice(vals)
        res = super(XieDocument, self.with_context(xie_no_notify=True)).write(vals)
        if "attachment_id" in vals and vals["attachment_id"]:
            for doc in self:
                doc._xie_link_attachment(doc.attachment_id)
        if notice:
            xie_notify(self.env, notice[1], title=notice[0])
        return res

    def unlink(self):
        docs = xie_label(self, _("dokumen"))
        own = self.mapped("attachment_id").filtered(lambda a: a.res_model == self._name)
        versions = self.mapped("version_ids.attachment_id")
        res = super().unlink()
        # sudo: berkas milik dokumen ikut dihapus; hak hapus sudah dicek pada dokumen.
        # exists(): lampiran yang res_model-nya dokumen sudah dihapus oleh super().unlink().
        (own | versions).sudo().exists().unlink()
        xie_notify(self.env, _("%s dihapus permanen beserta riwayat versinya.", docs),
                   title=_("Dokumen dihapus"), kind="warning")
        return res

    # ------------------------------------------------------------------
    # Lampiran dan versi
    # ------------------------------------------------------------------
    def _xie_attachment_res(self):
        """Rekaman pemilik ir.attachment. Di-override xie_project untuk tugas."""
        self.ensure_one()
        return self._name, self.id

    def _xie_link_attachment(self, attachment):
        self.ensure_one()
        target_model, target_id = self._xie_attachment_res()
        if (attachment.res_model, attachment.res_id) != (target_model, target_id):
            # sudo: memindahkan pemilik lampiran memerlukan hak tulis pada kedua rekaman;
            # hak tulis pada dokumen sudah dicek oleh ORM sebelum metode ini dipanggil.
            attachment.sudo().with_context(xie_skip_sync=True).write({
                "res_model": target_model,
                "res_id": target_id,
            })

    def _xie_store_current_version(self):
        """Pindahkan berkas aktif ke riwayat versi."""
        self.ensure_one()
        old = self.attachment_id
        if not old:
            return
        version = self.env["xie.document.version"].create({
            "document_id": self.id,
            "version_no": self.version_no,
            "attachment_id": old.id,
            "uploaded_by": old.create_uid.id,
            "uploaded_on": old.create_date,
        })
        # sudo: lihat _xie_link_attachment.
        old.sudo().with_context(xie_skip_sync=True).write({
            "res_model": "xie.document.version",
            "res_id": version.id,
        })

    def _xie_replace_attachment(self, attachment):
        """Jadikan attachment yang sudah ada sebagai versi aktif yang baru."""
        self.ensure_one()
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._xie_store_current_version()
        self.write({"attachment_id": attachment.id, "version_no": self.version_no + 1})
        self.message_post(body=_(
            "Versi %(no)s diunggah: %(name)s", no=self.version_no, name=attachment.name
        ))
        xie_notify(self.env, _(
            "%(doc)s kini versi %(no)s. Versi sebelumnya tersimpan di Riwayat Versi.",
            doc=xie_label(self, _("dokumen")), no=self.version_no,
        ), title=_("Versi baru tersimpan"))

    def _xie_add_version(self, datas, filename):
        self.ensure_one()
        target_model, target_id = self._xie_attachment_res()
        attachment = self.env["ir.attachment"].with_context(xie_skip_sync=True).create({
            "name": filename or self.name,
            "datas": datas,
            "res_model": target_model,
            "res_id": target_id,
        })
        self._xie_replace_attachment(attachment)
        return attachment

    # ------------------------------------------------------------------
    # Aksi tombol
    # ------------------------------------------------------------------
    def _xie_require_file(self):
        self.ensure_one()
        if not self.attachment_id:
            raise UserError(_("Dokumen '%s' belum memiliki berkas.", self.name))

    def action_download(self):
        self._xie_require_file()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def action_preview(self):
        self._xie_require_file()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}",
            "target": "new",
        }

    def action_xie_delete(self):
        self.unlink()
        return self.env["ir.actions.act_window"]._for_xml_id("xie_documents.xie_document_action")

    def action_upload_version(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Unggah Versi Baru"),
            "res_model": "xie.document.version.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_document_id": self.id},
        }

    def action_share(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Bagikan Dokumen"),
            "res_model": "xie.document.share",
            "view_mode": "form",
            "views": [(self.env.ref("xie_documents.xie_document_share_view_form_dialog").id, "form")],
            "target": "new",
            "context": {
                "default_share_type": "documents",
                "default_document_ids": [(6, 0, self.ids)],
            },
        }

    def action_open_versions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Riwayat Versi"),
            "res_model": "xie.document.version",
            "view_mode": "tree,form",
            "domain": [("document_id", "=", self.id)],
        }
