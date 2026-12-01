from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MAX_MAJOR_REVISIONS = 3


class XieTaskFeedback(models.Model):
    """Feedback, revisi, dan keputusan persetujuan klien pada tugas desain (FR-03, FR-13).

    Satu rekaman = satu keputusan klien. Rekaman tidak dapat diubah oleh Design Team setelah
    dicatat agar menjadi acuan resmi (OW-11, CR-01).
    """

    _name = "xie.task.feedback"
    _description = "Feedback dan Persetujuan Klien"
    _order = "decision_date desc, id desc"
    _rec_name = "display_label"

    task_id = fields.Many2one(
        "project.task", string="Tugas", required=True, ondelete="cascade", index=True
    )
    project_id = fields.Many2one(related="task_id.project_id", store=True, string="Proyek")
    subject = fields.Selection(
        [("moodboard", "Mood Board"), ("design", "Desain")],
        string="Objek Ditinjau", required=True, default="design",
    )
    decision = fields.Selection(
        [("revision", "Perlu Revisi"), ("approved", "Disetujui")],
        string="Keputusan Klien", required=True, default="revision",
    )
    revision_type = fields.Selection(
        [("major", "Mayor"), ("minor", "Minor")], string="Jenis Revisi", default="major"
    )
    round_no = fields.Integer(string="Putaran Revisi Mayor", readonly=True)
    client_contact = fields.Char(string="Pihak Klien", required=True)
    decision_date = fields.Date(
        string="Tanggal Keputusan", required=True, default=fields.Date.context_today
    )
    feedback = fields.Text(string="Poin Feedback")
    attachment_ids = fields.Many2many(
        "ir.attachment", "xie_task_feedback_attachment_rel", "feedback_id", "attachment_id",
        string="Lampiran / Bukti",
    )
    source = fields.Selection(
        [("staff", "Dicatat Staf"), ("client_link", "Klien melalui Tautan")],
        string="Sumber", default="staff", required=True, readonly=True,
    )
    share_id = fields.Many2one("xie.document.share", string="Tautan Peninjauan", readonly=True, ondelete="set null")
    # Revisi mayor di atas batas tidak langsung dikerjakan: Design Team menerima atau menolaknya.
    team_response = fields.Selection(
        [("pending", "Menunggu Tanggapan Tim"), ("accepted", "Diterima Tim"), ("rejected", "Ditolak Tim")],
        string="Tanggapan Tim", readonly=True, copy=False,
    )
    response_note = fields.Text(string="Catatan Tanggapan", readonly=True, copy=False)
    response_uid = fields.Many2one("res.users", string="Ditanggapi oleh", readonly=True, copy=False)
    response_date = fields.Datetime(string="Waktu Tanggapan", readonly=True, copy=False)
    display_label = fields.Char(compute="_compute_display_label")

    @api.depends("decision", "subject", "round_no", "task_id", "team_response")
    def _compute_display_label(self):
        subjects = dict(self._fields["subject"].selection)
        for fb in self:
            if fb.decision == "approved":
                label = _("Persetujuan %s", subjects.get(fb.subject, ""))
            elif fb.round_no:
                label = _("Revisi mayor #%s", fb.round_no)
                if fb.team_response == "rejected":
                    label = _("%s (ditolak tim)", label)
            else:
                label = _("Revisi minor")
            fb.display_label = f"{fb.task_id.name or ''} – {label}"

    @api.constrains("decision", "revision_type", "feedback")
    def _check_revision_fields(self):
        for fb in self:
            if fb.decision == "revision" and not fb.revision_type:
                raise ValidationError(_("Jenis revisi (mayor/minor) wajib diisi."))
            if fb.decision == "revision" and not (fb.feedback or "").strip():
                raise ValidationError(_("Poin feedback wajib diisi untuk permintaan revisi."))

    @api.model_create_multi
    def create(self, vals_list):
        records = self.browse()
        # Dibuat satu per satu agar nomor putaran revisi dalam satu batch tetap berurutan.
        for vals in vals_list:
            vals = dict(vals)
            # Field Tugas readonly di dialog dari kartu tugas sehingga tidak ikut terkirim;
            # ambil dari default konteks sebelum nomor putaran dihitung.
            if not vals.get("task_id") and self.env.context.get("default_task_id"):
                vals["task_id"] = self.env.context["default_task_id"]
            if vals.get("decision", "revision") == "revision" and vals.get("revision_type", "major") == "major":
                task = self.env["project.task"].browse(vals["task_id"])
                round_no = task.xie_major_revision_count + 1
                vals["round_no"] = round_no
                if round_no > MAX_MAJOR_REVISIONS:
                    vals["team_response"] = "pending"
            record = super().create([vals])
            record._xie_after_record()
            records |= record
        return records

    def _xie_after_record(self):
        self.ensure_one()
        task = self.task_id
        if self.attachment_ids:
            # sudo: lampiran diunggah lewat formulir feedback lalu dipindah ke tugas agar ikut
            # tersinkron ke Documents (FR-05). Hak tulis pada tugas sudah dicek di bawah.
            task.check_access_rights("write")
            task.check_access_rule("write")
            self.attachment_ids.sudo().write({"res_model": "project.task", "res_id": task.id})
            if self.decision == "approved":
                tag = self.env.ref("xie_documents.tag_approval_evidence")
                docs = self.env["xie.document"].sudo().search(
                    [("attachment_id", "in", self.attachment_ids.ids)]
                )
                docs.write({"tag_ids": [(4, tag.id)]})
        task.message_post(
            body=self._xie_chatter_body(),
            attachment_ids=self.attachment_ids.ids,
            subtype_xmlid="mail.mt_comment",
        )
        if self.team_response == "pending":
            # Tahap dan status tugas baru berubah setelah tim menerima revisi.
            return
        if self.decision == "approved":
            task._xie_move_to_stage_role("approval")
            task.state = "03_approved"
        else:
            task._xie_move_to_stage_role("revision")
            task.state = "02_changes_requested"

    def action_xie_open_response(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Tanggapi Revisi di Atas Batas"),
            "res_model": "xie.feedback.response.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_feedback_id": self.id},
        }

    def _xie_respond(self, accept, note=False):
        """Design Team menerima atau menolak revisi mayor di atas batas."""
        self.ensure_one()
        if self.team_response != "pending":
            raise UserError(_("Revisi ini sudah ditanggapi."))
        if not self.env.user.has_group("xie_project.group_design_team"):
            raise AccessError(_("Hanya tim desain yang dapat menanggapi revisi."))
        note = (note or "").strip()
        if not accept and not note:
            raise UserError(_("Tuliskan alasan penolakan agar dapat disampaikan ke klien."))
        task = self.task_id
        task.check_access_rights("write")
        task.check_access_rule("write")
        # sudo: Design Team tidak punya hak ubah feedback (CR-01); yang ditulis hanya kolom
        # tanggapan, setelah hak tulis pada tugas dicek di atas.
        self.sudo().write({
            "team_response": "accepted" if accept else "rejected",
            "response_note": note or False,
            "response_uid": self.env.uid,
            "response_date": fields.Datetime.now(),
        })
        values = {"round": self.round_no, "max": MAX_MAJOR_REVISIONS}
        if accept:
            body = Markup(_(
                "✔️ <b>Tim desain menerima revisi mayor ke-%(round)s</b> (melebihi batas %(max)s kali)"
            )) % values
        else:
            body = Markup(_(
                "⛔ <b>Tim desain menolak revisi mayor ke-%(round)s</b> (melebihi batas %(max)s kali)"
            )) % values
        if note:
            body += Markup("<br/>%s") % note
        task.message_post(body=body, subtype_xmlid="mail.mt_comment")
        if accept:
            task._xie_move_to_stage_role("revision")
            task.state = "02_changes_requested"
        return True

    def _xie_chatter_body(self):
        self.ensure_one()
        subjects = dict(self._fields["subject"].selection)
        values = {
            "subject": subjects[self.subject],
            "client": self.client_contact,
            "date": self.decision_date.strftime("%d/%m/%Y"),
        }
        if self.decision == "approved":
            head = Markup(_("✅ <b>Klien menyetujui %(subject)s</b> (oleh %(client)s, %(date)s)")) % values
        else:
            values["kind"] = (_("revisi mayor ke-%s", self.round_no) if self.revision_type == "major"
                              else _("revisi minor"))
            head = Markup(_(
                "✏️ <b>Klien meminta %(kind)s atas %(subject)s</b> (oleh %(client)s, %(date)s)"
            )) % values
            if self.team_response == "pending":
                head += Markup("<br/>⚠️ %s") % _(
                    "Melebihi batas %s kali revisi mayor. Tim desain perlu menerima atau menolak "
                    "revisi ini dari tab Feedback Klien.", MAX_MAJOR_REVISIONS,
                )
        if self.source == "client_link":
            head += Markup(" · <i>%s</i>") % _("dikirim klien melalui tautan peninjauan")
        lines = [line.strip() for line in (self.feedback or "").splitlines() if line.strip()]
        if not lines:
            return head
        items = Markup("").join(Markup("<li>%s</li>") % line for line in lines)
        return head + Markup("<ul>%s</ul>") % items
