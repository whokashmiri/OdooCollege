
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from psycopg2 import IntegrityError

from .common import CollaborationTestCommon


@tagged("post_install", "-at_install", "pc_security")
class TestCompanySecurity(CollaborationTestCommon):

    def test_01_group_implications(self):
        prefix = "project_collaboration."

        self.assertTrue(
            self.manager.has_group(
                prefix + "group_collaboration_project_member"
            )
        )

        self.assertTrue(
            self.manager.has_group(
                prefix + "group_collaboration_user"
            )
        )

        self.assertTrue(
            self.admin_a.has_group(
                prefix + "group_collaboration_user"
            )
        )

        self.assertFalse(
            self.owner.has_group(
                prefix + "group_collaboration_company_admin"
            )
        )

        self.assertFalse(
            self.client.has_group(
                prefix + "group_collaboration_user"
            )
        )

        for user in (
            self.owner,
            self.admin_a,
            self.admin_b,
            self.manager,
            self.member,
            self.client,
        ):
            with self.subTest(user=user.login):
                self.assertFalse(
                    user.has_group("base.group_system")
                )

                self.assertFalse(
                    user.has_group("base.group_erp_manager")
                )

    def test_02_owner_can_read_both_assignments(self):
        assignments = self.as_user(
            self.Assignment,
            self.owner,
            self.company_a,
        ).search([
            ("id", "in", [
                self.assignment_a.id,
                self.assignment_b.id,
            ]),
        ])

        self.assertEqual(
            set(assignments.ids),
            {
                self.assignment_a.id,
                self.assignment_b.id,
            },
        )

    def test_03_admin_sees_only_own_assignment(self):
        assignments = self.as_user(
            self.Assignment,
            self.admin_a,
        ).search([])

        self.assertEqual(
            assignments.ids,
            [self.assignment_a.id],
        )

    def test_04_cross_company_direct_read_denied(self):
        other_assignment = self.as_user(
            self.assignment_b,
            self.admin_a,
        )

        self.assert_denied(
            lambda: other_assignment.read([
                "company_id",
                "user_id",
                "active",
            ])
        )

    def test_05_company_context_restricts_assignments(self):
        assignments = self.as_user(
            self.Assignment,
            self.admin_a,
            self.company_b,
        ).search([])

        self.assertFalse(assignments)

    def test_06_non_admin_assignment_access_denied(self):
        for user in (
            self.manager,
            self.member,
            self.client,
            self.internal_user,
        ):
            with self.subTest(user=user.login):
                assignment_model = self.as_user(
                    self.Assignment,
                    user,
                )

                self.assert_denied(
                    lambda: assignment_model.search([])
                )

    def test_07_owner_can_create_valid_assignment(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        assignment = assignment_model.create({
            "company_id": self.company_a.id,
            "user_id": self.unassigned_admin.id,
            "active": True,
        })

        self.assertTrue(assignment.active)

        self.assertEqual(
            assignment.company_id.id,
            self.company_a.id,
        )

        self.assertEqual(
            assignment.user_id.id,
            self.unassigned_admin.id,
        )

        self.assertEqual(
            assignment.assigned_by_id.id,
            self.owner.id,
        )

        self.assertTrue(assignment.assigned_at)

    def test_08_admin_cannot_create_assignment(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.admin_a,
        )

        self.assert_denied(
            lambda: assignment_model.create({
                "company_id": self.company_b.id,
                "user_id": self.admin_a.id,
                "active": True,
            })
        )

    def test_09_admin_cannot_modify_assignment(self):
        assignment = self.as_user(
            self.assignment_a,
            self.admin_a,
        )

        self.assert_denied(
            lambda: assignment.write({
                "active": False,
            })
        )

        self.assertTrue(
            self.assignment_a.active
        )

    def test_10_owner_cannot_delete_assignment(self):
        assignment = self.as_user(
            self.assignment_a,
            self.owner,
        )

        self.assert_denied(assignment.unlink)

        self.assertTrue(
            self.assignment_a.exists()
        )

    def test_11_assignment_identity_is_immutable(self):
        assignment = self.as_user(
            self.assignment_a,
            self.owner,
        )

        protected_changes = [
            {"company_id": self.company_b.id},
            {"user_id": self.unassigned_admin.id},
            {"assigned_by_id": self.admin_a.id},
            {"assigned_at": "2020-01-01 00:00:00"},
        ]

        for values in protected_changes:
            with self.subTest(values=values):
                self.assert_rejected(
                    ValidationError,
                    lambda: assignment.write(values),
                )

    def test_12_owner_archive_and_restore(self):
        assignment = self.as_user(
            self.assignment_a,
            self.owner,
        )

        assignment.write({
            "active": False,
        })

        self.assertFalse(assignment.active)

        self.assertEqual(
            assignment.assignment_status,
            "archived",
        )

        admin_assignments = self.as_user(
            self.Assignment,
            self.admin_a,
        ).with_context(
            active_test=False
        ).search([])

        self.assertFalse(admin_assignments)

        archived_as_owner = self.as_user(
            self.Assignment,
            self.owner,
        ).with_context(
            active_test=False
        ).search([
            ("id", "=", assignment.id),
        ])

        self.assertEqual(
            archived_as_owner.ids,
            [assignment.id],
        )

        assignment.write({
            "active": True,
        })

        self.assertTrue(assignment.active)

        self.assertEqual(
            assignment.assignment_status,
            "active",
        )

    def test_13_assignment_requires_company_membership(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        self.assert_rejected(
            ValidationError,
            lambda: assignment_model.create({
                "company_id": self.company_a.id,
                "user_id": self.admin_b.id,
                "active": True,
            }),
        )

    def test_14_assignment_requires_admin_group(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        self.assert_rejected(
            ValidationError,
            lambda: assignment_model.create({
                "company_id": self.company_a.id,
                "user_id": self.member.id,
                "active": True,
            }),
        )

    def test_15_assignment_requires_active_user(self):
        self.unassigned_admin.write({
            "active": False,
        })

        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        self.assert_rejected(
            ValidationError,
            lambda: assignment_model.create({
                "company_id": self.company_a.id,
                "user_id": self.unassigned_admin.id,
                "active": True,
            }),
        )

    def test_16_duplicate_assignment_rejected(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        self.assert_rejected(
            (IntegrityError, ValidationError),
            lambda: assignment_model.create({
                "company_id": self.company_a.id,
                "user_id": self.admin_a.id,
                "active": True,
            }),
        )

    def test_17_assignment_audit_fields_not_spoofable(self):
        assignment_model = self.as_user(
            self.Assignment,
            self.owner,
        )

        assignment = assignment_model.create({
            "company_id": self.company_a.id,
            "user_id": self.unassigned_admin.id,
            "active": True,
            "assigned_by_id": self.admin_a.id,
            "assigned_at": "2020-01-01 00:00:00",
        })

        self.assertEqual(
            assignment.assigned_by_id.id,
            self.owner.id,
        )

        self.assertNotEqual(
            str(assignment.assigned_at),
            "2020-01-01 00:00:00",
        )

    def test_18_admin_cannot_promote_self(self):
        owner_group = self.env.ref(
            "project_collaboration."
            "group_collaboration_platform_owner"
        )

        user_as_admin = self.as_user(
            self.admin_a,
            self.admin_a,
        )

        self.assert_denied(
            lambda: user_as_admin.write({
                "group_ids": [
                    Command.link(owner_group.id)
                ],
            })
        )

        self.assertFalse(
            self.admin_a.has_group(
                "project_collaboration."
                "group_collaboration_platform_owner"
            )
        )
