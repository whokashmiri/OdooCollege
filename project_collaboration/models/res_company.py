
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    collaboration_enabled = fields.Boolean(
        string="Enable Project Collaboration",
        default=False,
        groups="base.group_system",
        help=(
            "Enable project collaboration functionality "
            "for this company."
        ),
    )

    workspace_max_task_depth = fields.Integer(
        string="Maximum Task Depth",
        default=5,
        required=True,
        groups="base.group_system",
        help=(
            "Maximum number of task hierarchy levels, "
            "including the root task."
        ),
    )

    workspace_admin_ids = fields.One2many(
        comodel_name="project.workspace.company.admin",
        inverse_name="company_id",
        string="Collaboration Administrators",
        groups="base.group_system,"
               "project_collaboration."
               "group_collaboration_platform_owner",
        copy=False,
    )

    _check_workspace_max_task_depth = models.Constraint(
        "CHECK(workspace_max_task_depth >= 1)",
        "Maximum task depth must be at least 1.",
    )
