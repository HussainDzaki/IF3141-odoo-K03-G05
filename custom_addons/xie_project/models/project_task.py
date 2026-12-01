from datetime import datetime, time, timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

CLOSED_STATES = ("1_done", "1_canceled")
DEADLINE_SOON_DAYS = 2


class ProjectTask(models.Model):
    _inherit = "project.task"

    xie_date_start = fields.Date(string="Rencana Mulai", tracking=True)
    # Rentang tanggal untuk kalender dan linimasa (FR-14). Bila salah satu kosong,
    # rentang diisi satu hari agar tugas tetap tampil.
    xie_plan_start = fields.Date(
        string="Mulai (Jadwal)", compute="_compute_xie_plan", inverse="_inverse_xie_plan", store=True
    )
    xie_plan_end = fields.Date(
        string="Selesai (Jadwal)", compute="_compute_xie_plan", inverse="_inverse_xie_plan", store=True
    )
    xie_days_left = fields.Integer(string="Sisa Hari", compute="_compute_xie_deadline")
    xie_deadline_state = fields.Selection(
        [("none", "Tanpa Tenggat"), ("ok", "Aman"), ("soon", "Mendekati Tenggat"),
         ("late", "Terlambat"), ("closed", "Selesai")],
        string="Indikator Tenggat", compute="_compute_xie_deadline",
    )
    xie_feedback_ids = fields.One2many("xie.task.feedback", "task_id", string="Feedback Klien")
    xie_major_revision_count = fields.Integer(
        string="Revisi Mayor", compute="_compute_xie_feedback_summary", store=True
    )
    xie_revision_pending = fields.Boolean(
        string="Revisi Menunggu Tanggapan", compute="_compute_xie_feedback_summary", store=True
    )
    xie_approval_state = fields.Selection(
        [("none", "Belum Ditinjau"), ("revision", "Perlu Revisi"), ("approved", "Disetujui")],
        string="Status Persetujuan Klien", compute="_compute_xie_feedback_summary",
        store=True, tracking=True,
    )
    xie_approval_date = fields.Date(
        string="Tanggal Persetujuan", compute="_compute_xie_feedback_summary", store=True
    )
    xie_document_ids = fields.One2many("xie.document", "task_id", string="Dokumen")
    xie_document_count = fields.Integer(compute="_compute_xie_document_count")
    xie_is_material_task = fields.Boolean(string="Tugas Validasi Material", copy=False)
    xie_project_archived = fields.Boolean(compute="_compute_xie_project_archived")
    xie_due_reminder_sent = fields.Boolean(copy=False)
    xie_late_reminder_sent = fields.Boolean(copy=False)

    @api.depends("xie_date_start", "date_deadline")
    def _compute_xie_plan(self):
        for task in self:
            end = fields.Date.context_today(task, task.date_deadline) if task.date_deadline else False
            task.xie_plan_start = task.xie_date_start or end
            task.xie_plan_end = end or task.xie_date_start

    def _inverse_xie_plan(self):
        for task in self:
            task.xie_date_start = task.xie_plan_start
            if task.xie_plan_end:
                # Tenggat dipasang pukul 17.00 waktu pengguna agar sesuai jam kerja.
                local_deadline = datetime.combine(task.xie_plan_end, time(17, 0))
                tz_now = fields.Datetime.context_timestamp(task, fields.Datetime.now())
                task.date_deadline = local_deadline - tz_now.utcoffset()

    @api.depends("date_deadline", "state")
    def _compute_xie_deadline(self):
        today = fields.Date.context_today(self)
        for task in self:
            if task.state in CLOSED_STATES:
                task.xie_deadline_state, task.xie_days_left = "closed", 0
            elif not task.date_deadline:
                task.xie_deadline_state, task.xie_days_left = "none", 0
            else:
                days = (fields.Date.context_today(self, task.date_deadline) - today).days
                task.xie_days_left = days
                task.xie_deadline_state = (
                    "late" if days < 0 else "soon" if days <= DEADLINE_SOON_DAYS else "ok"
                )

    @api.depends("xie_feedback_ids.decision", "xie_feedback_ids.revision_type",
                 "xie_feedback_ids.decision_date", "xie_feedback_ids.team_response")
    def _compute_xie_feedback_summary(self):
        for task in self:
            all_feedback = task.xie_feedback_ids.sorted(lambda f: (f.decision_date, f.id))
            # Revisi yang ditolak tim tidak dihitung sebagai putaran.
            task.xie_major_revision_count = len(all_feedback.filtered(
                lambda f: f.decision == "revision" and f.revision_type == "major"
                and f.team_response != "rejected"
            ))
            task.xie_revision_pending = any(f.team_response == "pending" for f in all_feedback)
            # Status persetujuan hanya mengikuti keputusan yang berlaku (bukan yang menunggu/ditolak).
            feedback = all_feedback.filtered(lambda f: f.team_response not in ("pending", "rejected"))
            last = feedback[-1:] if feedback else feedback
            task.xie_approval_state = last.decision or "none"
            approved = feedback.filtered(lambda f: f.decision == "approved")[-1:]
            task.xie_approval_date = approved.decision_date

    @api.depends("project_id.active")
    def _compute_xie_project_archived(self):
        for task in self:
            task.xie_project_archived = bool(task.project_id) and not task.project_id.active

    def _compute_xie_document_count(self):
        # Dokumen yang diarsipkan bersama proyek tetap terhitung pada tugas proyek terarsip.
        data = self.env["xie.document"].with_context(active_test=False)._read_group(
            [("task_id", "in", self.ids),
             "|", ("active", "=", True), ("xie_archived_with_project", "=", True)],
            ["task_id"], ["__count"],
        )
        counts = {task.id: count for task, count in data}
        for task in self:
            task.xie_document_count = counts.get(task.id, 0)

    @api.constrains("xie_date_start", "date_deadline")
    def _check_xie_dates(self):
        for task in self:
            if task.xie_date_start and task.date_deadline and task.xie_date_start > task.date_deadline.date():
                raise ValidationError(_("Rencana mulai tidak boleh setelah tenggat waktu."))

    def write(self, vals):
        if not self.env.su and set(vals) - {"active", "message_main_attachment_id"}:
            archived = self.filtered("xie_project_archived")
            if archived:
                raise UserError(_(
                    "Tugas '%(task)s' berada di proyek terarsip '%(project)s' sehingga hanya dapat "
                    "dibaca. Pulihkan proyek terlebih dulu untuk mengubahnya.",
                    task=archived[0].name, project=archived[0].project_id.name,
                ))
        if "date_deadline" in vals:
            # Tenggat berubah: pengingat boleh dikirim lagi untuk tenggat baru.
            vals = dict(vals, xie_due_reminder_sent=False, xie_late_reminder_sent=False)
        return super().write(vals)

    def _xie_move_to_stage_role(self, role):
        for task in self:
            stage = task.project_id.type_ids.filtered(lambda s: s.xie_stage_role == role)[:1]
            if stage and task.stage_id != stage:
                task.stage_id = stage

    def action_xie_open_documents(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("xie_documents.xie_document_action")
        if self.xie_project_archived:
            action["domain"] = [("task_id", "=", self.id), ("xie_archived_with_project", "=", True)]
            action["context"] = {"active_test": False, "create": False}
            return action
        action["domain"] = [("task_id", "=", self.id)]
        action["context"] = {
            "default_task_id": self.id,
            "default_folder_id": self.project_id._xie_ensure_folder().id if self.project_id else False,
        }
        return action

    def action_xie_add_feedback(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Catat Feedback Klien"),
            "res_model": "xie.task.feedback",
            "view_mode": "form",
            "target": "new",
            "context": {"default_task_id": self.id},
        }

    def action_xie_request_approval(self):
        """FR-15: buat tautan peninjauan berisi berkas tugas untuk dikirim ke klien."""
        self.ensure_one()
        docs = self.env["xie.document"].search([("task_id", "=", self.id)])
        if not docs:
            raise UserError(_(
                "Belum ada berkas pada tugas ini. Lampirkan mood board atau desain terlebih dulu."
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("Minta Persetujuan Klien"),
            "res_model": "xie.document.share",
            "view_mode": "form",
            "views": [(self.env.ref("xie_documents.xie_document_share_view_form_dialog").id, "form")],
            "target": "new",
            "context": {
                "default_share_type": "documents",
                "default_document_ids": [(6, 0, docs.ids)],
                "default_task_id": self.id,
                "default_allow_approval": True,
                "default_access_mode": "download",
                "default_approval_subject": "moodboard" if self.stage_id.xie_stage_role == "moodboard" else "design",
                "default_recipient": self.project_id.partner_id.name or self.partner_id.name or "",
            },
        }

    # ------------------------------------------------------------------
    # FR-07: pengingat tenggat terjadwal
    # ------------------------------------------------------------------
    def _xie_reminder_partners(self):
        self.ensure_one()
        partners = self.user_ids.partner_id | self.project_id.user_id.partner_id
        return partners.filtered(lambda p: p.active)

    def _xie_send_reminder(self, kind):
        for task in self:
            deadline = fields.Datetime.context_timestamp(task, task.date_deadline).strftime("%d/%m/%Y %H:%M")
            values = {"task": task.name, "deadline": deadline}
            if kind == "due":
                body = Markup(_("⏰ Pengingat: tugas <b>%(task)s</b> jatuh tempo besok (%(deadline)s).")) % values
            else:
                body = Markup(_(
                    "⚠️ Tugas <b>%(task)s</b> telah melewati tenggat (%(deadline)s). "
                    "Mohon perbarui status atau tenggat waktunya."
                )) % values
            task.message_post(
                body=body,
                partner_ids=task._xie_reminder_partners().ids,
                subtype_xmlid="mail.mt_comment",
                message_type="notification",
            )

    @api.model
    def _cron_xie_deadline_reminders(self):
        now = fields.Datetime.now()
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        tomorrow_start = datetime.combine(tomorrow, time.min)
        tomorrow_end = tomorrow_start + timedelta(days=1)
        open_domain = [("state", "not in", CLOSED_STATES), ("date_deadline", "!=", False),
                       ("project_id", "!=", False)]
        due = self.search(open_domain + [
            ("xie_due_reminder_sent", "=", False),
            ("date_deadline", ">=", tomorrow_start), ("date_deadline", "<", tomorrow_end),
        ])
        due._xie_send_reminder("due")
        due.write({"xie_due_reminder_sent": True})
        late = self.search(open_domain + [
            ("xie_late_reminder_sent", "=", False), ("date_deadline", "<", now),
        ])
        late._xie_send_reminder("late")
        late.write({"xie_late_reminder_sent": True})
        return len(due), len(late)
