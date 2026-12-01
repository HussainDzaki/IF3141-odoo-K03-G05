from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class XieDocumentFolder(models.Model):
    _inherit = "xie.document.folder"

    project_id = fields.Many2one("project.project", string="Proyek", index=True, ondelete="set null")


class XieDocument(models.Model):
    _inherit = "xie.document"

    project_id = fields.Many2one(
        "project.project", string="Proyek", compute="_compute_project_id", store=True,
        readonly=False, index=True,
    )
    task_id = fields.Many2one(
        "project.task", string="Tugas", index=True, ondelete="set null", tracking=True,
        domain="[('project_id', '=', project_id)]",
    )
    # FR-16: hanya dokumen yang diarsipkan bersama proyek yang dipulihkan bersamanya.
    xie_archived_with_project = fields.Boolean(copy=False, readonly=True)

    @api.depends("folder_id", "folder_id.project_id", "folder_id.parent_id", "task_id")
    def _compute_project_id(self):
        for doc in self:
            if doc.task_id.project_id:
                doc.project_id = doc.task_id.project_id
                continue
            folder = doc.folder_id
            # Folder bersarang mewarisi proyek dari folder induk terdekat.
            while folder and not folder.project_id:
                folder = folder.parent_id
            doc.project_id = folder.project_id

    def _xie_attachment_res(self):
        self.ensure_one()
        if self.task_id:
            return "project.task", self.task_id.id
        return super()._xie_attachment_res()

    def _xie_archived_writable_fields(self):
        return super()._xie_archived_writable_fields() | {"xie_archived_with_project"}

    def _xie_silent_fields(self):
        return super()._xie_silent_fields() | {"xie_archived_with_project"}

    def write(self, vals):
        if vals.get("active") and not self.env.su and not self.env.context.get("xie_project_restore"):
            with_project = self.filtered("xie_archived_with_project")
            if with_project:
                raise UserError(_(
                    "Dokumen '%(doc)s' diarsipkan bersama proyek '%(project)s'. Pulihkan proyeknya "
                    "melalui Project → Arsip Proyek agar dokumen ikut dipulihkan.",
                    doc=with_project[0].name, project=with_project[0].project_id.name,
                ))
        res = super().write(vals)
        if "task_id" in vals:
            for doc in self.filtered("attachment_id"):
                doc._xie_link_attachment(doc.attachment_id)
        return res

    def action_xie_open_task(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "project.task",
            "res_id": self.task_id.id,
            "view_mode": "form",
        }


class XieDocumentShare(models.Model):
    """FR-15: tautan berbagi yang juga meminta keputusan klien atas sebuah tugas."""

    _inherit = "xie.document.share"

    task_id = fields.Many2one("project.task", string="Tugas Ditinjau", ondelete="cascade", index=True)
    allow_approval = fields.Boolean(string="Minta Persetujuan Klien")
    approval_subject = fields.Selection(
        [("moodboard", "Mood Board"), ("design", "Desain")], string="Objek Ditinjau", default="design",
    )
    feedback_id = fields.Many2one("xie.task.feedback", string="Keputusan Klien", readonly=True, copy=False)
    approval_state = fields.Selection(
        [("none", "-"), ("waiting", "Menunggu Keputusan"), ("decided", "Sudah Diputuskan")],
        string="Status Peninjauan", compute="_compute_approval_state", store=True,
    )

    @api.depends("allow_approval", "feedback_id")
    def _compute_approval_state(self):
        for share in self:
            if not share.allow_approval:
                share.approval_state = "none"
            else:
                share.approval_state = "decided" if share.feedback_id else "waiting"

    @api.constrains("allow_approval", "task_id", "share_type")
    def _check_approval_target(self):
        for share in self:
            if share.allow_approval and (not share.task_id or share.share_type != "documents"):
                raise ValidationError(_("Tautan peninjauan harus terhubung ke satu tugas dan berisi dokumen terpilih."))

    def _xie_can_decide(self):
        self.ensure_one()
        return self._xie_is_valid() and self.allow_approval and self.task_id.active and not self.feedback_id

    def _xie_submit_client_decision(self, client_name, decision, feedback):
        """Catat keputusan klien dari halaman publik. Mengembalikan pesan error atau False."""
        self.ensure_one()
        client_name = (client_name or "").strip()[:128]
        feedback = (feedback or "").strip()[:5000]
        if decision not in ("approved", "revision"):
            return _("Pilih keputusan Anda: setujui atau minta revisi.")
        if not client_name:
            return _("Mohon isi nama Anda.")
        if decision == "revision" and not feedback:
            return _("Mohon tuliskan poin revisi yang Anda minta.")
        # Pengunjung publik tidak punya akun; keputusan dicatat oleh sistem (OdooBot)
        # setelah token, masa berlaku, dan status tautan divalidasi.
        record = self.env["xie.task.feedback"].with_user(SUPERUSER_ID).create({
            "task_id": self.task_id.id,
            "subject": self.approval_subject or "design",
            "decision": decision,
            "revision_type": "major" if decision == "revision" else False,
            "client_contact": client_name,
            "feedback": feedback or False,
            "source": "client_link",
            "share_id": self.id,
        })
        self.sudo().feedback_id = record
        return False
