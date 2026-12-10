from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

class ProjectWorkspaceCompanyAdmin(models.Model):
    _name = "project.workspace.company.admin"
    _description = "Project Collaboration Company Administrator"
    _rec_name = "user_id"
    _order = "company_id, user_id"
    _check_company_auto = True

    company_id = fields.Many2one(
        comodel_name = "res.company",
        string = "Company",
        required=True,
        index = True,
        ondelete = "restrict",
        default = lambda self: self.env.company,
    )

    user_id = fields.Many2one(
        comodel_name = "res.users",
        string = "Administrator",
        required=True,
        index = True,
        check_company=True,
    )

    active = fields.Boolean(
        string="Active",
        default = True,
    )

    assignment_status = fields.Selection(
        selection=[
            ("active", "Active"),
            ("archived","Archived"),
        ],
        string="Status",
        compute= "_compute_assignment_status"
    )

    assigned_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Assigned By",
        required=True,
        readonly=True,
        ondelete="restrict",
        default=lambda self: self.env.user,
        copy=False,
    )
    assigned_at = fields.Datetime(
        string="Assigned At",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
        copy=False,
    )

    _unique_company_user = models.Constraint(
        "UNIQUE(company_id , user_id)",
        "This user already has an administrator"
        "assignment for this company",
    )


    def _check_owner_authority(self):
        if not self.env.user.has_group(
            "project_collaboration."
            "group_collaboration_platform_owner"
        ):
            raise AccessError(
                _("Only the Platform Owner can manage"
                  "company administrator assignments")
            )

    @api.constrains("company_id", "user_id", "active")
    def _check_administrator_eligibility(self):
        for assignment in self:
            if not assignment.active:
                continue

            user = assignment.user_id.sudo()

            if not user.active:
                raise ValidationError(
                    _("The administrator's user account "
                      "must be active.")
                )
            if assignment.company_id not in user.company_ids:
                raise ValidationError(
                    _("The administrator must belong "
                      "to the selected company.")
                )
            if not user.has_group(
                "project_collaboration."
                "group_collaboration_company_admin"
            ):
                raise ValidationError(
                    _("The selected user must have the "
                      "Company Administrator application role.")
                )

    @api.model_create_multi
    def create(self,vals_list):
        self._check_owner_authority()

        self.env[
            "project.security.guard"
        ]._acquire()

        prepared_values = []

        for vals in vals_list:
            values = dict(vals)
            values["assigned_by_id"] = self.env.uid
            values["assigned_at"] = fields.Datetime.now()
            prepared_values.append(values)

        return super().create(prepared_values)


    @api.depends("active")
    def _compute_assignment_status(self):
        for assignment in self:
            assignment.assignment_status = (
                "active"
                if assignment.active
                else "archived"

            )

    def write(self, vals):
        self._check_owner_authority()
        self.env[
            "project.security.guard"
        ]._acquire()

        protected_fields = {
            "company_id" , "user_id", "assigned_by_id", "assigned_at",
        }

        if protected_fields.intersection(vals):
            raise ValidationError(
                _("The company, administrator and original "
                  "assignment details cannot be changed. "
                  "Archive the assignment and create another "
                  "assignment if necessary.")
            )
        return super().write(vals)
    
    def unlink(self):
         raise AccessError(
            _("Administrator assignments cannot be deleted. "
              "Archive them instead.")
        )