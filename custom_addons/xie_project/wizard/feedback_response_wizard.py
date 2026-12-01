from odoo import fields, models


class XieFeedbackResponseWizard(models.TransientModel):
    _name = "xie.feedback.response.wizard"
    _description = "Tanggapan Tim atas Revisi di Atas Batas"

    feedback_id = fields.Many2one("xie.task.feedback", string="Permintaan Revisi", required=True)
    task_id = fields.Many2one(related="feedback_id.task_id")
    round_no = fields.Integer(related="feedback_id.round_no")
    client_contact = fields.Char(related="feedback_id.client_contact")
    feedback = fields.Text(related="feedback_id.feedback")
    note = fields.Text(string="Catatan / Alasan")

    def action_accept(self):
        self.ensure_one()
        self.feedback_id._xie_respond(True, self.note)
        return {"type": "ir.actions.act_window_close"}

    def action_reject(self):
        self.ensure_one()
        self.feedback_id._xie_respond(False, self.note)
        return {"type": "ir.actions.act_window_close"}
