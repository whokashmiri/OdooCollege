from odoo import models
from odoo.exceptions import AccessError, MissingError, ValidationError


class ProjectTaskCommunicationSecurity(models.Model):
    _inherit = "project.task.item"

    def _pc_require_task_communication_access(self, *, posting=False):
        """Private server-side guard for future task messaging operations."""
        error = self.env._(
            "You are not authorized to access this task discussion."
        )

        if len(self) != 1:
            raise AccessError(error)

        # Keep the actual caller even if a trusted native helper used sudo().
        task = self.sudo(False)

        # A future mutating operation must call this in the same transaction.
        # Reuse the existing lock used by task writes and membership changes.
        if posting:
            task.env["project.security.guard"]._acquire()

        # sudo is used only to classify the target / find its owning project.
        # It never authorizes the caller or returns protected task content.
        target = task.sudo().exists()
        if not target:
            raise AccessError(error)

        security = task.env["project.communication.security"].sudo(False)

        try:
            security._require_access(
                target.workspace_id,
                posting=posting,
            )
            task.check_access("read")

            if posting:
                task.workspace_id._check_task_project_open()
                task._check_open_ancestors()
                if task.state in ("completed", "cancelled"):
                    raise AccessError(error)

        except (AccessError, MissingError, ValidationError):
            raise AccessError(error) from None

        return True
