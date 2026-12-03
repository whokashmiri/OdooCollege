from odoo import _, api, fields , models
from odoo.exceptions import ValidationError


class ProjectCompanyConfigWizard(models.TransientModel):
    _name = "project.company.config.wizard"
    _description = "Project Collaboration Company Configuration"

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
