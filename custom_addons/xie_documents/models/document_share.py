import secrets
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _new_token(_records):
    return secrets.token_urlsafe(24)


class XieDocumentShare(models.Model):
    _name = "xie.document.share"
    _description = "Tautan Berbagi Dokumen"
    _order = "create_date desc"

    name = fields.Char(compute="_compute_name", store=True)
    token = fields.Char(default=_new_token, required=True, readonly=True, copy=False, index=True)
    share_type = fields.Selection(
        [("documents", "Dokumen terpilih"), ("folder", "Satu folder")],
        string="Yang Dibagikan", default="documents", required=True,
    )
    document_ids = fields.Many2many("xie.document", string="Dokumen")
    folder_id = fields.Many2one("xie.document.folder", string="Folder Dibagikan", ondelete="cascade")
    recipient = fields.Char(string="Penerima", required=True)
    note = fields.Text(string="Catatan")
    access_mode = fields.Selection(
        [("view", "Hanya lihat"), ("download", "Lihat dan unduh")],
        string="Hak Akses", default="download", required=True,
    )
    date_expire = fields.Date(
        string="Berlaku Sampai", required=True,
        default=lambda self: fields.Date.context_today(self) + timedelta(days=7),
    )
    revoked = fields.Boolean(string="Dicabut", readonly=True, copy=False)
    revoked_by = fields.Many2one("res.users", string="Dicabut oleh", readonly=True, copy=False)
    revoked_on = fields.Datetime(string="Waktu Pencabutan", readonly=True, copy=False)
    access_count = fields.Integer(string="Jumlah Akses", readonly=True, copy=False)
    last_access_on = fields.Datetime(string="Akses Terakhir", readonly=True, copy=False)
    state = fields.Selection(
        [("active", "Aktif"), ("expired", "Kedaluwarsa"), ("revoked", "Dicabut")],
        compute="_compute_state", search="_search_state", string="Status",
    )
    url = fields.Char(string="Tautan", compute="_compute_url")

    _sql_constraints = [("token_uniq", "unique(token)", "Token tautan harus unik.")]

    @api.depends("recipient", "share_type", "folder_id", "document_ids")
    def _compute_name(self):
        for share in self:
            what = share.folder_id.name if share.share_type == "folder" else _(
                "%s dokumen", len(share.document_ids)
            )
            share.name = f"{what} → {share.recipient or '?'}"

    @api.depends("revoked", "date_expire")
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for share in self:
            if share.revoked:
                share.state = "revoked"
            elif share.date_expire and share.date_expire < today:
                share.state = "expired"
            else:
                share.state = "active"

    def _search_state(self, operator, value):
        if operator not in ("=", "!=") or value not in ("active", "expired", "revoked"):
            raise ValidationError(_("Pencarian status tautan tidak didukung."))
        today = fields.Date.context_today(self)
        domains = {
            "revoked": [("revoked", "=", True)],
            "expired": [("revoked", "=", False), ("date_expire", "<", today)],
            "active": [("revoked", "=", False), ("date_expire", ">=", today)],
        }
        ids = self._search(domains[value])
        return [("id", "in" if operator == "=" else "not in", ids)]

    def _compute_url(self):
        for share in self:
            share.url = f"{share.get_base_url()}/xie/share/{share.token}"

    @api.constrains("share_type", "document_ids", "folder_id")
    def _check_target(self):
        for share in self:
            if share.share_type == "folder" and not share.folder_id:
                raise ValidationError(_("Pilih folder yang akan dibagikan."))
            if share.share_type == "documents" and not share.document_ids:
                raise ValidationError(_("Pilih minimal satu dokumen yang akan dibagikan."))

    def _xie_is_valid(self):
        self.ensure_one()
        return self.state == "active"

    def _xie_get_documents(self):
        self.ensure_one()
        if self.share_type == "folder":
            return self.env["xie.document"].search([("folder_id", "child_of", self.folder_id.id)])
        return self.document_ids.filtered("active")

    def action_revoke(self):
        self.write({
            "revoked": True,
            "revoked_by": self.env.uid,
            "revoked_on": fields.Datetime.now(),
        })

    def action_create_link(self):
        """Dipanggil dari dialog; record sudah tersimpan saat tombol ditekan."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Tautan Berbagi"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("xie_documents.xie_document_share_view_form_dialog").id, "form")],
            "target": "new",
        }

    def action_open_link(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": self.url, "target": "new"}
