
from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ProjectMyAccessWizard(models.TransientModel):
    _name = "project.my.access.wizard"
    _description = "My Project Collaboration Access"

    user_name = fields.Char(
        string="User",
        readonly=True,
    )

    login = fields.Char(
        string="Login",
        readonly=True,
    )

    role_summary = fields.Text(
        string="Application Roles",
        readonly=True,
    )

    default_company_id = fields.Many2one(
        comodel_name="res.company",
        string="Default Company",
        readonly=True,
    )

    allowed_company_ids = fields.Many2many(
        comodel_name="res.company",
        relation="pc_my_access_allowed_company_rel",
        column1="wizard_id",
        column2="company_id",
        string="Allowed Companies",
        readonly=True,
    )

    selected_company_ids = fields.Many2many(
        comodel_name="res.company",
        relation="pc_my_access_selected_company_rel",
        column1="wizard_id",
        column2="company_id",
        string="Currently Selected Companies",
        readonly=True,
    )

    configurable_company_ids = fields.Many2many(
        comodel_name="res.company",
        relation="pc_my_access_configurable_company_rel",
        column1="wizard_id",
        column2="company_id",
        string="Companies Available for Configuration",
        readonly=True,
    )

    @api.model
    def _get_role_labels(self):
        user = self.env.user

        role_definitions = [
            (
                "group_collaboration_platform_owner",
                _("Platform Owner"),
            ),
            (
                "group_collaboration_company_admin",
                _("Company Administrator"),
            ),
            (
                "group_collaboration_project_manager",
                _("Project Manager"),
            ),
            (
                "group_collaboration_project_member",
                _("Project Member"),
            ),
            (
                "group_collaboration_client",
                _("Read-only Client"),
            ),
            (
                "group_collaboration_user",
                _("Collaboration"),
            ),
        ]

        roles = []

        for group_xmlid, label in role_definitions:
            if user.has_group(
                "project_collaboration." + group_xmlid
            ):
                roles.append(label)

        return roles

    @api.model
    def default_get(self, fields_list):
        self.check_access("create")

        values = super().default_get(fields_list)

        user = self.env.user
        roles = self._get_role_labels()

        if not user.active or not roles:
            raise AccessError(
                _("You do not have active "
                  "Project Collaboration access.")
            )

        configurable_companies = self.env[
            "res.company"
        ]._get_configurable_companies()

        overview = {
            "user_name": user.name,
            "login": user.login,
            "role_summary": "\n".join(roles),

            "default_company_id":
                user.company_id.id,

            "allowed_company_ids": [
                fields.Command.set(
                    user.company_ids.ids
                )
            ],

            "selected_company_ids": [
                fields.Command.set(
                    self.env.companies.ids
                )
            ],

            "configurable_company_ids": [
                fields.Command.set(
                    configurable_companies.ids
                )
            ],
        }

        values.update({
            field_name: value
            for field_name, value in overview.items()
            if field_name in fields_list
        })

        return values
