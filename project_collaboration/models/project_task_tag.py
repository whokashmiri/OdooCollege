
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class ProjectTaskTag(models.Model):
    _name = "project.task.tag"
    _description = "Project Task Tag"
    _order = "name, id"
    _check_company_auto = True
    _allow_sudo_commands = False

    name = fields.Char(
        string="Tag Name",
        required=True,
        index=True,
    )

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project",
        required=True,
        index=True,
        ondelete="restrict",
    )

    company_id = fields.Many2one(
        related="workspace_id.company_id",
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )

    can_manage_tag = fields.Boolean(
        compute="_compute_can_manage_tag",
        compute_sudo=False,
    )

    color = fields.Integer(
        string="Color",
        default=0,
    )

    _unique_workspace_tag = models.Constraint(
        "UNIQUE(workspace_id, name)",
        "A task tag with this name already "
        "exists in the selected project.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access("create")

        self.env[
            "project.security.guard"
        ]._acquire()

        prepared = []

        for vals in vals_list:
            if set(vals) - {
                "name",
                "workspace_id",
                "color",
            }:
                raise AccessError(
                    _("Unsupported task tag fields.")
                )

            values = dict(vals)

            workspace_id = values.get(
                "workspace_id"
            )

            if (
                type(workspace_id) is not int
                or workspace_id <= 0
            ):
                raise ValidationError(
                    _("A valid project is required.")
                )

            workspace = self.env[
                "project.workspace"
            ].browse(workspace_id).exists()

            if not workspace:
                raise ValidationError(
                    _("The requested project is unavailable.")
                )

            workspace._check_project_manager_authority()
            workspace._check_task_project_open()

            name = values.get("name")

            if not isinstance(name, str) or not name.strip():
                raise ValidationError(
                    _("A task tag name is required.")
                )

            values["name"] = name.strip()
            prepared.append(values)

        clean_context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }

        return super(
            ProjectTaskTag,
            self.with_context(clean_context),
        ).create(prepared)

    def write(self, vals):
        self.check_access("write")

        self.env[
            "project.security.guard"
        ]._acquire()

        if set(vals) - {"name", "color"}:
            raise AccessError(
                _("Task tag ownership cannot be changed.")
            )

        values = dict(vals)

        if "name" in values:
            name = values["name"]

            if not isinstance(name, str) or not name.strip():
                raise ValidationError(
                    _("A task tag name is required.")
                )

            values["name"] = name.strip()

        for tag in self:
            tag.workspace_id._check_project_manager_authority()
            tag.workspace_id._check_task_project_open()

        return super().write(values)


    
    @api.depends(
        "workspace_id",
        "workspace_id.state",
        "workspace_id.active",
        "workspace_id.member_ids.state",
        "workspace_id.member_ids.role",
        "workspace_id.member_ids.user_id",
        "workspace_id.company_id.collaboration_enabled",
    )
    @api.depends_context("uid", "company")
    def _compute_can_manage_tag(self):
        for tag in self:
            tag.can_manage_tag = False

            if not tag.workspace_id:
                continue

            try:
                tag.workspace_id._check_project_manager_authority()
                tag.workspace_id._check_task_project_open()

            except (AccessError, ValidationError):
                continue

            tag.can_manage_tag = True


    def unlink(self):
        raise AccessError(
            _("Project task tags cannot be deleted.")
        )
