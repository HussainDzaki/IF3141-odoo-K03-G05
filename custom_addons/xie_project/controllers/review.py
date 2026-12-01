from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request

from odoo.addons.xie_documents.controllers.share import XieShareController


class XieReviewController(XieShareController):
    """FR-15: klien mengirim persetujuan/revisi dari halaman tautan peninjauan."""

    @http.route(
        "/xie/share/<string:token>/decision",
        type="http", auth="public", methods=["POST"], website=False,
    )
    def xie_share_decision(self, token, client_name="", decision="", feedback="", **kwargs):
        share = self._xie_get_share(token)
        if not share._xie_is_valid() or not share.allow_approval:
            raise NotFound()
        if share.feedback_id:
            return request.redirect(f"/xie/share/{token}")
        error = share._xie_submit_client_decision(client_name, decision, feedback)
        if error:
            return self._xie_render_page(share, review_error=error, review_values={
                "client_name": client_name, "decision": decision, "feedback": feedback,
            })
        return request.redirect(f"/xie/share/{token}")
