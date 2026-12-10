
from odoo import Command
from odoo.exceptions import (
    AccessError,
    UserError,
    ValidationError,
)
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_membership")
class TestMembershipSecurity(
    MembershipFixtureMixin,
    TransactionCase,
):

    def _manager_project(self):
        return self._as_user(
            self.project_a,
            self.manager,
        )

    def _admin_project(self):
        return self._as_user(
            self.project_a,
            self.admin,
        )

    def _member_project(self):
        return self._as_user(
            self.project_a,
            self.member,
        )

    def _expect_error(self, exception, operation):
        with self.assertRaises(exception):
            with self.env.cr.savepoint():
                operation()

    def test_01_active_member_access(self):
        result = self._member_project().read([
            "description",
        ])

        self.assertEqual(
            result[0]["description"],
            self.secret,
        )

    def test_02_same_company_outsider_denied(self):
        project = self._as_user(
            self.project_a,
            self.outsider,
        )

        self._expect_error(
            AccessError,
            lambda: project.read(["description"]),
        )

        records = self._as_user(
            self.Workspace,
            self.outsider,
        ).search([
            ("id", "=", self.project_a.id),
        ])

        self.assertFalse(records)

    def test_03_foreign_company_denied(self):
        project = self._as_user(
            self.project_a,
            self.foreign_user,
        )

        self._expect_error(
            AccessError,
            lambda: project.read(["description"]),
        )

    def test_04_invitation_does_not_grant_access(self):
        self._manager_project().action_invite_member(
            self.outsider.id,
            "member",
            "Invitation test",
        )

        project = self._as_user(
            self.project_a,
            self.outsider,
        )

        self._expect_error(
            AccessError,
            lambda: project.read(["description"]),
        )

    def test_05_suspension_and_reactivation(self):
        manager_project = self._manager_project()

        manager_project.action_suspend_member(
            self.member.id,
            "Suspension test",
        )

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self._expect_error(
            AccessError,
            lambda: self._member_project().read([
                "description",
            ]),
        )

        manager_project.action_activate_member(
            self.member.id,
            "Explicit reactivation test",
        )

        self.assertEqual(
            self._member_project().description,
            self.secret,
        )

    def test_06_removal_preserves_history(self):
        self._manager_project().action_remove_member(
            self.member.id,
            "Removal test",
        )

        self.assertTrue(self.membership.exists())

        self.assertEqual(
            self.membership.state,
            "removed",
        )

        self.assertTrue(self.membership.removed_at)

        self.assertTrue(
            self.Audit.search_count([
                ("membership_id", "=", self.membership.id),
                ("event", "=", "removed"),
            ])
        )

        self._expect_error(
            AccessError,
            lambda: self._member_project().read([
                "description",
            ]),
        )

    def test_07_manager_cross_project_denied(self):
        foreign_project = self._as_user(
            self.project_b,
            self.manager,
        )

        self._expect_error(
            AccessError,
            lambda: foreign_project.action_invite_member(
                self.outsider.id,
                "member",
                "Unauthorized cross-project invitation",
            ),
        )

    def test_08_administrator_metadata_separation(self):
        project = self._admin_project()

        self._expect_error(
            AccessError,
            lambda: project.read(["description"]),
        )

        project.action_invite_member(
            self.outsider.id,
            "member",
            "Administrative invitation",
        )

        self._expect_error(
            AccessError,
            lambda: project.read(["description"]),
        )

    def test_09_owner_global_exception(self):
        project = self._as_user(
            self.project_a,
            self.owner,
            self.company_b,
        )

        self.assertEqual(
            project.read(["description"])[0]["description"],
            self.secret,
        )

    def test_10_direct_membership_mutation_denied(self):
        for user in (
            self.owner,
            self.admin,
            self.manager,
            self.member,
        ):
            with self.subTest(user=user.login):
                membership = self._as_user(
                    self.membership,
                    user,
                )

                self._expect_error(
                    AccessError,
                    lambda: membership.write({
                        "role": "manager",
                    }),
                )

                self._expect_error(
                    AccessError,
                    membership.unlink,
                )

                model = self._as_user(
                    self.Membership,
                    user,
                )

                self._expect_error(
                    AccessError,
                    lambda: model.create({
                        "workspace_id": self.project_a.id,
                        "user_id": self.outsider.id,
                        "role": "member",
                        "state": "active",
                    }),
                )

    def test_11_account_revocation_is_persistent(self):
        self.member.write({
            "active": False,
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self.member.write({
            "active": True,
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self._expect_error(
            AccessError,
            lambda: self._member_project().read([
                "description",
            ]),
        )

    def test_12_company_revocation_is_persistent(self):
        self.member.write({
            "company_id": self.company_b.id,
            "company_ids": [
                Command.set([self.company_b.id]),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self.member.write({
            "company_ids": [
                Command.link(self.company_a.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self._expect_error(
            AccessError,
            lambda: self._member_project().read([
                "description",
            ]),
        )

    def test_13_group_revocation_is_persistent(self):
        group = self.env.ref(
            "project_collaboration."
            "group_collaboration_project_member"
        )

        self.member.write({
            "group_ids": [
                Command.unlink(group.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self.member.write({
            "group_ids": [
                Command.link(group.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

    def test_14_inverse_group_revocation(self):
        group = self.env.ref(
            "project_collaboration."
            "group_collaboration_project_member"
        )

        group.write({
            "user_ids": [
                Command.unlink(self.member.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        group.write({
            "user_ids": [
                Command.link(self.member.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

    def test_15_primary_manager_recovery(self):
        self.manager.write({
            "active": False,
        })

        self.assertEqual(
            self.primary_membership.state,
            "suspended",
        )

        self.assertTrue(
            self.project_a.manager_recovery_required
        )

        owner_project = self._as_user(
            self.project_a,
            self.owner,
        )

        self._expect_error(
            ValidationError,
            owner_project.action_plan,
        )

        self.manager.write({
            "active": True,
        })

        self._admin_project().action_activate_member(
            self.manager.id,
            "Explicit manager recovery",
        )

        self.assertFalse(
            self.project_a.manager_recovery_required
        )

        owner_project.action_plan()

        self.assertEqual(
            self.project_a.state,
            "planning",
        )

    def test_16_historical_project_revocation(self):
        project = self._manager_project()

        project.action_plan()
        project.action_start()
        project.action_complete()

        owner_project = self._as_user(
            self.project_a,
            self.owner,
        )

        owner_project.action_archive()

        self._admin_project().action_remove_member(
            self.member.id,
            "Historical access revocation",
        )

        self.assertEqual(
            self.membership.state,
            "removed",
        )

        self.assertFalse(self.project_a.active)

        self.assertEqual(
            self.project_a.state,
            "completed",
        )

        self._expect_error(
            ValidationError,
            lambda: self._admin_project().action_invite_member(
                self.outsider.id,
                "member",
                "Invalid archived project grant",
            ),
        )

    def test_17_forged_wizard_workspace_denied(self):
        action = (
            self._manager_project()
            .action_manage_memberships()
        )

        wizard = self._as_user(
            self.Wizard.browse(action["res_id"]),
            self.manager,
        )

        wizard.write({
            "workspace_ref": self.project_b.id,
            "operation": "invite",
            "user_id": self.outsider.id,
            "role": "member",
            "reason": "Forged workspace identifier",
        })

        self._expect_error(
            AccessError,
            wizard.action_apply,
        )

    def test_18_stale_wizard_authority_denied(self):
        action = (
            self._manager_project()
            .action_manage_memberships()
        )

        wizard = self._as_user(
            self.Wizard.browse(action["res_id"]),
            self.manager,
        )

        wizard.write({
            "operation": "invite",
            "user_id": self.outsider.id,
            "role": "member",
            "reason": "Stale authorization test",
        })

        self.manager.write({
            "active": False,
        })

        self.manager.write({
            "active": True,
        })

        wizard.invalidate_recordset(["roster"])

        self.assertNotIn(
            self.member.name,
            wizard.roster or "",
        )

        self._expect_error(
            AccessError,
            wizard.action_apply,
        )

    def test_19_related_record_disclosure(self):
        membership = self._as_user(
            self.membership,
            self.admin,
        )

        membership.read([
            "role",
            "state",
        ])

        # Test nested web reads, export and relational
        # search conditions independently.
        operations = [
            lambda: membership.web_read({
                "workspace_id": {
                    "fields": {
                        "description": {},
                    },
                },
            }),
            lambda: membership.export_data([
                "workspace_id/description",
            ]),
        ]

        for operation in operations:
            try:
                with self.env.cr.savepoint():
                    result = operation()

                    self.assertNotIn(
                        self.secret,
                        str(result),
                    )

            except (AccessError, UserError):
                pass

        try:
            with self.env.cr.savepoint():
                result = self._as_user(
                    self.Membership,
                    self.admin,
                ).search([
                    ("id", "=", self.membership.id),
                    (
                        "workspace_id",
                        "any",
                        [
                            ("description", "=", self.secret),
                        ],
                    ),
                ])

                self.assertFalse(result)

        except AccessError:
            pass

    def test_20_audit_and_wizard_ownership(self):
        audit = self.Audit.search([
            ("workspace_id", "=", self.project_a.id),
        ], limit=1)

        audit_as_owner = self._as_user(
            audit,
            self.owner,
        )

        self._expect_error(
            AccessError,
            lambda: audit_as_owner.write({
                "reason": "Forged history",
            }),
        )

        self._expect_error(
            AccessError,
            audit_as_owner.unlink,
        )

        action = (
            self._manager_project()
            .action_manage_memberships()
        )

        foreign_wizard = self._as_user(
            self.Wizard.browse(action["res_id"]),
            self.admin,
        )

        self._expect_error(
            AccessError,
            lambda: foreign_wizard.read(["roster"]),
        )

        self._expect_error(
            AccessError,
            foreign_wizard.action_apply,
        )
