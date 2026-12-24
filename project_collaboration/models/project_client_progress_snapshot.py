from odoo import fields, models


class ProjectClientProgressSnapshot(models.Model):

    _name = "project.client.progress.snapshot"

    _description = "Private Client Progress Publication"

    _rec_name = "project_name"

    _order = "published_at desc, id desc"

    membership_id = fields.Many2one(
        comodel_name="project.workspace.member",
        string="Client Membership",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        copy=False,
    )

    project_name = fields.Char(
        string="Published Project Name",
        required=True,
        readonly=True,
        copy=False,
    )

    progress = fields.Float(
        string="Published Progress (%)",
        required=True,
        readonly=True,
        digits=(5, 2),
        copy=False,
    )

    published_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Published By",
        required=True,
        readonly=True,
        ondelete="restrict",
        copy=False,
    )

    published_at = fields.Datetime(
        string="Published At",
        required=True,
        readonly=True,
        index=True,
        copy=False,
    )

    revoked_at = fields.Datetime(
        string="Revoked At",
        readonly=True,
        index=True,
        copy=False,
    )

    _unique_membership = models.Constraint(
        "UNIQUE(membership_id)",
        "Only one current client publication "
        "is permitted per membership.",
    )

    _valid_progress = models.Constraint(
        "CHECK(progress >= 0 AND progress <= 100)",
        "Published progress must be between "
        "0 and 100 percent.",
    )