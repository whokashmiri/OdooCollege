
from odoo import Command
from odoo.tests import Form, tagged

from .common import CollaborationTestCommon


@tagged("post_install", "-at_install", "pc_security")
class TestWizardSecurity(CollaborationTestCommon):

    def test_01_configuration_defaults(self):
        wizard_model = self.as_user(
            self.ConfigWizard,
            self.admin_a,
        )

        defaults = wizard_model.default_get([
            "available_company_ids",
            "company_id",
            "collaboration_enabled",
            "workspace_max_task_depth",
        ])

        self.assertEqual(
            defaults["company_id"],
            self.company_a.id,
        )

        self.assertEqual(
            defaults["collaboration_enabled"],
            True,
        )

        self.assertEqual(
            defaults["workspace_max_task_depth"],
            5,
        )

        wizard = wizard_model.new(defaults)

        self.assertEqual(
            wizard.available_company_ids.ids,
            [self.company_a.id],
        )

    def test_02_defaults_load_current_database_value(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        company._update_collaboration_settings(
            enabled=True,
            max_depth=7,
        )

        wizard_model = self.as_user(
            self.ConfigWizard,
            self.admin_a,
        )

        defaults = wizard_model.default_get([
            "available_company_ids",
            "company_id",
            "collaboration_enabled",
            "workspace_max_task_depth",
        ])

        self.assertEqual(
            defaults["workspace_max_task_depth"],
            7,
        )

    def test_03_empty_company_selection(self):
        wizard_model = self.as_user(
            self.ConfigWizard,
            self.admin_a,
            self.company_b,
        )

        defaults = wizard_model.default_get([
            "available_company_ids",
            "company_id",
            "collaboration_enabled",
            "workspace_max_task_depth",
        ])

        wizard = wizard_model.new(defaults)

        self.assertFalse(
            wizard.company_id
        )

        self.assertFalse(
            wizard.available_company_ids
        )

    def test_04_configuration_form_onchange(self):
        wizard_model = self.as_user(
            self.ConfigWizard,
            self.owner,
        )

        company_a = self.as_user(
            self.company_a,
            self.owner,
        )

        company_b = self.as_user(
            self.company_b,
            self.owner,
        )

        form = Form(
            wizard_model,
            view=(
                "project_collaboration."
                "view_company_config_wizard_form"
            ),
        )

        form.company_id = company_a

        self.assertEqual(
            form.workspace_max_task_depth,
            5,
        )

        form.company_id = company_b

        self.assertEqual(
            form.workspace_max_task_depth,
            6,
        )

    def test_05_authorized_wizard_save(self):
        wizard_model = self.as_user(
            self.ConfigWizard,
            self.admin_a,
        )

        wizard = wizard_model.create({
            "company_id": self.company_a.id,
            "collaboration_enabled": True,
            "workspace_max_task_depth": 9,
        })

        result = wizard.action_save_configuration()

        self.assertEqual(
            result["type"],
            "ir.actions.act_window_close",
        )

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            9,
        )

    def test_06_manipulated_dropdown_cannot_grant_access(self):
        wizard_model = self.as_user(
            self.ConfigWizard,
            self.admin_a,
        )

        wizard = wizard_model.create({
            "company_id": self.company_b.id,
            "available_company_ids": [
                Command.set([
                    self.company_a.id,
                    self.company_b.id,
                ])
            ],
            "collaboration_enabled": False,
            "workspace_max_task_depth": 20,
        })

        self.assert_denied(
            wizard.action_save_configuration
        )

        self.assertEqual(
            self.company_b.workspace_max_task_depth,
            6,
        )

    def test_07_wizard_ownership_enforced(self):
        wizard_as_owner = self.as_user(
            self.ConfigWizard,
            self.owner,
        ).create({
            "company_id": self.company_a.id,
            "collaboration_enabled": True,
            "workspace_max_task_depth": 10,
        })

        foreign_wizard = self.as_user(
            wizard_as_owner,
            self.admin_a,
        )

        self.assert_denied(
            lambda: foreign_wizard.read([
                "company_id",
                "workspace_max_task_depth",
            ])
        )

        self.assert_denied(
            lambda: foreign_wizard.write({
                "workspace_max_task_depth": 15,
            })
        )

        self.assert_denied(
            foreign_wizard.action_save_configuration
        )

        self.assert_denied(
            foreign_wizard.unlink
        )

    def test_08_revocation_after_wizard_creation(self):
        wizard = self.as_user(
            self.ConfigWizard,
            self.admin_a,
        ).create({
            "company_id": self.company_a.id,
            "collaboration_enabled": True,
            "workspace_max_task_depth": 12,
        })

        assignment = self.as_user(
            self.assignment_a,
            self.owner,
        )

        assignment.write({
            "active": False,
        })

        self.assert_denied(
            wizard.action_save_configuration
        )

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            5,
        )

    def test_09_non_admin_cannot_create_config_wizard(self):
        for user in (
            self.manager,
            self.member,
            self.client,
            self.internal_user,
        ):
            with self.subTest(user=user.login):
                wizard_model = self.as_user(
                    self.ConfigWizard,
                    user,
                )

                self.assert_denied(
                    lambda: wizard_model.create({
                        "company_id": self.company_a.id,
                        "collaboration_enabled": True,
                        "workspace_max_task_depth": 5,
                    })
                )

    def test_10_personal_access_overview_defaults(self):
        overview_model = self.as_user(
            self.AccessWizard,
            self.admin_a,
        )

        defaults = overview_model.default_get([
            "user_name",
            "login",
            "role_summary",
            "default_company_id",
            "allowed_company_ids",
            "selected_company_ids",
            "configurable_company_ids",
        ])

        overview = overview_model.new(defaults)

        self.assertEqual(
            overview.login,
            self.admin_a.login,
        )

        self.assertEqual(
            overview.user_name,
            self.admin_a.name,
        )

        self.assertEqual(
            overview.default_company_id.id,
            self.company_a.id,
        )

        self.assertEqual(
            set(overview.allowed_company_ids.ids),
            {
                self.company_a.id,
                self.company_b.id,
            },
        )

        self.assertEqual(
            overview.configurable_company_ids.ids,
            [self.company_a.id],
        )

        self.assertIn(
            "Company Administrator",
            overview.role_summary,
        )

        self.assertNotIn(
            "Platform Owner",
            overview.role_summary,
        )

    def test_11_member_and_client_can_view_own_access(self):
        for user in (self.member, self.client):
            with self.subTest(user=user.login):
                overview_model = self.as_user(
                    self.AccessWizard,
                    user,
                )

                defaults = overview_model.default_get([
                    "login",
                    "configurable_company_ids",
                ])

                overview = overview_model.new(defaults)

                self.assertEqual(
                    overview.login,
                    user.login,
                )

                self.assertFalse(
                    overview.configurable_company_ids
                )

    def test_12_internal_user_cannot_open_access_overview(self):
        overview_model = self.as_user(
            self.AccessWizard,
            self.internal_user,
        )

        self.assert_denied(
            lambda: overview_model.default_get([
                "user_name",
                "role_summary",
            ])
        )

        self.assert_denied(
            lambda: overview_model.create({})
        )

    def test_13_other_users_overview_is_private(self):
        owner_overview = self.as_user(
            self.AccessWizard,
            self.owner,
        ).create({})

        foreign_overview = self.as_user(
            owner_overview,
            self.admin_a,
        )

        self.assert_denied(
            lambda: foreign_overview.read([
                "user_name",
                "role_summary",
            ])
        )

    def test_14_access_overview_cannot_be_modified(self):
        overview = self.as_user(
            self.AccessWizard,
            self.admin_a,
        ).create({})

        self.assert_denied(
            lambda: overview.write({
                "role_summary": "Platform Owner",
            })
        )

        self.assert_denied(
            overview.unlink
        )

    def test_15_owner_assignment_navigation(self):
        company = self.as_user(
            self.company_a,
            self.owner,
        )

        action = company.action_view_collaboration_administrators()

        self.assertEqual(
            action["res_model"],
            "project.workspace.company.admin",
        )

        self.assertEqual(
            action["domain"],
            [
                ("company_id", "=", self.company_a.id)
            ],
        )

        self.assertEqual(
            action["context"]["default_company_id"],
            self.company_a.id,
        )

    def test_16_admin_cannot_invoke_owner_navigation(self):
        company = self.as_user(
            self.company_a,
            self.admin_a,
        )

        self.assert_denied(
            company.action_view_collaboration_administrators
        )
