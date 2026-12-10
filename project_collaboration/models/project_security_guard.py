
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProjectSecurityGuard(models.Model):
    _name = "project.security.guard"
    _description = "Project Collaboration Security Guard"

    name = fields.Char(
        required=True,
        readonly=True,
    )

    epoch = fields.Integer(
        default=0,
        required=True,
        readonly=True,
    )

    @api.model
    def _acquire(self, required=True):
        guard = self.env.ref(
            "project_collaboration.security_guard",
            raise_if_not_found=False,
        )

        if not guard:
            if required:
                raise UserError(
                    _("Project security initialization "
                      "is incomplete.")
                )

            return False

        self.env.cr.execute(
            """
            UPDATE project_security_guard
                SET epoch = CASE
                    WHEN epoch >= 2000000000 THEN 0
                    ELSE epoch + 1
                END
            WHERE id = %s
            """,
            (guard.id,),
        )

        if self.env.cr.rowcount != 1:
            raise UserError(
                _("The project security guard "
                  "is unavailable.")
            )

        guard.invalidate_recordset(
            ["epoch"],
            flush=False,
        )

        return True
