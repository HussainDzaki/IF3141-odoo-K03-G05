from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.xie_documents.models.notify import xie_label, xie_notify

SERVICE_TYPES = [
    ("design", "Desain Interior"),
    ("design_build", "Desain & Build"),
    ("renovation", "Renovasi"),
    ("furniture", "Furniture Custom"),
]


CLOSED_PROJECT_STATES = ("done", "cancelled")
CLOSED_TASK_STATES = ("1_done", "1_canceled")
# Perubahan yang tetap diizinkan pada proyek terarsip (memulihkan, favorit, pencatatan sistem).
ARCHIVED_PROJECT_WRITABLE = {"active", "is_favorite", "favorite_user_ids", "message_main_attachment_id"}


class ProjectProject(models.Model):
    _inherit = "project.project"

    xie_service_type = fields.Selection(SERVICE_TYPES, string="Jenis Layanan", tracking=True)
    xie_folder_id = fields.Many2one(
        "xie.document.folder", string="Folder Dokumen", copy=False, readonly=True
    )
    xie_document_count = fields.Integer(string="Dokumen", compute="_compute_xie_document_count")
    xie_progress = fields.Float(string="Penyelesaian (%)", compute="_compute_xie_progress")
    xie_material_task_id = fields.Many2one(
        "project.task", string="Tugas Validasi Material", copy=False, readonly=True
    )
    xie_material_status = fields.Char(
        string="Status Validasi Material", compute="_compute_xie_material_status"
    )
    # FR-16: penutupan proyek
    xie_status = fields.Selection(
        [("running", "Berjalan"), ("done", "Selesai"), ("cancelled", "Dibatalkan")],
        string="Status Proyek", default="running", required=True, tracking=True, copy=False,
    )
    xie_closed_on = fields.Datetime(string="Waktu Penutupan", readonly=True, copy=False)
    xie_closed_by = fields.Many2one("res.users", string="Ditutup oleh", readonly=True, copy=False)
    xie_cancel_reason = fields.Text(string="Alasan Pembatalan", readonly=True, copy=False, tracking=True)

    def _compute_xie_document_count(self):
        # Proyek terarsip tetap menghitung dokumen yang ikut diarsipkan bersamanya.
        data = self.env["xie.document"].with_context(active_test=False)._read_group(
            [("project_id", "in", self.ids),
             "|", ("active", "=", True), ("xie_archived_with_project", "=", True)],
            ["project_id"], ["__count"],
        )
        counts = {project.id: count for project, count in data}
        for project in self:
            project.xie_document_count = counts.get(project.id, 0)

    def _compute_xie_progress(self):
        data = self.env["project.task"]._read_group(
            [("project_id", "in", self.ids), ("state", "!=", "1_canceled")],
            ["project_id", "state"], ["__count"],
        )
        totals, done = {}, {}
        for project, state, count in data:
            totals[project.id] = totals.get(project.id, 0) + count
            if state == "1_done":
                done[project.id] = done.get(project.id, 0) + count
        for project in self:
            total = totals.get(project.id, 0)
            project.xie_progress = round(100.0 * done.get(project.id, 0) / total, 1) if total else 0.0

    @api.depends("xie_material_task_id.stage_id", "xie_material_task_id.state")
    def _compute_xie_material_status(self):
        states = dict(self.env["project.task"]._fields["state"]._description_selection(self.env))
        for project in self:
            task = project.xie_material_task_id
            if not task:
                project.xie_material_status = False
            elif task.stage_id.xie_stage_role == "material" or task.state in ("1_done", "1_canceled"):
                project.xie_material_status = states.get(task.state, "")
            else:
                project.xie_material_status = f"{task.stage_id.name or '-'} · {states.get(task.state, '')}"

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        default_stages = self.env["project.task.type"].search([("xie_default", "=", True)])
        for project in projects:
            if not project.type_ids and default_stages:
                project.type_ids = default_stages
            project._xie_ensure_folder()
            project._xie_create_material_task()
        return projects

    def write(self, vals):
        if not self.env.su:
            self._xie_check_archived_readonly(vals)
        if "active" in vals and not vals["active"] and not self.env.su:
            running = self.filtered(lambda p: p.xie_status == "running")
            if running:
                raise UserError(_(
                    "Proyek '%s' masih berjalan. Tandai Selesai atau Dibatalkan sebelum diarsipkan.",
                    running[0].name,
                ))
        res = super().write(vals)
        if "name" in vals:
            # sudo: folder dikelola sistem; nama mengikuti nama proyek.
            self.mapped("xie_folder_id").sudo().write({"name": vals["name"]})
        if "active" in vals:
            summary = self.with_context(xie_no_notify=True)._xie_set_documents_active(bool(vals["active"]))
            self._xie_notify_active(bool(vals["active"]), summary)
        return res

    def _xie_check_archived_readonly(self, vals):
        if vals.get("active") or not set(vals) - ARCHIVED_PROJECT_WRITABLE:
            return
        archived = self.with_context(active_test=False).filtered(lambda p: not p.active)
        if archived:
            raise UserError(_(
                "Proyek '%s' sudah diarsipkan sehingga hanya dapat dibaca. Klik Pulihkan dari Arsip "
                "untuk mengubahnya.", archived[0].name,
            ))

    def _xie_task_count(self):
        return self.env["project.task"].with_context(active_test=False).search_count(
            [("project_id", "in", self.ids)]
        )

    def _xie_notify_active(self, active, summary):
        projects = xie_label(self, _("proyek"))
        if active:
            xie_notify(self.env, _(
                "%(projects)s dipulihkan beserta %(docs)s dokumen. Tautan berbagi lama tetap nonaktif; "
                "buat tautan baru bila diperlukan.", projects=projects, docs=summary["docs"],
            ), title=_("Proyek dipulihkan"))
            return
        message = _(
            "%(projects)s diarsipkan beserta %(tasks)s tugas dan %(docs)s dokumen.",
            projects=projects, tasks=self._xie_task_count(), docs=summary["docs"],
        )
        if summary["shares"]:
            message += " " + _("%s tautan berbagi dicabut.", summary["shares"])
        message += " " + _("Lihat kembali di Project → Arsip Proyek.")
        xie_notify(self.env, message, title=_("Proyek diarsipkan"))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_open_project(self):
        if self.env.su:
            return
        if not self.env.user.has_group("xie_project.group_operational"):
            raise AccessError(_("Hanya Operational atau Director yang dapat menghapus proyek secara permanen."))
        blocked = self.with_context(active_test=False).filtered(
            lambda p: p.active or p.xie_status not in CLOSED_PROJECT_STATES
        )
        if blocked:
            raise UserError(_(
                "Proyek '%s' harus ditutup (Selesai/Dibatalkan) dan diarsipkan sebelum dihapus permanen.",
                blocked[0].name,
            ))

    def unlink(self):
        # Odoo menjalankan pemeriksaan @api.ondelete di dalam super().unlink(), padahal dokumen
        # dan tugas sudah dihapus di bawah ini; jadi pemeriksaan dipanggil lebih dulu.
        self._unlink_except_open_project()
        projects, tasks = xie_label(self, _("proyek")), self._xie_task_count()
        docs = self.with_context(xie_no_notify=True)._xie_purge_documents()
        # Tugas dihapus lebih dulu: bawaan Odoo menghapusnya setelah proyek, saat tugas sudah
        # tanpa proyek (dianggap tugas privat) sehingga record rule menolak pengelola proyek.
        self.with_context(active_test=False).mapped("tasks").unlink()
        res = super().unlink()
        xie_notify(self.env, _(
            "%(projects)s dihapus permanen beserta %(tasks)s tugas dan %(docs)s dokumen.",
            projects=projects, tasks=tasks, docs=docs,
        ), title=_("Proyek dihapus"), kind="warning")
        return res

    # ------------------------------------------------------------------
    # FR-16: penutupan, arsip, dan penghapusan
    # ------------------------------------------------------------------
    def _xie_folders(self):
        roots = self.with_context(active_test=False).mapped("xie_folder_id")
        if not roots:
            return self.env["xie.document.folder"]
        return self.env["xie.document.folder"].with_context(active_test=False).search(
            [("id", "child_of", roots.ids)]
        )

    def _xie_documents(self, folders):
        domain = [("project_id", "in", self.ids)]
        if folders:
            domain = ["|", ("folder_id", "in", folders.ids)] + domain
        return self.env["xie.document"].with_context(active_test=False).search(domain)

    def _xie_set_documents_active(self, active):
        """Arsipkan/pulihkan berkas proyek; kembalikan jumlah dokumen dan tautan yang terdampak."""
        folders = self._xie_folders()
        docs = self._xie_documents(folders)
        if active:
            folders.write({"active": True})
            restored = docs.filtered("xie_archived_with_project")
            restored.with_context(xie_project_restore=True).write({
                "active": True, "xie_archived_with_project": False,
            })
            return {"docs": len(restored), "shares": 0}
        archived = docs.filtered("active")
        archived.write({"active": False, "xie_archived_with_project": True})
        folders.write({"active": False})
        # Tautan berbagi ke berkas proyek tertutup dicabut dan tidak dipulihkan otomatis.
        shares = self.env["xie.document.share"].search([
            ("revoked", "=", False),
            "|", ("document_ids", "in", docs.ids), ("folder_id", "in", folders.ids),
        ])
        shares.action_revoke()
        return {"docs": len(archived), "shares": len(shares)}

    def _xie_purge_documents(self):
        """Hapus folder dan dokumen proyek; kembalikan jumlah dokumen yang dihapus."""
        folders = self._xie_folders()
        docs = self._xie_documents(folders)
        count = len(docs)
        docs.unlink()
        # Folder dihapus dari yang terdalam karena parent_id memakai ondelete=restrict.
        for folder in folders.sorted(lambda f: len(f.parent_path or ""), reverse=True):
            folder.unlink()
        return count

    def _xie_check_running(self):
        for project in self:
            if project.xie_status != "running":
                raise UserError(_("Proyek '%s' sudah ditutup.", project.name))

    def action_xie_mark_done(self):
        self._xie_check_running()
        for project in self:
            open_count = self.env["project.task"].search_count([
                ("project_id", "=", project.id), ("state", "not in", CLOSED_TASK_STATES),
            ])
            if open_count:
                raise UserError(_(
                    "Proyek '%(name)s' masih memiliki %(count)s tugas aktif. Selesaikan atau "
                    "batalkan tugas tersebut terlebih dulu, atau gunakan Batalkan Proyek.",
                    name=project.name, count=open_count,
                ))
        self.write({
            "xie_status": "done",
            "xie_closed_on": fields.Datetime.now(),
            "xie_closed_by": self.env.uid,
        })
        xie_notify(self.env, _(
            "%s ditandai Selesai. Arsipkan proyek bila sudah tidak digunakan.", xie_label(self, _("proyek")),
        ), title=_("Proyek selesai"))

    def action_xie_open_cancel_wizard(self):
        self._xie_check_running()
        return {
            "type": "ir.actions.act_window",
            "name": _("Batalkan Proyek"),
            "res_model": "xie.project.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_project_id": self.id},
        }

    def _xie_cancel(self, reason):
        self._xie_check_running()
        tasks = self.env["project.task"].search([
            ("project_id", "in", self.ids), ("state", "not in", CLOSED_TASK_STATES),
        ])
        tasks.write({"state": "1_canceled"})
        self.write({
            "xie_status": "cancelled",
            "xie_cancel_reason": reason,
            "xie_closed_on": fields.Datetime.now(),
            "xie_closed_by": self.env.uid,
        })
        for project in self:
            project.message_post(body=Markup(_("Proyek dibatalkan. Alasan: %s")) % reason)
        xie_notify(self.env, _(
            "%(projects)s dibatalkan; %(tasks)s tugas aktif ikut dibatalkan.",
            projects=xie_label(self, _("proyek")), tasks=len(tasks),
        ), title=_("Proyek dibatalkan"))

    def action_xie_reopen(self):
        self.write({
            "xie_status": "running",
            "xie_closed_on": False,
            "xie_closed_by": False,
            "xie_cancel_reason": False,
        })
        xie_notify(self.env, _("%s dibuka kembali dan berstatus Berjalan.", xie_label(self, _("proyek"))),
                   title=_("Proyek dibuka kembali"))

    def action_xie_archive(self):
        self.write({"active": False})

    def action_xie_unarchive(self):
        self.write({"active": True})

    def action_xie_delete(self):
        self.unlink()
        return self.env["ir.actions.act_window"]._for_xml_id("xie_project.xie_project_archive_action")

    def _xie_ensure_folder(self):
        self.ensure_one()
        if not self.xie_folder_id:
            parent = self.env.ref("xie_documents.folder_projects", raise_if_not_found=False)
            # sudo: folder proyek dibuat sistem walaupun pembuat proyek bukan pengelola dokumen.
            folder = self.env["xie.document.folder"].sudo().create({
                "name": self.name,
                "parent_id": parent.id if parent else False,
                "project_id": self.id,
                "owner_id": (self.user_id or self.env.user).id,
            })
            self.sudo().xie_folder_id = folder
        return self.xie_folder_id

    def _xie_create_material_task(self):
        """FR-10: setiap proyek wajib memiliki tugas validasi harga material sebelum RAB."""
        self.ensure_one()
        if self.xie_material_task_id:
            return self.xie_material_task_id
        stage = self.type_ids.filtered(lambda s: s.xie_stage_role == "material")[:1]
        task = self.env["project.task"].create({
            "name": _("Validasi Harga Material"),
            "project_id": self.id,
            "stage_id": stage.id or False,
            "xie_is_material_task": True,
            "description": _(
                "<p>Unggah dokumen <b>Kebutuhan Material</b> (Design Team) dan "
                "<b>Penawaran Supplier</b> beserta nama supplier dan tanggal pemeriksaan harga "
                "(Operational) sebelum penyusunan RAB.</p>"
            ),
        })
        self.sudo().xie_material_task_id = task
        return task

    def action_xie_open_documents(self):
        self.ensure_one()
        if not self.active:
            # Proyek terarsip: tampilkan dokumen yang diarsipkan bersamanya (hanya-baca).
            action = self.env["ir.actions.act_window"]._for_xml_id("xie_documents.xie_document_action")
            action.update({
                "name": _("Dokumen Arsip · %s", self.name),
                "domain": [("project_id", "=", self.id), ("xie_archived_with_project", "=", True)],
                "context": {"active_test": False, "create": False},
            })
            return action
        folder = self._xie_ensure_folder()
        return folder.action_open_documents()

    def action_view_tasks(self):
        action = super().action_view_tasks()
        if not self.active:
            # Semua tugas proyek terarsip sudah ditutup, jadi filter "tugas terbuka" dilepas dan
            # formulir dibuka dalam mode hanya-baca.
            action["context"].pop("search_default_open_tasks", None)
            form = self.env.ref("xie_project.xie_task_view_form_archived")
            action["views"] = [(form.id if mode == "form" else view_id, mode)
                               for view_id, mode in action["views"]]
        return action
