
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from psycopg2 import IntegrityError

from .common import CollaborationTestCommon


@tagged("post_install", "-at_install", "pc_security")
class TestCompanyConfiguration(
    CollaborationTestCommon
):

    def test_01_authorized_configuration_read(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assertEqual(
            company._get_collaboration_settings(),
            {
                "collaboration_enabled": True,
                "workspace_max_task_depth": 5,
            },
        )

    def test_02_authorized_configuration_write(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        original_name = self.company_a.name
        original_currency = self.company_a.currency_id.id

        result = company._update_collaboration_settings(
            enabled=False,
            max_depth=8,
        )

        self.assertTrue(result)

        self.assertEqual(
            company._get_collaboration_settings(),
            {
                "collaboration_enabled": False,
                "workspace_max_task_depth": 8,
            },
        )

        self.assertEqual(
            self.company_a.name,
            original_name,
        )

        self.assertEqual(
            self.company_a.currency_id.id,
            original_currency,
        )

        self.assertEqual(
            self.company_b.workspace_max_task_depth,
            6,
        )

    def test_03_cross_company_read_denied(self):
        company = self.as_user(
            self.company_b,
            self.admin_a,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_04_cross_company_write_denied(self):
        company = self.as_user(
            self.company_b,
            self.admin_a,
        )

        self.assert_denied(
            lambda: company._update_collaboration_settings(
                enabled=False,
                max_depth=20,
            )
        )

        self.assertTrue(
            self.company_b.collaboration_enabled
        )

        self.assertEqual(
            self.company_b.workspace_max_task_depth,
            6,
        )

    def test_05_unassigned_admin_denied(self):
        company = self.as_user(
            self.company_a,
            self.unassigned_admin,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

        self.assert_denied(
            lambda: company._update_collaboration_settings(
                enabled=True,
                max_depth=9,
            )
        )

    def test_06_non_admin_roles_denied(self):
        for user in (
            self.manager,
            self.member,
            self.client,
            self.internal_user,
        ):
            with self.subTest(user=user.login):
                company = self.as_user(
                    self.company_a,
                    user,
                )

                self.assert_denied(
                    company._get_collaboration_settings
                )

                self.assert_denied(
                    lambda: company
                    ._update_collaboration_settings(
                        enabled=True,
                        max_depth=9,
                    )
                )

    def test_07_company_must_be_selected(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
            self.company_b,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_08_owner_global_configuration_access(self):
        company = self.as_user(
            self.company_b,
            self.owner,
            self.company_a,
        )

        result = company._update_collaboration_settings(
            enabled=True,
            max_depth=10,
        )

        self.assertTrue(result)

        self.assertEqual(
            self.company_b.workspace_max_task_depth,
            10,
        )

    def test_09_direct_protected_field_read_denied(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        for field_name in (
            "collaboration_enabled",
            "workspace_max_task_depth",
        ):
            with self.subTest(field=field_name):
                self.assert_denied(
                    lambda: company.read([field_name])
                )

    def test_10_direct_protected_field_write_denied(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            lambda: company.write({
                "workspace_max_task_depth": 30,
            })
        )

        self.assert_denied(
            lambda: company.write({
                "collaboration_enabled": False,
            })
        )

    def test_11_native_company_write_denied(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            lambda: company.write({
                "name": "Unauthorized Company Rename",
            })
        )

    def test_12_invalid_configuration_values(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        invalid_depths = [
            0,
            -1,
            True,
            1.5,
            "7",
            None,
        ]

        for depth in invalid_depths:
            with self.subTest(depth=depth):
                self.assert_rejected(
                    ValidationError,
                    lambda: company
                    ._update_collaboration_settings(
                        enabled=True,
                        max_depth=depth,
                    ),
                )

        for enabled in (1, "True", None):
            with self.subTest(enabled=enabled):
                self.assert_rejected(
                    ValidationError,
                    lambda: company
                    ._update_collaboration_settings(
                        enabled=enabled,
                        max_depth=5,
                    ),
                )

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            5,
        )

    def test_13_database_depth_constraint(self):
        def invalid_database_update():
            self.env.cr.execute(
                """
                UPDATE res_company
                   SET workspace_max_task_depth = %s
                 WHERE id = %s
                """,
                (0, self.company_a.id),
            )

        self.assert_rejected(
            IntegrityError,
            invalid_database_update,
        )

        self.company_a.invalidate_recordset([
            "workspace_max_task_depth",
        ])

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            5,
        )

    def test_14_revoked_assignment_loses_authority(self):
        assignment = self.as_user(
            self.assignment_a,
            self.owner,
        )

        assignment.write({
            "active": False,
        })

        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

        self.assert_denied(
            lambda: company._update_collaboration_settings(
                enabled=True,
                max_depth=15,
            )
        )

        assignment.write({
            "active": True,
        })

        self.assertTrue(
            company._check_collaboration_admin()
        )

    def test_15_removed_role_loses_authority(self):
        self.admin_a.write({
            "group_ids": [
                Command.set([
                    self.env.ref(
                        "base.group_user"
                    ).id
                ])
            ],
        })

        self.assertTrue(
            self.assignment_a.active
        )

        self.assertFalse(
            self.admin_a.has_group(
                "project_collaboration."
                "group_collaboration_company_admin"
            )
        )

        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_16_removed_company_loses_authority(self):
        self.admin_a.write({
            "company_id": self.company_b.id,
            "company_ids": [
                Command.set([
                    self.company_b.id
                ])
            ],
        })

        company = self.as_user(
            self.company_a,
            self.admin_a,
            self.company_b,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_17_inactive_account_loses_authority(self):
        self.admin_a.write({
            "active": False,
        })

        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_18_forged_company_context_denied(self):
        company = self.as_user(
            self.company_b,
            self.admin_b,
        ).with_context(
            allowed_company_ids=[
                self.company_b.id,
                self.company_a.id,
            ]
        )

        self.assert_denied(
            company._get_collaboration_settings
        )

    def test_19_configurable_company_discovery(self):
        cases = [
            (
                self.admin_a,
                self.company_a | self.company_b,
                [self.company_a.id],
            ),
            (
                self.admin_b,
                self.company_b,
                [self.company_b.id],
            ),
            (
                self.admin_a,
                self.company_b,
                [],
            ),
            (
                self.unassigned_admin,
                self.company_a,
                [],
            ),
            (
                self.member,
                self.company_a,
                [],
            ),
            (
                self.client,
                self.company_a,
                [],
            ),
        ]

        for user, companies, expected in cases:
            with self.subTest(user=user.login,
                              companies=companies.ids):
                model = self.as_user(
                    self.Companies,
                    user,
                    companies,
                )

                self.assertEqual(
                    model._get_configurable_companies().ids,
                    expected,
                )
