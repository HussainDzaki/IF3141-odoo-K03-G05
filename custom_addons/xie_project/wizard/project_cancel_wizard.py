from odoo import fields, models


class XieProjectCancelWizard(models.TransientModel):
    _name = "xie.project.cancel.wizard"
    _description = "Pembatalan Proyek"

    project_id = fields.Many2one("project.project", string="Proyek", required=True)
    reason = fields.Text(string="Alasan Pembatalan", required=True)

    def action_confirm(self):
        self.ensure_one()
        self.project_id._xie_cancel(self.reason)
        return {"type": "ir.actions.act_window_close"}
