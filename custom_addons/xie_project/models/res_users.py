from odoo import api, fields, models

ROLE_GROUPS = [
    ("director", "xie_project.group_director"),
    ("operational", "xie_project.group_operational"),
    ("supervisor", "xie_project.group_designer_supervisor"),
    ("design_team", "xie_project.group_design_team"),
]


class ResUsers(models.Model):
    _inherit = "res.users"

    xie_role = fields.Selection(
        [("director", "Director"), ("operational", "Operational"),
         ("supervisor", "Designer Supervisor"), ("design_team", "Design Team")],
        string="Peran Jabatan", compute="_compute_xie_role", store=True,
    )
    xie_is_system_admin = fields.Boolean(
        string="Administrator Sistem", compute="_compute_xie_role", store=True
    )

    @api.depends("groups_id")
    def _compute_xie_role(self):
        groups = {role: self.env.ref(xmlid, raise_if_not_found=False) for role, xmlid in ROLE_GROUPS}
        system = self.env.ref("base.group_system")
        for user in self:
            user.xie_role = next(
                (role for role, _xmlid in ROLE_GROUPS if groups[role] and groups[role] in user.groups_id),
                False,
            )
            user.xie_is_system_admin = system in user.groups_id
