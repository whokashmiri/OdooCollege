
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase


class CollaborationTestCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Companies = cls.env["res.company"]
        cls.Users = cls.env["res.users"]

        cls.Assignment = cls.env[
            "project.workspace.company.admin"
        ]

        cls.ConfigWizard = cls.env[
            "project.company.config.wizard"
        ]

        cls.AccessWizard = cls.env[
            "project.my.access.wizard"
        ]

        # Independent test companies
        cls.company_a = cls.Companies.create({
            "name": "PC Automated Test Company A",
            "collaboration_enabled": True,
            "workspace_max_task_depth": 5,
        })

        cls.company_b = cls.Companies.create({
            "name": "PC Automated Test Company B",
            "collaboration_enabled": True,
            "workspace_max_task_depth": 6,
        })

        # Platform Owner
        cls.owner = cls._create_test_user(
            login="pc_auto_owner",
            name="Automated Platform Owner",
            group="group_collaboration_platform_owner",
            companies=cls.company_a | cls.company_b,
            default_company=cls.company_a,
        )

        # Company Administrator A
        cls.admin_a = cls._create_test_user(
            login="pc_auto_admin_a",
            name="Automated Company Admin A",
            group="group_collaboration_company_admin",
            companies=cls.company_a | cls.company_b,
            default_company=cls.company_a,
        )

        # Company Administrator B
        cls.admin_b = cls._create_test_user(
            login="pc_auto_admin_b",
            name="Automated Company Admin B",
            group="group_collaboration_company_admin",
            companies=cls.company_b,
            default_company=cls.company_b,
        )

        # Administrator role, but no assignment
        cls.unassigned_admin = cls._create_test_user(
            login="pc_auto_unassigned_admin",
            name="Automated Unassigned Administrator",
            group="group_collaboration_company_admin",
            companies=cls.company_a,
            default_company=cls.company_a,
        )

        # Project Manager
        cls.manager = cls._create_test_user(
            login="pc_auto_manager",
            name="Automated Project Manager",
            group="group_collaboration_project_manager",
            companies=cls.company_a,
            default_company=cls.company_a,
        )

        # Project Member
        cls.member = cls._create_test_user(
            login="pc_auto_member",
            name="Automated Project Member",
            group="group_collaboration_project_member",
            companies=cls.company_a,
            default_company=cls.company_a,
        )

        # Read-only Client
        cls.client = cls._create_test_user(
            login="pc_auto_client",
            name="Automated Read-only Client",
            group="group_collaboration_client",
            companies=cls.company_a,
            default_company=cls.company_a,
        )

        # Ordinary internal user
        cls.internal_user = cls._create_test_user(
            login="pc_auto_internal",
            name="Automated Internal User",
            group=None,
            companies=cls.company_a,
            default_company=cls.company_a,
        )

        # Create assignments using the actual owner role.
        assignment_as_owner = cls.Assignment.with_user(
            cls.owner
        ).with_context(
            allowed_company_ids=[
                cls.company_a.id,
                cls.company_b.id,
            ]
        )

        cls.assignment_a = assignment_as_owner.create({
            "company_id": cls.company_a.id,
            "user_id": cls.admin_a.id,
            "active": True,
        })

        cls.assignment_b = assignment_as_owner.create({
            "company_id": cls.company_b.id,
            "user_id": cls.admin_b.id,
            "active": True,
        })

    @classmethod
    def _create_test_user(
        cls,
        login,
        name,
        group,
        companies,
        default_company,
    ):
        group_ids = [
            cls.env.ref("base.group_user").id
        ]

        if group:
            group_ids.append(
                cls.env.ref(
                    "project_collaboration." + group
                ).id
            )

        return cls.Users.with_context(
            no_reset_password=True
        ).create({
            "name": name,
            "login": login,
            "active": True,
            "company_id": default_company.id,
            "company_ids": [
                Command.set(companies.ids)
            ],
            "group_ids": [
                Command.set(group_ids)
            ],
        })

    def as_user(self, records, user, companies=None):
        if companies is None:
            companies = user.company_ids

        result = records.with_user(user).with_context(
            allowed_company_ids=companies.ids,
        )

        self.assertFalse(
            result.env.su,
            "Security tests must not use superuser mode.",
        )

        self.assertEqual(
            result.env.uid,
            user.id,
        )

        return result

    def assert_denied(self, operation):
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                operation()

    
    def assert_rejected(self, error_type, operation):
        if isinstance(error_type, tuple):
            try:
                with self.env.cr.savepoint():
                    operation()

                    self.fail(
                        "Expected one of the following exceptions: "
                        + ", ".join(
                            error.__name__
                            for error in error_type
                        )
                    )

            except error_type:
                return

        else:
            with self.assertRaises(error_type):
                with self.env.cr.savepoint():
                    operation()

