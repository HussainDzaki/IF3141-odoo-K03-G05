import base64
import io
from datetime import datetime, time, timedelta

from odoo import fields

PALETTES = {
    "moodboard_japandi.png": ["#e8e0d4", "#c8b59b", "#8a6f55", "#4a4038", "#9aa58f"],
    "moodboard_industrial.png": ["#2f2f2f", "#6b6b6b", "#b07a4f", "#d9cbb8", "#3e5a5c"],
    "moodboard_tropis.png": ["#f2eadf", "#7f9c7a", "#3f5e47", "#c9a27a", "#e4d3b8"],
    "render_ruang_tamu.png": ["#d8cfc4", "#a88a6d", "#5d4a3c", "#eae4dc", "#7f8c7a"],
}


def _png(colors):
    """Kartu palet warna sederhana sebagai pengganti mood board."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (800, 600), "#f6f3ee")
    draw = ImageDraw.Draw(img)
    w = 800 // len(colors)
    for i, color in enumerate(colors):
        draw.rectangle([i * w, 0, (i + 1) * w, 430], fill=color)
    draw.rounded_rectangle([40, 470, 760, 560], radius=20, fill="#2b2621")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue())


def _pdf(title):
    text = title.replace("(", "").replace(")", "")
    stream = f"BT /F1 20 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return base64.b64encode(out)


def _text(content):
    return base64.b64encode(content.encode())


def post_init_hook(env):
    ref = env.ref
    today = fields.Date.context_today(env["res.users"])
    env.company.name = "CV Xie Interior"
    env["res.lang"]._activate_lang("id_ID")
    env["ir.module.module"].search([("state", "=", "installed")])._update_translations(filter_lang=["id_ID"])
    demo_users = env["res.users"].search([("login", "in", [
        "director", "operational", "supervisor", "dewi", "bayu", "nadia",
    ])])
    (demo_users | ref("base.user_admin")).write({"lang": "id_ID", "tz": "Asia/Jakarta"})
    ref("base.user_admin").notification_type = "inbox"

    director, operational, supervisor = ref("xie_demo.user_director"), ref("xie_demo.user_operational"), ref("xie_demo.user_supervisor")
    dewi, bayu, nadia = ref("xie_demo.user_designer_dewi"), ref("xie_demo.user_designer_bayu"), ref("xie_demo.user_designer_nadia")

    def deadline(days):
        return datetime.combine(today + timedelta(days=days), time(10, 0))

    Project = env["project.project"].with_user(operational)
    projects = {}
    for key, name, client, service, start, end in [
        ("hendra", "Rumah Tinggal Bpk. Hendra – Citraland", "client_hendra", "design_build", -35, 40),
        ("senja", "Kafe Kopi Senja – Darmo", "client_senja", "design", -12, 55),
        ("sinta", "Apartemen Ibu Sinta – Pakuwon", "client_sinta", "furniture", 6, 50),
        ("maju", "Renovasi Kantor PT Maju Jaya", "client_maju", "renovation", -70, -4),
    ]:
        projects[key] = Project.create({
            "name": name,
            "partner_id": ref(f"xie_demo.{client}").id,
            "xie_service_type": service,
            "date_start": today + timedelta(days=start),
            "date": today + timedelta(days=end),
            "user_id": operational.id,
            "privacy_visibility": "employees",
        })

    def stage(project, role):
        return project.type_ids.filtered(lambda s: s.xie_stage_role == role)[:1].id

    Task = env["project.task"].with_user(supervisor)
    tasks = {}
    spec = [
        # key, project, name, role, users, start, deadline, priority, state
        ("h_mood", "hendra", "Mood board ruang keluarga", "done", [dewi], -33, -25, "0", "1_done"),
        ("h_layout", "hendra", "Denah & layout lantai 1", "approval", [dewi], -24, -12, "1", "03_approved"),
        ("h_kitchen", "hendra", "Desain kitchen set & pantry", "revision", [bayu], -10, 2, "1", None),
        ("h_master", "hendra", "Desain kamar tidur utama", "design", [dewi], -3, 9, "0", None),
        ("h_prod", "hendra", "Gambar kerja untuk produksi", "moodboard", [bayu, dewi], 12, 30, "0", None),
        ("s_mood", "senja", "Mood board konsep industrial", "approval", [nadia], -11, -4, "1", "03_approved"),
        ("s_bar", "senja", "Desain area bar & display", "design", [nadia], -3, 1, "1", None),
        ("s_light", "senja", "Rencana pencahayaan", "design", [bayu], -6, -1, "0", None),
        ("s_facade", "senja", "Desain fasad & signage", "moodboard", [nadia], 5, 20, "0", None),
        ("t_mood", "sinta", "Mood board japandi", "moodboard", [dewi], 6, 14, "0", None),
        ("t_wardrobe", "sinta", "Desain lemari built-in", "moodboard", [nadia], 12, 28, "0", None),
        ("m_layout", "maju", "Layout ruang kerja terbuka", "production", [bayu], -65, -40, "0", "1_done"),
        ("m_meeting", "maju", "Desain ruang rapat", "revision", [bayu], -30, -8, "1", None),
    ]
    for key, pkey, name, role, users, start, dl, prio, state in spec:
        project = projects[pkey]
        task = Task.create({
            "name": name,
            "project_id": project.id,
            "stage_id": stage(project, role),
            "user_ids": [(6, 0, [u.id for u in users])],
            "xie_date_start": today + timedelta(days=start),
            "date_deadline": deadline(dl),
            "priority": prio,
        })
        if state:
            task.state = state
        tasks[key] = task

    # Tugas validasi material otomatis: isi tenggat & penanggung jawab.
    for pkey, dl in [("hendra", 6), ("senja", 18), ("sinta", 35), ("maju", -20)]:
        projects[pkey].xie_material_task_id.write({
            "user_ids": [(6, 0, operational.ids)],
            "xie_date_start": today + timedelta(days=dl - 5),
            "date_deadline": deadline(dl),
        })
    projects["maju"].xie_material_task_id.state = "1_done"

    # Lampiran pada kartu tugas -> otomatis masuk Documents (FR-05).
    Attachment = env["ir.attachment"]

    def attach(user, task_key, name, datas):
        return Attachment.with_user(user).create({
            "name": name, "datas": datas, "res_model": "project.task", "res_id": tasks[task_key].id,
        })

    attach(dewi, "h_layout", "HENDRA_Denah_Lt1.pdf", _pdf("Denah Lantai 1 - Rumah Hendra v1"))
    attach(dewi, "h_layout", "HENDRA_Denah_Lt1.pdf", _pdf("Denah Lantai 1 - Rumah Hendra v2"))
    attach(bayu, "h_kitchen", "HENDRA_KitchenSet_Detail.dxf", _text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n"))

    # Feedback & persetujuan klien (FR-03, FR-13).
    Feedback = env["xie.task.feedback"]
    Feedback.with_user(dewi).create({
        "task_id": tasks["h_layout"].id, "subject": "design", "decision": "revision",
        "revision_type": "major", "client_contact": "Bpk. Hendra",
        "decision_date": today - timedelta(days=16),
        "feedback": "Pindahkan mushola ke dekat taman\nPerlebar akses dapur ke ruang makan",
    })
    Feedback.with_user(dewi).create({
        "task_id": tasks["h_layout"].id, "subject": "design", "decision": "approved",
        "client_contact": "Bpk. Hendra", "decision_date": today - timedelta(days=13),
    })
    for i, points in enumerate([
        "Ganti finishing kabinet atas ke HPL sage\nTambah rak bumbu tarik",
        "Island terlalu besar, kurangi 20 cm\nGunakan top table granit hitam",
    ]):
        Feedback.with_user(bayu).create({
            "task_id": tasks["h_kitchen"].id, "subject": "design", "decision": "revision",
            "revision_type": "major", "client_contact": "Ibu Hendra",
            "decision_date": today - timedelta(days=6 - i * 4), "feedback": points,
        })
    Feedback.with_user(nadia).create({
        "task_id": tasks["s_mood"].id, "subject": "moodboard", "decision": "approved",
        "client_contact": "Ibu Rina (pemilik)", "decision_date": today - timedelta(days=5),
    })
    Feedback.with_user(bayu).create({
        "task_id": tasks["m_meeting"].id, "subject": "design", "decision": "revision",
        "revision_type": "minor", "client_contact": "Pak Arief (GA)",
        "decision_date": today - timedelta(days=9), "feedback": "Warna kursi disamakan dengan logo",
    })

    # Dokumen pendukung & material (FR-04, FR-10).
    Document = env["xie.document"]
    tag = lambda x: ref(f"xie_documents.{x}").id  # noqa: E731
    hendra_folder = projects["hendra"].xie_folder_id
    Document.with_user(operational).create({
        "name": "HENDRA_Brief_Klien.pdf", "folder_id": hendra_folder.id,
        "datas": _pdf("Brief Klien - Rumah Hendra"), "tag_ids": [(6, 0, [tag("tag_brief")])],
    })
    Document.with_user(operational).create({
        "name": "HENDRA_Kontrak_Ditandatangani.pdf", "folder_id": hendra_folder.id,
        "datas": _pdf("Kontrak Desain & Build"), "tag_ids": [(6, 0, [tag("tag_contract"), tag("tag_final")])],
    })
    Document.with_user(bayu).create({
        "name": "HENDRA_Kebutuhan_Material.csv", "folder_id": hendra_folder.id,
        "task_id": projects["hendra"].xie_material_task_id.id,
        "datas": _text("material,qty,satuan\nHPL sage,24,lembar\nMultiplek 18mm,30,lembar\nGranit hitam,6,m2\n"),
        "tag_ids": [(6, 0, [tag("tag_material_need")])],
    })
    for supplier, days, item in [("supplier_jati", 3, "Multiplek & kayu jati"), ("supplier_hpl", 2, "HPL")]:
        Document.with_user(operational).create({
            "name": f"Penawaran_{item.replace(' ', '_')}.pdf", "folder_id": hendra_folder.id,
            "task_id": projects["hendra"].xie_material_task_id.id,
            "datas": _pdf(f"Penawaran harga {item}"),
            "partner_id": ref(f"xie_demo.{supplier}").id,
            "price_check_date": today - timedelta(days=days),
            "tag_ids": [(6, 0, [tag("tag_supplier_quote")])],
        })
    Document.with_user(supervisor).create({
        "name": "SOP_Penamaan_Berkas.pdf", "folder_id": ref("xie_documents.folder_internal").id,
        "datas": _pdf("SOP Penamaan: KLIEN_Proyek_JenisBerkas_vN"), "tag_ids": [(6, 0, [tag("tag_final")])],
    })
    # Contoh migrasi (FR-09).
    wizard_atts = Attachment.with_user(operational).create([
        {"name": f"MAJU_Arsip_{n}.pdf", "datas": _pdf(f"Arsip lama {n}"),
         "res_model": "xie.document.upload.wizard", "res_id": 0}
        for n in ("Survey", "Foto_Existing", "BoQ_Lama")
    ])
    env["xie.document.upload.wizard"].with_user(operational).create({
        "folder_id": projects["maju"].xie_folder_id.id,
        "attachment_ids": [(6, 0, wizard_atts.ids)],
        "is_migration": True,
    }).action_upload()

    # Berkas visual diunggah terakhir agar tampil di "Dokumen Terbaru" pada dasbor.
    attach(dewi, "h_mood", "moodboard_japandi.png", _png(PALETTES["moodboard_japandi.png"]))
    attach(nadia, "s_mood", "moodboard_industrial.png", _png(PALETTES["moodboard_industrial.png"]))
    attach(dewi, "t_mood", "moodboard_tropis.png", _png(PALETTES["moodboard_tropis.png"]))
    attach(bayu, "h_kitchen", "render_ruang_tamu.png", _png(PALETTES["render_ruang_tamu.png"]))

    # Desain yang sudah disetujui dianggap selesai.
    (tasks["h_layout"] | tasks["s_mood"]).write({"state": "1_done"})

    # Tautan berbagi contoh (FR-11).
    moodboard = Document.search([("name", "=", "moodboard_industrial.png")], limit=1)
    env["xie.document.share"].with_user(nadia).create({
        "recipient": "Ibu Rina (Kopi Senja)", "document_ids": [(6, 0, moodboard.ids)],
        "access_mode": "download",
    })
