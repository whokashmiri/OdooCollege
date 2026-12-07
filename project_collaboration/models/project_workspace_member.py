from  odoo import fields, models


class ProjectWorkSpaceMember(models.Model):
    _name= "project.workspace.member"
    _description =  "Project Workspace Membership"
    _rec_name = "user_id"
    _order = "workspace_id , user_id"
    _check_company_auto = True

    workspace_id = fields.Many2one(
        comodel_name="project.workspace",
        string="Project",
        required=True,
        index=True,
        ondelete="restrict",
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        related='workspace_id.company_id',
        string="Company",
        store=True,
        readonly=True,
        index=True,
    )
    user_id= fields.Many2one(
        comodel_name="res.users",
        string="Member",
        required=True,
        index= True,
        ondelete="restrict",
        check_company=True,
    )

    role = fields.Selection(
        selection=[
            ("manager", "Project Manager"),
            ("member","Project Member"),
            ("client", "Read-only Client"),
        ],
        string="Project Role",
        required=True,
        default= "member",
    )

    state = fields.Selection(
        selection=[
            ("invited","Invited"),
            ("active", "Active"),
            ("suspended" , "Suspended"),
            ("removed", "Removed"),
        ],
        string="Membership Status",
        required=True,
        default= "invited",
        index = True,
    )

    _unique_workspace_user = models.Constraint(
        "UNIQUE(workspace_id, user_id)",
        "This user already has a membership"
        "for the selected project.",
    )