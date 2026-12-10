from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ProjectWorkspaceAudit(models.Model):
    _name="project.workspace.audit"
    _description = "Project Workspace Audit History"
    _order = "event_at desc, id desc"
    _check_company_auto = True
    _allow_sudo_commands = False

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project",
        required=True,
        index= True,
        ondelete="restrict"
    )

    company_id = fields.Many2one(
        related='workspace_id.company_id',
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )

    membership_id = fields.Many2one(
        comodel_name="project.workspace.member",
        string="Membership",
        index= True,
        ondelete= "restrict",
        check_company=True,
    )

    actor_id= fields.Many2one(
        comodel_name="res.users",
        string="Performed By",
        required=True,
        index= True,
        ondelete="restrict",
    )

    target_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Affected User",
        required=True,
        index= True,
        ondelete="restrict",
    )

    event = fields.Selection(
        selection=[
            ("initial_assignment", "Initial Assignment"),
            ("invited","Invitation"),
            ("activated","Activation"),
            ("suspended","Suspended"),
            ("removed","Removal"),
            ("reinvited","Reinvitation"),
            ("role_changed","Role Change"),
            ("manager_replaced","Primary Manager Replacement"),
            ("eligibility_revoked", "Eligibility Revoked")
        ],
        string="Event",
        required=True,
        index=True,
    )

    old_state= fields.Char(
        string="Previous State",
    )
    new_state = fields.Char(
        string="new State",
    )

    old_role = fields.Char(
        string="Previous Role",
    )

    new_role = fields.Char(
        string="New Role",
    )

    reason = fields.Text(
        string="Reason",
        required=True,
    )

    event_at = fields.Datetime(
        string="Event Time",
        required=True,
        default = fields.Datetime.now,
        index = True,

    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(
                _("Audit records can only be generated"
                  "by controlled application operations.")
            )
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(
            _("Project audit records cannot be modified")
        )

    def unlink(self):
        raise AccessError(
            _("Project audit records cannot be deleted")
        )

