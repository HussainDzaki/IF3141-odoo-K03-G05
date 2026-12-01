from werkzeug.exceptions import NotFound

from odoo import fields, http
from odoo.http import request


class XieShareController(http.Controller):
    def _xie_get_share(self, token):
        # sudo: pengunjung publik tidak punya akun; token acak berfungsi sebagai kredensial.
        share = request.env["xie.document.share"].sudo().search([("token", "=", token)], limit=1)
        if not share:
            raise NotFound()
        return share

    @http.route("/xie/share/<string:token>", type="http", auth="public", website=False)
    def xie_share_page(self, token, **kwargs):
        share = self._xie_get_share(token)
        if not share._xie_is_valid():
            return request.render(
                "xie_documents.share_unavailable", {"share": share}, status=410
            )
        share.write({
            "access_count": share.access_count + 1,
            "last_access_on": fields.Datetime.now(),
        })
        return self._xie_render_page(share)

    def _xie_render_page(self, share, **extra):
        values = {
            "share": share,
            "documents": share._xie_get_documents(),
            "company": share.create_uid.company_id,
        }
        values.update(extra)
        return request.render("xie_documents.share_page", values)

    @http.route(
        "/xie/share/<string:token>/file/<int:document_id>",
        type="http", auth="public", website=False,
    )
    def xie_share_file(self, token, document_id, download=None, **kwargs):
        share = self._xie_get_share(token)
        if not share._xie_is_valid():
            raise NotFound()
        document = share._xie_get_documents().filtered(lambda d: d.id == document_id)
        if not document or not document.attachment_id:
            raise NotFound()
        as_attachment = bool(download) and share.access_mode == "download"
        stream = request.env["ir.binary"]._get_stream_from(document.attachment_id.sudo())
        return stream.get_response(as_attachment=as_attachment)
