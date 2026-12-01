import base64
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, TransactionCase, tagged


def b64(text):
    return base64.b64encode(text.encode())


def notice_titles(env, user):
    """Judul toast (simple_notification) yang dikirim ke pengguna, berurutan."""
    env.cr.precommit.run()  # notifikasi bus baru ditulis saat commit
    titles = []
    for bus in env["bus.bus"].sudo().search([], order="id"):
        channel, message = json.loads(bus.channel), json.loads(bus.message)
        if message["type"] == "simple_notification" and channel[1:] == ["res.partner", user.partner_id.id]:
            titles.append(message["payload"]["title"])
    return titles


class XieDocumentsCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["res.users"].create({
            "name": "Doc User", "login": "xie_doc_user", "email": "doc_user@xie.test",
            "groups_id": [(6, 0, [cls.env.ref("xie_documents.group_document_user").id])],
        })
        cls.other_user = cls.env["res.users"].create({
            "name": "Doc User 2", "login": "xie_doc_user2",
            "groups_id": [(6, 0, [cls.env.ref("xie_documents.group_document_user").id])],
        })
        cls.folder = cls.env["xie.document.folder"].create({"name": "Proyek Uji"})
        cls.doc = cls.env["xie.document"].create({
            "name": "denah.txt", "folder_id": cls.folder.id, "datas": b64("versi satu"),
        })


class TestDocuments(XieDocumentsCase):
    def test_upload_creates_attachment(self):
        self.assertTrue(self.doc.attachment_id)
        self.assertEqual(self.doc.attachment_id.res_model, "xie.document")
        self.assertEqual(self.doc.attachment_id.res_id, self.doc.id)
        self.assertTrue(self.doc.checksum)
        self.assertEqual(self.doc.version_no, 1)

    def test_new_version_keeps_history_and_restore(self):
        first = self.doc.attachment_id
        self.doc._xie_add_version(b64("versi dua"), "denah.txt")
        self.assertEqual(self.doc.version_no, 2)
        self.assertEqual(len(self.doc.version_ids), 1)
        self.assertEqual(self.doc.version_ids.attachment_id, first)
        self.assertEqual(first.res_model, "xie.document.version")
        self.doc.version_ids.action_restore()
        self.assertEqual(self.doc.version_no, 3)
        self.assertEqual(base64.b64decode(self.doc.datas), b"versi satu")
        self.assertEqual(self.doc.checksum, first.checksum)

    def test_user_cannot_delete_but_can_archive_and_restore(self):
        doc = self.doc.with_user(self.user)
        with self.assertRaises(AccessError):
            doc.unlink()
        checksum = doc.checksum
        doc.action_archive()
        self.assertFalse(doc.active)
        doc.action_unarchive()
        self.assertTrue(doc.active)
        self.assertEqual(doc.checksum, checksum)

    def test_user_cannot_manage_folders(self):
        with self.assertRaises(AccessError):
            self.env["xie.document.folder"].with_user(self.user).create({"name": "Liar"})

    def test_supplier_quote_requires_supplier_and_date(self):
        quote = self.env.ref("xie_documents.tag_supplier_quote")
        with self.assertRaises(ValidationError):
            self.doc.tag_ids = [(4, quote.id)]
        supplier = self.env["res.partner"].create({"name": "PT Kayu Jati"})
        self.doc.write({
            "partner_id": supplier.id,
            "price_check_date": fields.Date.today(),
            "tag_ids": [(4, quote.id)],
        })

    def test_bulk_upload_adds_migration_tag(self):
        attachments = self.env["ir.attachment"].create([
            {"name": f"lama_{i}.txt", "datas": b64(f"isi {i}")} for i in range(3)
        ])
        wizard = self.env["xie.document.upload.wizard"].create({
            "folder_id": self.folder.id,
            "attachment_ids": [(6, 0, attachments.ids)],
            "is_migration": True,
        })
        action = wizard.action_upload()
        docs = self.env["xie.document"].search(action["domain"])
        self.assertEqual(len(docs), 3)
        self.assertIn(self.env.ref("xie_documents.tag_migration"), docs.tag_ids)
        self.assertEqual(set(docs.mapped("checksum")), set(attachments.mapped("checksum")))

    def test_archived_document_is_readonly(self):
        doc = self.doc.with_user(self.user)
        doc.action_archive()
        with self.assertRaises(UserError):
            doc.name = "baru.txt"
        with self.assertRaises(UserError):
            doc._xie_add_version(b64("versi dua"), "denah.txt")
        doc.action_unarchive()
        doc.name = "baru.txt"
        self.assertEqual(notice_titles(self.env, self.user),
                         ["Dokumen diarsipkan", "Dokumen dipulihkan", "Perubahan disimpan"])

    def test_upload_version_and_delete_are_confirmed(self):
        manager = self.env["res.users"].create({
            "name": "Doc Manager", "login": "xie_doc_manager", "email": "doc_manager@xie.test",
            "groups_id": [(6, 0, [self.env.ref("xie_documents.group_document_manager").id])],
        })
        attachment = self.env["ir.attachment"].with_user(self.user).create({"name": "a.txt", "datas": b64("a")})
        self.env["xie.document.upload.wizard"].with_user(self.user).create({
            "folder_id": self.folder.id, "attachment_ids": [(6, 0, attachment.ids)],
        }).action_upload()
        self.env["xie.document.version.wizard"].with_user(self.user).create({
            "document_id": self.doc.id, "datas": b64("versi dua"), "filename": "denah.txt",
        }).action_confirm()
        self.doc.version_ids.with_user(self.user).action_restore()
        self.assertEqual(notice_titles(self.env, self.user),
                         ["Unggahan tersimpan", "Versi baru tersimpan", "Versi dipulihkan"])
        self.doc.with_user(manager).action_xie_delete()
        self.assertFalse(self.doc.exists())
        self.assertEqual(notice_titles(self.env, manager), ["Dokumen dihapus"])

    def test_share_state_and_visibility(self):
        share = self.env["xie.document.share"].with_user(self.user).create({
            "recipient": "Klien", "document_ids": [(6, 0, self.doc.ids)],
        })
        self.assertEqual(share.state, "active")
        self.assertTrue(share._xie_is_valid())
        share.date_expire = fields.Date.today() - timedelta(days=1)
        self.assertEqual(share.state, "expired")
        self.assertFalse(share._xie_is_valid())
        self.assertFalse(
            self.env["xie.document.share"].with_user(self.other_user).search([("id", "=", share.id)])
        )
        share.date_expire = fields.Date.today()
        share.action_revoke()
        self.assertEqual(share.state, "revoked")


@tagged("post_install", "-at_install")
class TestShareController(HttpCase):
    def test_public_share_link(self):
        folder = self.env["xie.document.folder"].create({"name": "Share"})
        doc = self.env["xie.document"].create({
            "name": "render.txt", "folder_id": folder.id, "datas": b64("render"),
        })
        share = self.env["xie.document.share"].create({
            "recipient": "Workshop", "document_ids": [(6, 0, doc.ids)], "access_mode": "view",
        })
        page = self.url_open(f"/xie/share/{share.token}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("render.txt", page.text)
        file_resp = self.url_open(f"/xie/share/{share.token}/file/{doc.id}?download=1")
        self.assertEqual(file_resp.content, b"render")
        self.assertNotIn("attachment", file_resp.headers.get("Content-Disposition", ""))
        share.action_revoke()
        self.assertEqual(self.url_open(f"/xie/share/{share.token}").status_code, 410)
        self.assertEqual(self.url_open("/xie/share/token-palsu").status_code, 404)
