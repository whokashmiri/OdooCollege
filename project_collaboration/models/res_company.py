
from odoo import _, fields, models
from odoo.exceptions import AccessError, ValidationError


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

    def _check_collaboration_admin(self):
        self.ensure_one()

        user = self.env.user

        # Check account status
        if not user.active:
            raise AccessError(
                _("Your user account is inactive.")
            )

        # Platform Owner global authority
        if user.has_group(
            "project_collaboration."
            "group_collaboration_platform_owner"
        ):
            if not self.sudo().exists():
                raise AccessError(
                    _("The requested company is unavailable.")
                )

            return True

        # Check application role
        if not user.has_group(
            "project_collaboration."
            "group_collaboration_company_admin"
        ):
            raise AccessError(
                _("You do not have company "
                  "administration authority.")
            )

        # Check user's allowed companies
        if self.id not in user.company_ids.ids:
            raise AccessError(
                _("You do not belong to this company.")
            )

        # Check currently enabled companies
        if self.id not in self.env.companies.ids:
            raise AccessError(
                _("Select the company before "
                  "performing this operation.")
            )

        # Check active administrator assignment
        assignment = self.env[
            "project.workspace.company.admin"
        ].sudo().search([
            ("company_id", "=", self.id),
            ("user_id", "=", user.id),
            ("active", "=", True),
        ], limit=1)

        if not assignment:
            raise AccessError(
                _("You do not have an active administrator "
                  "assignment for this company.")
            )

        return True

    def _get_collaboration_settings(self):
        self.ensure_one()
        self._check_collaboration_admin()

        company = self.sudo()

        return {
            "collaboration_enabled":
                company.collaboration_enabled,

            "workspace_max_task_depth":
                company.workspace_max_task_depth,
        }

    def _update_collaboration_settings(
        self,
        enabled,
        max_depth,
    ):
        self.ensure_one()
        self._check_collaboration_admin()

        if type(enabled) is not bool:
            raise ValidationError(
                _("Collaboration status must be a boolean.")
            )

        if type(max_depth) is not int or max_depth < 1:
            raise ValidationError(
                _("Maximum task depth must be "
                  "a whole number of at least 1.")
            )

        values = {
            "collaboration_enabled": enabled,
            "workspace_max_task_depth": max_depth,
        }

        return self.sudo().write(values)
