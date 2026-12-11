from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


PROJECT_STATES = [
    ("draft", "Draft"),
    ("planning", "Planning"),
    ("active", "Active"),
    ("on_hold", "On Hold"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
]


class ProjectWorkspaceRegistration(models.Model):
    _name = "project.workspace.registration"
    _description = "Project Workspace Registration"
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Project Name",
        required=True,
        index=True,
    )

    code = fields.Char(
        string="Project Reference",
        required=True,
        readonly=True,
        index=True,
        copy=False,
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        index=True,
        ondelete="restrict",
        default=lambda self: self._default_project_company(),
    )

    available_company_ids = fields.Many2many(
        comodel_name="res.company",
        string="Available Companies",
        compute="_compute_available_company_ids"
    )

    manager_id = fields.Many2one(
        comodel_name="res.users",
        string="Primary Project Manager",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )

    state = fields.Selection(
        selection=PROJECT_STATES,
        string="Project Status",
        required=True,
        default="draft",
        readonly=True,
        index=True,
    )

    active = fields.Boolean(
        string="Active",
        default=True,
        readonly=True,
    )

    assignment_reason = fields.Text(
        string="Manager Assignment Reason",
        copy=False,
    )

    _unique_project_code = models.Constraint(
        "UNIQUE(code)",
        "The project reference must be unique.",
    )



    def _set_primary_manager(self, manager):
        self.ensure_one()
        manager.ensure_one()

        if not self.env.su:
            raise AccessError(
                _("Internal primary manager "
                  "replacement operation required.")
            )

        self._check_manager_eligibility(
            self.company_id,
            manager,
        )

        workspace = self.env[
            "project.workspace"
        ].sudo().with_context(
            active_test=False
        ).search([
            ("registration_id", "=", self.id),
        ], limit=1)

        if not workspace:
            raise ValidationError(
                _("The associated workspace does not exist.")
            )

        membership = self.env[
            "project.workspace.member"
        ].sudo().search([
            ("workspace_id", "=", workspace.id),
            ("user_id", "=", manager.id),
            ("role", "=", "manager"),
            ("state", "=", "active"),
        ], limit=1)

        if not membership:
            raise ValidationError(
                _("The replacement manager must have "
                  "an active manager membership.")
            )

        return super().write({
            "manager_id": manager.id,
        })


    @api.model
    def _check_manager_eligibility(self, company, manager):
        company.ensure_one()
        manager.ensure_one()

        manager = manager.sudo()

        if not manager.exists() or not manager.active:
            raise ValidationError(
                _("The project manager must have an active account.")
            )

        if company.id not in manager.company_ids.ids:
            raise ValidationError(
                _("The project manager must belong to "
                  "the project's company.")
            )

        if not manager.has_group(
            "project_collaboration."
            "group_collaboration_project_manager"
        ):
            raise ValidationError(
                _("The selected user must hold the "
                  "Project Manager application role.")
            )

    @api.model
    def _default_project_company(self):
        companies = self.env[
            "res.company"
        ]._get_configurable_companies()

        if self.env.company in companies:
            return self.env.company
        if len(companies) == 1:
            return companies
        return False

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access("create")

        self.env[
            "project.security.guard"
        ]._acquire()

        allowed_fields = {
            "name",
            "company_id",
            "manager_id",
            "assignment_reason",
        }

        registrations = self.browse([])

        # Do not allow caller-controlled default_* values to
        # influence privileged record creation.
        clean_context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }

        for vals in vals_list:
            if set(vals) - allowed_fields:
                raise AccessError(
                    _("Unsupported project registration fields.")
                )

            name = (vals.get("name") or "").strip()

            if not name:
                raise ValidationError(
                    _("A project name is required.")
                )

            company = self.env["res.company"].browse(
                vals.get("company_id") or self.env.company.id
            )

            if not company.exists():
                raise ValidationError(
                    _("The selected company does not exist.")
                )

            # Reuse the authorization established in Phase 02.
            settings = company._get_collaboration_settings()

            if not settings["collaboration_enabled"]:
                raise ValidationError(
                    _("Project Collaboration is disabled "
                      "for the selected company.")
                )

            manager = self.env["res.users"].browse(
                vals.get("manager_id") or []
            )

            if not manager:
                raise ValidationError(
                    _("A primary project manager is required.")
                )

            self._check_manager_eligibility(
                company,
                manager,
            )

            reason = (
                vals.get("assignment_reason") or ""
            ).strip()

            if manager.id == self.env.uid and not reason:
                raise ValidationError(
                    _("A reason is required when assigning "
                      "yourself as project manager.")
                )

            code = self.env.ref(
                "project_collaboration."
                "sequence_project_workspace"
            ).sudo().next_by_id()

            if not code:
                raise ValidationError(
                    _("Unable to generate the project reference.")
                )

            prepared = {
                "name": name,
                "company_id": company.id,
                "manager_id": manager.id,
                "assignment_reason": reason,
                "code": code,
                "state": "draft",
                "active": True,
            }

            registration = super(
                ProjectWorkspaceRegistration,
                self.with_context(clean_context),
            ).create([prepared])

            workspace = self.env[
                "project.workspace"
            ].with_context(clean_context).sudo().create({
                "registration_id": registration.id,
                "description": False,
                "start_date": False,
                "planned_end_date": False,
                "actual_end_date": False,
                "priority": "1",
            })

            membership = self.env[
                "project.workspace.member"
            ].with_context(clean_context).sudo().create({
                 "workspace_id": workspace.id,
                "user_id": manager.id,
                "role": "manager",
                "state": "active",
                "invited_by_id": self.env.uid,
                "invited_at": fields.Datetime.now(),
                "joined_at": fields.Datetime.now(),
                "change_reason": (
                    reason or "Initial project manager assignment"
                ),
            })
            membership._record_audit(
                event="initial_assignment",
                reason=(
                    reason or "Initial project manager assignment"
                ),
            )

            registrations |= registration

        return registrations

    @api.depends_context("uid","company")
    def _compute_available_company_ids(self):
        companies = self.env[
            "res.company"
        ]._get_configurable_companies()

        for registration in self:
            registration.available_company_ids = companies

    def write(self, vals):
        self.check_access("write")
        self.env[
            "project.security.guard"
        ]._acquire()

        if set(vals) - {"name"}:
            raise AccessError(
            _("Only he project name can be edited"
              "through project registration")
            )

        values  = dict(vals)

        for registration in self:
            settings = (
                registration.company_id
                ._get_collaboration_settings()
            )

            if not settings["collaboration_enabled"]:
                raise ValidationError(
                    _("Project Collaboration is disabled"
                      "for this company")
                )

            if not registration.active:
                raise ValidationError(
                    _("Archived registration cannot be edited.")
                )

            if registration.state in (
                "completed","cancelled",
            ):
                raise ValidationError(
                    _("Completed or cancelled Project "
                      "registration cannot be edited")
                )

        if "name" in values:
            values["name"] =(
                values["name"] or ""
            ).strip()

            if not values["name"]:
                raise ValidationError(
                    _("A project name is required")
                )

        return super().write(values)


    def action_open_workspace(self):
        self.ensure_one()
        self.check_access("read")

        if(
            not self.env.user.active
            or not self.env.user.has_group(
                "project_collaboration."
                "group_collaboration_platform_owner"
            )
        ):
            raise AccessError(
                _("only the Platform owner can open a "
                  "workspace from project registration.")
            )
        workspace = self.env[
            "project.workspace"
        ].with_context(
            active_test = False
        ).search([
             ("registration_id", "=", self.id),
        ], limit=1)

        if not workspace:
            raise AccessError(
                _("The Project workspace is unavailable")
            )
        workspace.check_access("read")

        return{
            "type": "ir.actions.act_window",
            "name": _("Project Workspace"),
            "res_model": "project.workspace",
            "res_id": workspace.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "project_collaboration."
                        "view_project_workspace_form"
                    ).id,
                    "form"
                ),
            ],
            "target": "current",
        }

    def _set_lifecycle_values(self, values):
        self.ensure_one()

        if not self.env.su:
            raise  AccessError (
                _("Internal Lifecycle operation required.")
            )

        if set(values) - {"state", "active"}:
            raise AccessError(
                _("Unsupported lifecycle fields")
            )

        return super().write(values)




    def action_manage_memberships(self):
        self.ensure_one()
        self.check_access("read")

        self.company_id._check_collaboration_admin()

        workspace = self.env[
            "project.workspace"
        ].sudo().with_context(
            active_test=False,
        ).search([
            ("registration_id", "=", self.id),
        ], limit=1)

        if not workspace:
            raise ValidationError(
                _("The associated project workspace "
                  "does not exist.")
            )

        return workspace.with_env(
            self.env
        ).action_manage_memberships()


    def unlink(self):
        raise AccessError(
            _("Projects cannot be deleted."
              "Use the controlled archive operation.")
        )