from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from psycopg2 import IntegrityError

from .common import CollaborationTestCommon


@tagged("post_install", "-at_install", "pc_project")
class TestProjectWorkspace(CollaborationTestCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Registration = cls.env[
            "project.workspace.registration"
        ]

        cls.Workspace = cls.env[
            "project.workspace"
        ]

        cls.Membership = cls.env[
            "project.workspace.member"
        ]

        cls.manager_b = cls._create_test_user(
            login="pc_auto_manager_b",
            name="Automated Project Manager B",
            group="group_collaboration_project_manager",
            companies=cls.company_b,
            default_company=cls.company_b,
        )

        cls.registration_a = (
            cls.Registration
            .with_user(cls.admin_a)
            .with_context(
                allowed_company_ids=[
                    cls.company_a.id,
                    cls.company_b.id,
                ]
            )
            .create({
                "name": "Automated Project A",
                "company_id": cls.company_a.id,
                "manager_id": cls.manager.id,
                "assignment_reason": "Automated fixture",
            })
        )

        cls.registration_b = (
            cls.Registration
            .with_user(cls.admin_b)
            .with_context(
                allowed_company_ids=[
                    cls.company_b.id,
                ]
            )
            .create({
                "name": "Automated Project B",
                "company_id": cls.company_b.id,
                "manager_id": cls.manager_b.id,
                "assignment_reason": "Automated fixture",
            })
        )

        cls.workspace_a = cls.Workspace.search([
            (
                "registration_id",
                "=",
                cls.registration_a.id,
            ),
        ], limit=1)

        cls.workspace_b = cls.Workspace.search([
            (
                "registration_id",
                "=",
                cls.registration_b.id,
            ),
        ], limit=1)

        cls.manager_membership = cls.Membership.search([
            ("workspace_id", "=", cls.workspace_a.id),
            ("user_id", "=", cls.manager.id),
        ], limit=1)

        # Privileged test fixture only.
        # Ordinary application users still have no
        # direct membership creation permission.
        cls.member_membership = cls.Membership.create({
            "workspace_id": cls.workspace_a.id,
            "user_id": cls.member.id,
            "role": "member",
            "state": "active",
        })

        assert cls.workspace_a
        assert cls.workspace_b
        assert cls.manager_membership

    def _manager_workspace(self):
        return self.as_user(
            self.workspace_a,
            self.manager,
            self.company_a,
        )

    def _owner_workspace(self):
        return self.as_user(
            self.workspace_a,
            self.owner,
            self.company_a | self.company_b,
        )

    def _admin_registration_model(self):
        return self.as_user(
            self.Registration,
            self.admin_a,
            self.company_a | self.company_b,
        )

    def _complete_project(self):
        workspace = self._manager_workspace()

        workspace.action_plan()
        workspace.action_start()
        workspace.action_complete()

        return workspace



    def test_01_registration_creates_workspace_and_manager(self):
        registration = self._admin_registration_model().create({
            "name": "New Automated Project",
            "company_id": self.company_a.id,
            "manager_id": self.manager.id,
        })

        workspace = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ])

        self.assertEqual(len(workspace), 1)
        self.assertEqual(workspace.company_id, self.company_a)
        self.assertEqual(workspace.manager_id, self.manager)
        self.assertEqual(workspace.state, "draft")

        memberships = self.Membership.search([
            ("workspace_id", "=", workspace.id),
        ])

        self.assertEqual(len(memberships), 1)
        self.assertEqual(memberships.user_id, self.manager)
        self.assertEqual(memberships.role, "manager")
        self.assertEqual(memberships.state, "active")

    def test_02_project_codes_are_generated_and_unique(self):
        self.assertTrue(
            self.registration_a.code.startswith("PRJ-")
        )

        self.assertTrue(
            self.registration_b.code.startswith("PRJ-")
        )

        self.assertNotEqual(
            self.registration_a.code,
            self.registration_b.code,
        )

    def test_03_cross_company_registration_denied(self):
        self.assert_denied(
            lambda: self._admin_registration_model().create({
                "name": "Unauthorized Company B Project",
                "company_id": self.company_b.id,
                "manager_id": self.manager_b.id,
            })
        )

    def test_04_disabled_company_registration_rejected(self):
        self.company_a.write({
            "collaboration_enabled": False,
        })

        self.assert_rejected(
            ValidationError,
            lambda: self._admin_registration_model().create({
                "name": "Disabled Company Project",
                "company_id": self.company_a.id,
                "manager_id": self.manager.id,
            }),
        )

    def test_05_invalid_manager_company_rejected(self):
        self.assert_rejected(
            ValidationError,
            lambda: self._admin_registration_model().create({
                "name": "Invalid Manager Project",
                "company_id": self.company_a.id,
                "manager_id": self.manager_b.id,
            }),
        )

    def test_06_manager_must_have_application_role(self):
        self.assert_rejected(
            ValidationError,
            lambda: self._admin_registration_model().create({
                "name": "Ineligible Manager Project",
                "company_id": self.company_a.id,
                "manager_id": self.member.id,
            }),
        )

    def test_07_inactive_manager_rejected(self):
        self.manager.write({
            "active": False,
        })

        self.assert_rejected(
            ValidationError,
            lambda: self._admin_registration_model().create({
                "name": "Inactive Manager Project",
                "company_id": self.company_a.id,
                "manager_id": self.manager.id,
            }),
        )

    def test_08_self_assignment_requires_reason(self):
        manager_group = self.env.ref(
            "project_collaboration."
            "group_collaboration_project_manager"
        )

        self.admin_a.write({
            "group_ids": [
                Command.link(manager_group.id),
            ],
        })

        registrations = self._admin_registration_model()

        self.assert_rejected(
            ValidationError,
            lambda: registrations.create({
                "name": "Unjustified Self Assignment",
                "company_id": self.company_a.id,
                "manager_id": self.admin_a.id,
            }),
        )

        registration = registrations.create({
            "name": "Justified Self Assignment",
            "company_id": self.company_a.id,
            "manager_id": self.admin_a.id,
            "assignment_reason": "Approved test allocation",
        })

        workspace = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ], limit=1)

        workspace_as_admin = self.as_user(
            workspace,
            self.admin_a,
            self.company_a,
        )

        self.assertTrue(
            workspace_as_admin._check_project_manager_authority()
        )

    def test_09_administrator_reads_registration_not_content(self):
        registration = self.as_user(
            self.registration_a,
            self.admin_a,
        )

        self.assertEqual(
            registration.read(["name"])[0]["name"],
            "Automated Project A",
        )

        workspace = self.as_user(
            self.workspace_a,
            self.admin_a,
        )

        self.assert_denied(
            lambda: workspace.read([
                "name",
                "description",
            ])
        )

    def test_10_other_company_registration_hidden(self):
        registration = self.as_user(
            self.registration_b,
            self.admin_a,
        )

        self.assert_denied(
            lambda: registration.read(["name"])
        )

        visible = self._admin_registration_model().search([
            ("id", "=", self.registration_b.id),
        ])

        self.assertFalse(visible)

    def test_11_same_company_non_member_denied(self):
        workspace = self.as_user(
            self.workspace_a,
            self.unassigned_admin,
            self.company_a,
        )

        self.assert_denied(
            lambda: workspace.read(["description"])
        )

        # Give the user application participation eligibility
        # but deliberately do not grant project membership.
        member_group = self.env.ref(
            "project_collaboration."
            "group_collaboration_project_member"
        )

        self.unassigned_admin.write({
            "group_ids": [
                Command.link(member_group.id),
            ],
        })

        self.assert_denied(
            lambda: workspace.read(["description"])
        )

        visible = self.as_user(
            self.Workspace,
            self.unassigned_admin,
            self.company_a,
        ).search([
            ("id", "=", self.workspace_a.id),
        ])

        self.assertFalse(visible)

    def test_12_manager_cannot_read_other_company_project(self):
        workspace = self.as_user(
            self.workspace_b,
            self.manager,
            self.company_a,
        )

        self.assert_denied(
            lambda: workspace.read(["description"])
        )

    def test_13_active_member_has_read_only_access(self):
        workspace = self.as_user(
            self.workspace_a,
            self.member,
            self.company_a,
        )

        self.assertEqual(
            workspace.read(["name"])[0]["name"],
            "Automated Project A",
        )

        self.assertFalse(workspace.can_edit_project)

        self.assert_denied(
            lambda: workspace.write({
                "description": "Unauthorized edit",
            })
        )

        self.assert_denied(workspace.action_plan)

    def test_14_manager_can_edit_project_contents(self):
        workspace = self._manager_workspace()

        self.assertTrue(workspace.can_manage_project)
        self.assertTrue(workspace.can_edit_project)

        workspace.write({
            "description": "Authorized project description",
            "priority": "2",
            "start_date": "2026-01-01",
            "planned_end_date": "2027-12-31",
        })

        self.assertEqual(
            workspace.description,
            "Authorized project description",
        )

        self.assertEqual(workspace.priority, "2")

    def test_15_suspended_membership_revokes_access(self):
        workspace = self._manager_workspace()

        self.manager_membership.write({
            "state": "suspended",
        })

        self.assert_denied(
            lambda: workspace.read(["description"])
        )

        self.assert_denied(workspace.action_plan)

        visible = self.as_user(
            self.Workspace,
            self.manager,
            self.company_a,
        ).search([
            ("id", "=", self.workspace_a.id),
        ])

        self.assertFalse(visible)



    def test_16_removed_manager_role_revokes_access(self):
        workspace = self._manager_workspace()

        self.manager.write({
            "group_ids": [
                Command.set([
                    self.env.ref("base.group_user").id,
                    self.env.ref(
                        "project_collaboration."
                        "group_collaboration_project_member"
                    ).id,
                ]),
            ],
        })

        self.assertFalse(
            self.manager.has_group(
                "project_collaboration."
                "group_collaboration_project_manager"
            )
        )

        self.assert_denied(
            lambda: workspace.read(["description"])
        )

    def test_17_direct_workspace_creation_denied(self):
        model = self.as_user(
            self.Workspace,
            self.owner,
        )

        self.assert_denied(
            lambda: model.create({
                "registration_id": self.registration_a.id,
            })
        )

    def test_18_protected_workspace_fields(self):
        workspace = self._manager_workspace()

        changes = [
            {"company_id": self.company_b.id},
            {"registration_id": self.registration_b.id},
            {"manager_id": self.member.id},
            {"name": "Unauthorized Rename"},
            {"code": "FORGED-CODE"},
            {"state": "completed"},
            {"active": False},
            {"actual_end_date": "2026-01-01"},
            {
                "member_ids": [
                    Command.create({
                        "user_id": self.unassigned_admin.id,
                        "role": "manager",
                        "state": "active",
                    }),
                ],
            },
        ]

        for values in changes:
            with self.subTest(values=values):
                self.assert_denied(
                    lambda: workspace.write(values)
                )

    def test_19_registration_fields_are_protected(self):
        registration = self.as_user(
            self.registration_a,
            self.admin_a,
        )

        registration.write({
            "name": "Authorized Registration Rename",
        })

        self.assertEqual(
            self.workspace_a.name,
            "Authorized Registration Rename",
        )

        for values in (
            {"company_id": self.company_b.id},
            {"manager_id": self.member.id},
            {"code": "FORGED-CODE"},
            {"state": "active"},
            {"assignment_reason": "Modified history"},
            {"active": False},
        ):
            with self.subTest(values=values):
                self.assert_denied(
                    lambda: registration.write(values)
                )

    def test_20_creation_rejects_protected_fields(self):
        model = self._admin_registration_model()

        for extra in (
            {"state": "completed"},
            {"active": False},
            {"code": "FORGED-CODE"},
        ):
            with self.subTest(extra=extra):
                values = {
                    "name": "Invalid Registration",
                    "company_id": self.company_a.id,
                    "manager_id": self.manager.id,
                }

                values.update(extra)

                self.assert_denied(
                    lambda: model.create(values)
                )

    def test_21_membership_direct_mutation_denied(self):
        model = self.as_user(
            self.Membership,
            self.manager,
            self.company_a,
        )

        self.assert_denied(
            lambda: model.create({
                "workspace_id": self.workspace_a.id,
                "user_id": self.unassigned_admin.id,
                "role": "member",
                "state": "active",
            })
        )

        membership = self.as_user(
            self.manager_membership,
            self.manager,
            self.company_a,
        )

        self.assert_denied(
            lambda: membership.write({
                "state": "removed",
            })
        )

        self.assert_denied(membership.unlink)

    def test_22_project_date_validation(self):
        workspace = self._manager_workspace()

        self.assert_rejected(
            (ValidationError, IntegrityError),
            lambda: workspace.write({
                "start_date": "2027-03-01",
                "planned_end_date": "2027-02-01",
            }),
        )

        workspace.write({
            "start_date": "2027-02-01",
            "planned_end_date": "2027-02-01",
        })

        self.assertEqual(
            workspace.start_date,
            workspace.planned_end_date,
        )

    def test_23_valid_lifecycle(self):
        workspace = self._manager_workspace()

        workspace.action_plan()
        self.assertEqual(workspace.state, "planning")

        workspace.action_start()
        self.assertEqual(workspace.state, "active")

        workspace.action_hold()
        self.assertEqual(workspace.state, "on_hold")

        workspace.action_resume()
        self.assertEqual(workspace.state, "active")

        workspace.action_complete()
        self.assertEqual(workspace.state, "completed")

        self.assertEqual(
            workspace.actual_end_date,
            fields.Date.context_today(workspace),
        )

        self.assertEqual(
            self.registration_a.state,
            "completed",
        )

    def test_24_invalid_lifecycle_transitions(self):
        workspace = self._manager_workspace()

        for operation in (
            workspace.action_start,
            workspace.action_resume,
            workspace.action_hold,
            workspace.action_complete,
        ):
            with self.subTest(operation=operation.__name__):
                self.assert_rejected(
                    ValidationError,
                    operation,
                )

        workspace.action_plan()

        self.assert_rejected(
            ValidationError,
            workspace.action_resume,
        )

        workspace.action_start()
        workspace.action_hold()

        self.assert_rejected(
            ValidationError,
            workspace.action_start,
        )

    def test_25_completed_project_is_read_only(self):
        workspace = self._complete_project()

        self.assertFalse(workspace.can_edit_project)

        self.assert_rejected(
            ValidationError,
            lambda: workspace.write({
                "description": "Invalid terminal edit",
            }),
        )

        self.assert_rejected(
            ValidationError,
            workspace.action_start,
        )

        registration = self.as_user(
            self.registration_a,
            self.admin_a,
        )

        self.assert_rejected(
            ValidationError,
            lambda: registration.write({
                "name": "Invalid terminal rename",
            }),
        )

    def test_26_cancellation_is_terminal(self):
        workspace = self._manager_workspace()

        workspace.action_cancel()

        self.assertEqual(workspace.state, "cancelled")
        self.assertFalse(workspace.actual_end_date)

        self.assert_rejected(
            ValidationError,
            workspace.action_plan,
        )

        self.assert_rejected(
            ValidationError,
            lambda: workspace.write({
                "priority": "3",
            }),
        )

    def test_27_archive_and_restore(self):
        owner_workspace = self._owner_workspace()

        self.assert_rejected(
            ValidationError,
            owner_workspace.action_archive,
        )

        manager_workspace = self._complete_project()

        self.assert_denied(
            manager_workspace.action_archive
        )

        owner_workspace.action_archive()

        self.assertFalse(owner_workspace.active)
        self.assertFalse(self.registration_a.active)
        self.assertEqual(owner_workspace.state, "completed")

        self.assert_denied(
            manager_workspace.action_unarchive
        )

        owner_workspace.action_unarchive()

        self.assertTrue(owner_workspace.active)
        self.assertTrue(self.registration_a.active)
        self.assertEqual(owner_workspace.state, "completed")

    def test_28_project_deletion_denied(self):
        self.assert_denied(
            self._owner_workspace().unlink
        )

        registration = self.as_user(
            self.registration_a,
            self.owner,
        )

        self.assert_denied(registration.unlink)

    def test_29_secure_workspace_navigation(self):
        owner_registration = self.as_user(
            self.registration_a,
            self.owner,
        )

        action = owner_registration.action_open_workspace()

        self.assertEqual(
            action["res_model"],
            "project.workspace",
        )

        self.assertEqual(
            action["res_id"],
            self.workspace_a.id,
        )

        admin_registration = self.as_user(
            self.registration_a,
            self.admin_a,
        )

        self.assert_denied(
            admin_registration.action_open_workspace
        )

    def test_30_registration_and_workspace_forms(self):
        registration_model = self._admin_registration_model()

        form = Form(
            registration_model,
            view=(
                "project_collaboration."
                "view_project_registration_form"
            ),
        )

        form.name = "Form Created Project"

        form.company_id = self.as_user(
            self.company_a,
            self.admin_a,
        )

        form.manager_id = self.as_user(
            self.manager,
            self.admin_a,
        )

        form.assignment_reason = "Form fixture"

        registration = form.save()

        workspace = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ], limit=1)

        self.assertTrue(workspace)

        workspace_as_manager = self.as_user(
            workspace,
            self.manager,
            self.company_a,
        )

        workspace_form = Form(
            workspace_as_manager,
            view=(
                "project_collaboration."
                "view_project_workspace_form"
            ),
        )

        workspace_form.description = "Saved through Form"
        workspace_form.save()

        self.assertEqual(
            workspace_as_manager.description,
            "Saved through Form",
        )
