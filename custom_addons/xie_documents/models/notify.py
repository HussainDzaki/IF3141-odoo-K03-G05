"""Notifikasi singkat (toast) yang mengonfirmasi hasil tindakan pengguna."""


def xie_label(records, noun):
    """'Nama' untuk satu rekaman, '3 dokumen' untuk beberapa."""
    if len(records) == 1:
        return f"'{records.display_name}'"
    return f"{len(records)} {noun}"


def xie_notify(env, message, title=None, kind="success"):
    """Kirim toast ke klien web pengguna yang bertindak; terkirim setelah transaksi commit.

    Tidak dikirim untuk proses sistem (superuser) atau bila konteks berisi ``xie_no_notify``,
    mis. dokumen yang ikut diarsipkan bersama proyeknya.
    """
    if env.su or env.context.get("xie_no_notify"):
        return
    env["bus.bus"]._sendone(env.user.partner_id, "simple_notification", {
        "type": kind,
        "title": title or "",
        "message": message,
        "sticky": False,
    })
