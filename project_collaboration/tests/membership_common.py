
from odoo import Command


class MembershipFixtureMixin:

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Company = cls.env["res.company"]
        cls.Users = cls.env["res.users"]
        cls.Workspace = cls.env["project.workspace"]
        cls.Registration = cls.env[
            "project.workspace.registration"
        ]
        cls.Membership = cls.env[
            "project.workspace.member"
        ]
        cls.Audit = cls.env[
            "project.workspace.audit"
        ]
        cls.Wizard = cls.env[
            "project.membership.management.wizard"
        ]

        cls.company_a = cls.Company.create({
            "name": "PC4 Automated Company A",
            "collaboration_enabled": True,
        })

        cls.company_b = cls.Company.create({
            "name": "PC4 Automated Company B",
            "collaboration_enabled": True,
        })

        cls.owner = cls._make_user(
            "owner",
            "platform_owner",
            cls.company_a | cls.company_b,
        )

        cls.admin = cls._make_user(
            "admin",
            "company_admin",
            cls.company_a | cls.company_b,
        )

        cls.manager = cls._make_user(
            "manager",
            "project_manager",
            cls.company_a,
        )

        cls.second_manager = cls._make_user(
            "manager2",
            "project_manager",
            cls.company_a,
        )

        cls.member = cls._make_user(
            "member",
            "project_member",
            cls.company_a | cls.company_b,
        )

        cls.outsider = cls._make_user(
            "outsider",
            "project_member",
            cls.company_a,
        )

        cls.foreign_user = cls._make_user(
            "foreign",
            "project_member",
            cls.company_b,
        )

        cls.client = cls._make_user(
            "client",
            "client",
            cls.company_a,
        )

        Assignment = cls.env[
            "project.workspace.company.admin"
        ]

        cls.assignment = cls._as_user(
            Assignment,
            cls.owner,
        ).create({
            "company_id": cls.company_a.id,
            "user_id": cls.admin.id,
        })

        registrations = cls._as_user(
            cls.Registration,
            cls.admin,
        )

        cls.registration_a = registrations.create({
            "name": "PC4 Automated Project A",
            "company_id": cls.company_a.id,
            "manager_id": cls.manager.id,
        })

        cls.registration_b = registrations.create({
            "name": "PC4 Automated Project B",
            "company_id": cls.company_a.id,
            "manager_id": cls.second_manager.id,
        })

        cls.project_a = cls.Workspace.search([
            (
                "registration_id",
                "=",
                cls.registration_a.id,
            ),
        ], limit=1)

        cls.project_b = cls.Workspace.search([
            (
                "registration_id",
                "=",
                cls.registration_b.id,
            ),
        ], limit=1)

        cls.secret = "PC4-PROTECTED-CONTENT-84921"

        manager_project = cls._as_user(
            cls.project_a,
            cls.manager,
        )

        manager_project.write({
            "description": cls.secret,
        })

        manager_project.action_invite_member(
            cls.member.id,
            "member",
            "Automated fixture invitation",
        )

        manager_project.action_activate_member(
            cls.member.id,
            "Automated fixture activation",
        )

        cls.membership = cls.Membership.search([
            ("workspace_id", "=", cls.project_a.id),
            ("user_id", "=", cls.member.id),
        ], limit=1)

        cls.primary_membership = cls.Membership.search([
            ("workspace_id", "=", cls.project_a.id),
            ("user_id", "=", cls.manager.id),
        ], limit=1)

    @classmethod
    def _make_user(cls, suffix, role, companies):
        return cls.Users.with_context(
            no_reset_password=True,
        ).create({
            "name": f"PC4 Test {suffix}",
            "login": (
                f"pc4_{cls.__name__.lower()}_{suffix}"
            ),
            "password": "pc4-test-password",
            "company_id": companies[0].id,
            "company_ids": [
                Command.set(companies.ids),
            ],
            "group_ids": [
                Command.set([
                    cls.env.ref("base.group_user").id,
                    cls.env.ref(
                        "project_collaboration."
                        "group_collaboration_" + role
                    ).id,
                ]),
            ],
        })

    @staticmethod
    def _as_user(records, user, companies=None):
        if companies is None:
            companies = user.company_ids

        result = records.with_user(user).with_context(
            allowed_company_ids=companies.ids,
        )

        assert not result.env.su
        assert result.env.uid == user.id

        return result
