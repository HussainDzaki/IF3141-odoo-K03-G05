import base64
import re

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, TransactionCase, tagged

from odoo.addons.xie_documents.tests.test_documents import notice_titles


def b64(text):
    return base64.b64encode(text.encode())


class XieClosureCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(no_reset_password=True)

        def user(login, group):
            return Users.create({
                "name": login, "login": login, "email": f"{login}@xie.test",
                "groups_id": [(6, 0, [cls.env.ref(f"xie_project.{group}").id])],
            })

        cls.designer = user("xie_c_designer", "group_design_team")
        cls.supervisor = user("xie_c_supervisor", "group_designer_supervisor")
        cls.operational = user("xie_c_operational", "group_operational")
        cls.project = cls.env["project.project"].with_user(cls.supervisor).create({
            "name": "Proyek Penutupan", "privacy_visibility": "employees",
        })
        cls.task = cls.env["project.task"].with_user(cls.supervisor).create({
            "name": "Desain Lobi", "project_id": cls.project.id, "user_ids": [(6, 0, cls.designer.ids)],
        })
        cls.attachment = cls.env["ir.attachment"].with_user(cls.designer).create({
            "name": "lobi.txt", "datas": b64("lobi"), "res_model": "project.task", "res_id": cls.task.id,
        })
        cls.doc = cls.env["xie.document"].search([("attachment_id", "=", cls.attachment.id)])


class TestProjectClosure(XieClosureCase):
    def test_mark_done_requires_closed_tasks(self):
        project = self.project.with_user(self.supervisor)
        with self.assertRaises(UserError):
            project.action_xie_mark_done()
        (self.task | self.project.xie_material_task_id).write({"state": "1_done"})
        project.action_xie_mark_done()
        self.assertEqual(project.xie_status, "done")
        self.assertEqual(project.xie_closed_by, self.supervisor)
        self.assertTrue(project.xie_closed_on)

    def test_cancel_cancels_open_tasks(self):
        wizard = self.env["xie.project.cancel.wizard"].with_user(self.supervisor).create({
            "project_id": self.project.id, "reason": "Klien menunda",
        })
        wizard.action_confirm()
        self.assertEqual(self.project.xie_status, "cancelled")
        self.assertEqual(self.project.xie_cancel_reason, "Klien menunda")
        tasks = self.env["project.task"].search([("project_id", "=", self.project.id)])
        self.assertEqual(set(tasks.mapped("state")), {"1_canceled"})

    def test_running_project_cannot_be_archived(self):
        with self.assertRaises(UserError):
            self.project.with_user(self.supervisor).action_archive()

    def test_archive_and_restore_with_documents(self):
        manual = self.env["xie.document"].create({
            "name": "lama.txt", "folder_id": self.project.xie_folder_id.id, "datas": b64("lama"),
        })
        manual.action_archive()
        share = self.env["xie.document.share"].with_user(self.designer).create({
            "recipient": "Klien", "document_ids": [(6, 0, self.doc.ids)],
        })
        self.project._xie_cancel("Batal")
        self.project.with_user(self.supervisor).action_xie_archive()
        self.assertFalse(self.project.active)
        self.assertFalse(self.task.active)
        self.assertFalse(self.project.xie_folder_id.active)
        self.assertFalse(self.doc.active)
        self.assertTrue(self.doc.xie_archived_with_project)
        self.assertEqual(share.state, "revoked")

        self.project.with_user(self.supervisor).action_xie_unarchive()
        self.assertTrue(self.project.active and self.task.active and self.doc.active)
        self.assertTrue(self.project.xie_folder_id.active)
        # Dokumen yang sudah diarsipkan sebelum penutupan tetap terarsip.
        self.assertFalse(manual.active)
        self.assertEqual(share.state, "revoked")

    def test_archived_project_can_be_reviewed_read_only(self):
        project = self.project.with_user(self.supervisor)
        project._xie_cancel("Batal")
        project.action_xie_archive()
        self.assertEqual(notice_titles(self.env, self.supervisor), ["Proyek dibatalkan", "Proyek diarsipkan"])
        project.invalidate_recordset()

        # Dokumen yang ikut diarsipkan tetap terhitung dan dapat dibuka dari proyek dan tugas.
        self.assertEqual(project.xie_document_count, 1)
        self.assertEqual(self.task.with_user(self.designer).xie_document_count, 1)
        action = project.action_xie_open_documents()
        docs = self.env["xie.document"].with_context(**action["context"]).search(action["domain"])
        self.assertEqual(docs, self.doc)

        tasks_action = project.action_view_tasks()
        self.assertNotIn("search_default_open_tasks", tasks_action["context"])
        form = self.env.ref("xie_project.xie_task_view_form_archived")
        self.assertIn((form.id, "form"), [tuple(v) for v in tasks_action["views"]])

        with self.assertRaises(UserError):
            project.name = "Ubah"
        with self.assertRaises(UserError):
            self.task.with_user(self.supervisor).name = "Ubah"
        with self.assertRaises(UserError):
            self.doc.with_user(self.supervisor).name = "ubah.txt"
        # Dokumen yang diarsipkan bersama proyek hanya dipulihkan bersama proyeknya.
        with self.assertRaises(UserError):
            self.doc.with_user(self.supervisor).action_unarchive()
        project.action_xie_unarchive()
        self.assertTrue(self.doc.active)
        project.name = "Ubah"

    def test_delete_rules_and_purge(self):
        with self.assertRaises(UserError):
            self.project.with_user(self.operational).unlink()
        self.project._xie_cancel("Batal")
        self.project.action_xie_archive()
        with self.assertRaises(AccessError):
            self.project.with_user(self.supervisor).unlink()
        folder, doc, att, task = self.project.xie_folder_id, self.doc, self.attachment, self.task
        self.project.with_user(self.operational).action_xie_delete()
        self.assertFalse(self.project.exists())
        self.assertFalse(task.exists())
        self.assertFalse(folder.exists())
        self.assertFalse(doc.exists())
        self.assertFalse(att.exists())
        self.assertEqual(notice_titles(self.env, self.operational), ["Proyek dihapus"])


class TestClientReview(XieClosureCase):
    def _share(self, **vals):
        values = {
            "recipient": "Ibu Sinta", "document_ids": [(6, 0, self.doc.ids)],
            "task_id": self.task.id, "allow_approval": True, "approval_subject": "design",
        }
        values.update(vals)
        return self.env["xie.document.share"].with_user(self.designer).create(values)

    def test_request_approval_needs_documents(self):
        empty = self.env["project.task"].create({"name": "Kosong", "project_id": self.project.id})
        with self.assertRaises(UserError):
            empty.action_xie_request_approval()
        action = self.task.action_xie_request_approval()
        self.assertTrue(action["context"]["default_allow_approval"])
        self.assertEqual(action["context"]["default_document_ids"], [(6, 0, self.doc.ids)])

    def test_client_approves_once(self):
        share = self._share()
        self.assertEqual(share.approval_state, "waiting")
        self.assertFalse(share.sudo()._xie_submit_client_decision("Ibu Sinta", "approved", ""))
        fb = share.feedback_id
        self.assertEqual(fb.source, "client_link")
        self.assertEqual(fb.client_contact, "Ibu Sinta")
        self.assertEqual(self.task.xie_approval_state, "approved")
        self.assertEqual(share.approval_state, "decided")
        self.assertFalse(share._xie_can_decide())
        self.assertTrue(any("tautan peninjauan" in m.body for m in self.task.message_ids))

    def test_client_revision_validation_and_over_limit(self):
        share = self._share()
        self.assertTrue(share.sudo()._xie_submit_client_decision("Ibu Sinta", "revision", ""))
        self.assertTrue(share.sudo()._xie_submit_client_decision("", "approved", ""))
        Feedback = self.env["xie.task.feedback"]
        for _i in range(3):
            Feedback.create({
                "task_id": self.task.id, "client_contact": "X", "decision": "revision",
                "revision_type": "major", "feedback": "ubah",
            })
        self.task.stage_id = self.project.type_ids.filtered(lambda s: s.xie_stage_role == "approval")
        stage = self.task.stage_id
        # Revisi ke-4 dari klien tetap diterima sistem, tetapi menunggu tanggapan tim.
        self.assertFalse(share.sudo()._xie_submit_client_decision("Ibu Sinta", "revision", "lagi"))
        fb = share.feedback_id
        self.assertEqual((fb.round_no, fb.team_response), (4, "pending"))
        self.assertTrue(self.task.xie_revision_pending)
        self.assertEqual(self.task.stage_id, stage)


@tagged("post_install", "-at_install")
class TestClientReviewHttp(HttpCase):
    def test_public_decision_form(self):
        project = self.env["project.project"].create({"name": "Proyek HTTP"})
        task = self.env["project.task"].create({"name": "Mood board", "project_id": project.id})
        doc = self.env["xie.document"].create({
            "name": "mb.txt", "folder_id": project.xie_folder_id.id, "task_id": task.id, "datas": b64("mb"),
        })
        share = self.env["xie.document.share"].create({
            "recipient": "Pak Budi", "document_ids": [(6, 0, doc.ids)], "task_id": task.id,
            "allow_approval": True, "approval_subject": "moodboard",
        })
        page = self.url_open(f"/xie/share/{share.token}")
        self.assertIn("Kirim Keputusan", page.text)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        url = f"/xie/share/{share.token}/decision"
        # Revisi tanpa poin ditolak dan formulir ditampilkan ulang dengan pesan.
        resp = self.url_open(url, data={"csrf_token": csrf, "client_name": "Pak Budi", "decision": "revision"})
        self.assertIn("poin revisi", resp.text)
        self.assertFalse(share.feedback_id)
        resp = self.url_open(url, data={
            "csrf_token": csrf, "client_name": "Pak Budi", "decision": "revision",
            "feedback": "Warna lebih hangat\nTambah tanaman",
        })
        self.assertIn("keputusan Anda telah kami terima", resp.text)
        self.assertEqual(share.feedback_id.round_no, 1)
        self.assertEqual(task.xie_approval_state, "revision")
        # Keputusan kedua pada tautan yang sama diabaikan.
        self.url_open(url, data={"csrf_token": csrf, "client_name": "Pak Budi", "decision": "approved"})
        self.assertEqual(self.env["xie.task.feedback"].search_count([("task_id", "=", task.id)]), 1)
