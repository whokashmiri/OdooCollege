from odoo import api, fields, models
from odoo.exceptions import (
    AccessError,
    MissingError,
    ValidationError,
)


class ProjectTaskCommunicationSecurity(models.Model):

    _inherit = "project.task.item"

    pc_can_read_task_chatter = fields.Boolean(
        string="Can Read Task Chatter",
        compute="_compute_pc_chatter_capabilities",
        compute_sudo=False,
        store=False,
    )

    pc_can_post_task_chatter = fields.Boolean(
        string="Can Post Task Chatter",
        compute="_compute_pc_chatter_capabilities",
        compute_sudo=False,
        store=False,
    )

    @api.depends(
        "state",
        "workspace_id",
        "workspace_id.state",
        "workspace_id.active",
        "workspace_id.company_id",
        "workspace_id.company_id.collaboration_enabled",
        "workspace_id.member_ids.state",
        "workspace_id.member_ids.role",
        "workspace_id.member_ids.user_id",
        "parent_task_id",
        "parent_task_id.state",
    )
    @api.depends_context(
        "uid",
        "company",
    )
    def _compute_pc_chatter_capabilities(self):

        for task in self:

            task.pc_can_read_task_chatter = False
            task.pc_can_post_task_chatter = False

            if (
                type(task.id) is not int
                or task.id <= 0
            ):
                continue

            capabilities = (
                task._pc_task_chatter_capabilities()
            )

            task.pc_can_read_task_chatter = (
                capabilities["read"]
            )

            task.pc_can_post_task_chatter = (
                capabilities["post"]
            )

    def _pc_task_chatter_capabilities(self):

        self.ensure_one()

        capabilities = {
            "read": False,
            "post": False,
        }

        try:

            self._pc_check_task_communication_access(
                posting=False,
            )

        except AccessError:

            return capabilities

        capabilities["read"] = True

        try:

            self._pc_check_task_communication_access(
                posting=True,
            )

        except AccessError:

            return capabilities

        capabilities["post"] = True

        return capabilities

    def _pc_require_task_communication_access(
        self,
        *,
        posting=False,
    ):

        error = self.env._(
            "You are not authorized to access "
            "this task discussion."
        )

        if len(self) != 1:
            raise AccessError(error)

        task = self.sudo(False)

        if posting:

            task.env[
                "project.security.guard"
            ]._acquire()

        return task._pc_check_task_communication_access(
            posting=posting,
        )

    def _pc_check_task_communication_access(
        self,
        *,
        posting=False,
    ):

        error = self.env._(
            "You are not authorized to access "
            "this task discussion."
        )

        if len(self) != 1:
            raise AccessError(error)

        task = self.sudo(False)

        target = task.sudo().exists()

        if not target:
            raise AccessError(error)

        security = task.env[
            "project.communication.security"
        ].sudo(False)

        try:

            security._require_access(
                target.workspace_id,
                posting=posting,
            )

            task.check_access("read")

            if posting:

                task.workspace_id._check_task_project_open()

                task._check_open_ancestors()

                if task.state in (
                    "completed",
                    "cancelled",
                ):

                    raise AccessError(error)

        except (
            AccessError,
            MissingError,
            ValidationError,
        ):

            raise AccessError(error) from None

        return True