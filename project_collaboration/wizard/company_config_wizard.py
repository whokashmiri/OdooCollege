from odoo import _, api, fields , models
from odoo.exceptions import ValidationError


class ProjectCompanyConfigWizard(models.TransientModel):
    _name = "project.company.config.wizard"
    _description = "Project Collaboration Company Configuration"

    available_company_ids= fields.Many2many(
        comodel_name="res.company",
        relation="pc_config_wizard_available_company_rel",
        column1="wizard_id",
        column2="company_id",
        string="Available Companies",
        readonly=True,
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required = True,
    )

    collaboration_enabled = fields.Boolean(
        string="Enable Project Collaboration",
        required=False,
    )
    workspace_max_task_depth= fields.Integer(
        string="Maximum Task depth",
        default = 5,
        required=True,
    )

    @api.model
    def default_get(self, fields_list):
        values =  super().default_get(fields_list)

        companies = self.env[
            "res.company"
        ]._get_configurable_companies()

        if "available_company_ids" in fields_list:
            values["available_company_ids"] = [
                fields.Command.set(companies.ids)
            ]

        selected_company = companies.filtered(
            lambda company: 
            company.id == self.env.company.id
        )

        if not selected_company and len(companies) == 1:
            selected_company = companies

        if "company_id" in fields_list:
            values["company_id"] = (
                selected_company.id
                if selected_company
                else False
            )

        if selected_company:
            settings = (
                selected_company
                ._get_collaboration_settings()
            )

            for field_name, value in settings.items():
                if field_name in fields_list:
                    values[field_name] = value

        else:
            if "collaboration_enabled" in fields_list:
                values["collaboration_enabled"] = False

            if "workspace_max_task_depth" in fields_list:
                values["workspace_max_task_depth"] = 5

        return values


  
    @api.onchange("company_id")
    def _onchange_company_id(self):
        if not self.company_id:
            self.collaboration_enabled = False
            self.workspace_max_task_depth = 5
            return
        settings =(
            self.company_id
            ._get_collaboration_settings()
        )

        self.collaboration_enabled = settings[
            "collaboration_enabled"
        ]

        self.workspace_max_task_depth = settings[
            "workspace_max_task_depth"
        ]

    def action_save_configuration(self):
        self.ensure_one()
        self.check_access("write")

        if not self.company_id:
            raise ValidationError(
                _("Please select a company.")
            )

        self.company_id._update_collaboration_settings(
            enabled = self.collaboration_enabled,
            max_depth = self.workspace_max_task_depth,
        )

        return{
            "type": "ir.actions.act_window_close",
        }
