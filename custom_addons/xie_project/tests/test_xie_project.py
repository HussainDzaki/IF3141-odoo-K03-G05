import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


def b64(text):
    return base64.b64encode(text.encode())


class TestXieProject(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.designer = Users.create({
            "name": "Desainer", "login": "xie_designer", "email": "designer@xie.test",
            "groups_id": [(6, 0, [cls.env.ref("xie_project.group_design_team").id])],
        })
        cls.supervisor = Users.create({
            "name": "Supervisor", "login": "xie_supervisor", "email": "supervisor@xie.test",
            "groups_id": [(6, 0, [cls.env.ref("xie_project.group_designer_supervisor").id])],
        })
        cls.project = cls.env["project.project"].with_user(cls.supervisor).create({
            "name": "Rumah Uji", "privacy_visibility": "employees",
        })
        cls.task = cls.env["project.task"].with_user(cls.supervisor).create({
            "name": "Desain Dapur", "project_id": cls.project.id,
            "user_ids": [(6, 0, cls.designer.ids)],
        })

    def test_roles_are_computed(self):
        self.assertEqual(self.designer.xie_role, "design_team")
        self.assertEqual(self.supervisor.xie_role, "supervisor")
        self.assertTrue(self.supervisor.has_group("project.group_project_manager"))
        self.assertFalse(self.designer.has_group("project.group_project_manager"))

    def test_project_setup(self):
        self.assertTrue(self.project.xie_folder_id)
        self.assertEqual(self.project.xie_folder_id.parent_id, self.env.ref("xie_documents.folder_projects"))
        roles = set(self.project.type_ids.mapped("xie_stage_role"))
        self.assertTrue({"moodboard", "revision", "approval", "material"} <= roles)
        material = self.project.xie_material_task_id
        self.assertTrue(material.xie_is_material_task)
        self.assertEqual(material.stage_id.xie_stage_role, "material")

    def test_task_attachment_synced_to_documents_and_versioned(self):
        att = self.env["ir.attachment"].with_user(self.designer).create({
            "name": "dapur.txt", "datas": b64("v1"),
            "res_model": "project.task", "res_id": self.task.id,
        })
        doc = self.env["xie.document"].search([("attachment_id", "=", att.id)])
        self.assertEqual(len(doc), 1)
        self.assertEqual(doc.folder_id, self.project.xie_folder_id)
        self.assertEqual(doc.project_id, self.project)
        self.assertEqual(doc.task_id, self.task)
        self.assertEqual(doc.create_uid, self.designer)
        # Unggahan ulang dengan nama sama pada tugas yang sama = versi baru.
        att2 = self.env["ir.attachment"].with_user(self.designer).create({
            "name": "dapur.txt", "datas": b64("v2"),
            "res_model": "project.task", "res_id": self.task.id,
        })
        self.assertEqual(doc.attachment_id, att2)
        self.assertEqual(doc.version_no, 2)
        self.assertEqual(self.env["xie.document"].search_count([("task_id", "=", self.task.id)]), 1)

    def test_document_uploaded_in_documents_appears_on_task(self):
        doc = self.env["xie.document"].with_user(self.designer).create({
            "name": "brief.txt", "folder_id": self.project.xie_folder_id.id,
            "task_id": self.task.id, "datas": b64("brief"),
        })
        self.assertEqual(doc.attachment_id.res_model, "project.task")
        self.assertEqual(doc.attachment_id.res_id, self.task.id)
        self.assertEqual(self.env["xie.document"].search_count([("task_id", "=", self.task.id)]), 1)

    def _feedback(self, **vals):
        values = {
            "task_id": self.task.id, "client_contact": "Ibu Sinta", "subject": "design",
            "decision": "revision", "revision_type": "major", "feedback": "Ganti warna",
        }
        values.update(vals)
        return self.env["xie.task.feedback"].with_user(self.designer).create(values)

    def test_revision_rounds_limited_to_three(self):
        rounds = [self._feedback() for _i in range(3)]
        self.assertEqual([fb.round_no for fb in rounds], [1, 2, 3])
        # Revisi ke-1 sampai ke-3 langsung berlaku, tanpa tanggapan tim.
        self.assertFalse(any(fb.team_response for fb in rounds))
        self.assertFalse(self.task.xie_revision_pending)
        self.assertEqual(self.task.xie_major_revision_count, 3)
        self.assertEqual(self.task.stage_id.xie_stage_role, "revision")
        self.assertEqual(self.task.state, "02_changes_requested")
        minor = self._feedback(revision_type="minor")
        self.assertFalse(minor.round_no)
        self.assertFalse(minor.team_response)

    def _over_limit(self):
        for _i in range(3):
            self._feedback()
        self._feedback(decision="approved", feedback=False)
        fb = self._feedback(feedback="Ubah total tata letak")
        self.assertEqual((fb.round_no, fb.team_response), (4, "pending"))
        self.assertTrue(self.task.xie_revision_pending)
        # Tugas tidak berpindah sampai tim menanggapi.
        self.assertEqual(self.task.stage_id.xie_stage_role, "approval")
        self.assertEqual(self.task.xie_approval_state, "approved")
        self.assertIn("Melebihi batas", self.task.message_ids[0].body)
        return fb

    def _respond(self, fb, action, note=False):
        wizard = self.env["xie.feedback.response.wizard"].with_user(self.designer).create(
            {"feedback_id": fb.id, "note": note}
        )
        getattr(wizard, action)()

    def test_over_limit_revision_accepted_by_team(self):
        fb = self._over_limit()
        self._respond(fb, "action_accept")
        self.assertEqual(fb.team_response, "accepted")
        self.assertEqual(fb.response_uid, self.designer)
        self.assertFalse(self.task.xie_revision_pending)
        self.assertEqual(self.task.xie_major_revision_count, 4)
        self.assertEqual(self.task.stage_id.xie_stage_role, "revision")
        self.assertEqual(self.task.state, "02_changes_requested")
        self.assertIn("menerima revisi mayor ke-4", self.task.message_ids[0].body)
        with self.assertRaises(UserError):
            self._respond(fb, "action_reject", "terlambat")

    def test_over_limit_revision_rejected_by_team(self):
        fb = self._over_limit()
        with self.assertRaises(UserError):
            self._respond(fb, "action_reject")
        self._respond(fb, "action_reject", "Revisi lanjutan dikenai biaya tambahan")
        self.assertEqual(fb.team_response, "rejected")
        self.assertEqual(fb.response_note, "Revisi lanjutan dikenai biaya tambahan")
        self.assertFalse(self.task.xie_revision_pending)
        self.assertEqual(self.task.xie_major_revision_count, 3)
        self.assertEqual(self.task.stage_id.xie_stage_role, "approval")
        self.assertEqual(self.task.xie_approval_state, "approved")
        self.assertIn("biaya tambahan", self.task.message_ids[0].body)

    def test_feedback_from_task_dialog_without_task_id(self):
        # Dialog dari kartu tugas tidak mengirim task_id (field readonly), hanya default konteks.
        fb = self.env["xie.task.feedback"].with_user(self.designer).with_context(
            default_task_id=self.task.id
        ).create({"client_contact": "Ibu Sinta", "decision": "revision",
                  "revision_type": "major", "feedback": "Ganti warna"})
        self.assertEqual((fb.task_id, fb.round_no), (self.task, 1))

    def test_revision_requires_feedback_points(self):
        with self.assertRaises(ValidationError):
            self._feedback(feedback=False)

    def test_approval_moves_task_and_tags_evidence(self):
        evidence = self.env["ir.attachment"].with_user(self.designer).create({
            "name": "chat_klien.txt", "datas": b64("ok"),
            "res_model": "xie.task.feedback", "res_id": 0,
        })
        fb = self._feedback(decision="approved", feedback=False, attachment_ids=[(6, 0, evidence.ids)])
        self.assertEqual(self.task.xie_approval_state, "approved")
        self.assertEqual(self.task.xie_approval_date, fb.decision_date)
        self.assertEqual(self.task.stage_id.xie_stage_role, "approval")
        self.assertEqual(self.task.state, "03_approved")
        doc = self.env["xie.document"].search([("attachment_id", "=", evidence.id)])
        self.assertIn(self.env.ref("xie_documents.tag_approval_evidence"), doc.tag_ids)
        self.assertIn("Klien menyetujui", self.task.message_ids[0].body)

    def test_design_team_cannot_edit_feedback(self):
        fb = self._feedback()
        with self.assertRaises(AccessError):
            fb.with_user(self.designer).write({"feedback": "ubah diam-diam"})

    def test_deadline_reminders_sent_once(self):
        now = fields.Datetime.now()
        due = self.task
        due.date_deadline = now + timedelta(days=1)
        late = due.copy({"name": "Telat", "date_deadline": now - timedelta(days=2)})
        Task = self.env["project.task"]
        Task._cron_xie_deadline_reminders()
        self.assertTrue(due.xie_due_reminder_sent)
        self.assertTrue(late.xie_late_reminder_sent)
        self.assertIn(self.designer.partner_id, late.message_ids[0].partner_ids)
        count = len(late.message_ids)
        Task._cron_xie_deadline_reminders()
        self.assertEqual(len(late.message_ids), count)
        late.date_deadline = now - timedelta(days=1)
        self.assertFalse(late.xie_late_reminder_sent)

    def test_deadline_indicator_and_progress(self):
        self.task.date_deadline = fields.Datetime.now() - timedelta(days=1)
        self.assertEqual(self.task.xie_deadline_state, "late")
        self.task.date_deadline = fields.Datetime.now() + timedelta(days=10)
        self.assertEqual(self.task.xie_deadline_state, "ok")
        self.task.state = "1_done"
        self.assertEqual(self.task.xie_deadline_state, "closed")
        # 2 tugas (tugas ini selesai + tugas validasi material) => 50%.
        self.project.invalidate_recordset(["xie_progress"])
        self.assertEqual(self.project.xie_progress, 50.0)

    def test_plan_dates_for_calendar(self):
        self.task.write({
            "xie_date_start": fields.Date.today(),
            "date_deadline": fields.Datetime.now() + timedelta(days=5),
        })
        self.assertEqual(self.task.xie_plan_start, fields.Date.today())
        self.assertTrue(self.task.xie_plan_end >= self.task.xie_plan_start)
        with self.assertRaises(ValidationError):
            self.task.xie_date_start = fields.Date.today() + timedelta(days=30)
