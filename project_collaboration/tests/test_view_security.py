
from lxml import etree

from odoo import Command
from odoo.exceptions import (
    AccessError,
    ValidationError,
)
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_view_security",
)
class TestViewSecurity(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]
        cls.Tag = cls.env["project.task.tag"]

        cls.task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "PC7 Protected Task",
            "workspace_id": cls.project_a.id,
            "description": "PC7-TASK-SECRET-75291",
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

        cls.tag = cls._as_user(
            cls.Tag,
            cls.manager,
        ).create({
            "name": "PC7 Security Tag",
            "workspace_id": cls.project_a.id,
        })

    def _reject(self, exception, operation):
        with self.assertRaises(exception):
            with self.env.cr.savepoint():
                operation()

    def _menu_id(self, name):
        return self.env.ref(
            f"project_collaboration.{name}"
        ).id

    def test_01_role_menu_visibility(self):
        Menu = self.env["ir.ui.menu"]

        my_tasks = self._menu_id(
            "menu_my_tasks"
        )

        managed_projects = self._menu_id(
            "menu_projects_i_manage"
        )

        registrations = self._menu_id(
            "menu_project_registrations"
        )

        expectations = [
            (self.owner, True, True, True),
            (self.manager, True, True, False),
            (self.member, True, False, False),
            (self.admin, False, False, True),
            (self.client, False, False, False),
        ]

        for (
            user,
            tasks_visible,
            managed_visible,
            registration_visible,
        ) in expectations:
            with self.subTest(user=user.login):
                visible = (
                    Menu.with_user(user)
                    ._visible_menu_ids()
                )

                self.assertEqual(
                    my_tasks in visible,
                    tasks_visible,
                )

                self.assertEqual(
                    managed_projects in visible,
                    managed_visible,
                )

                self.assertEqual(
                    registrations in visible,
                    registration_visible,
                )

    def test_02_sanitized_active_roster(self):
        project = self._as_user(
            self.project_a,
            self.member,
        )

        result = project.read([
            "active_participant_roster",
            "active_participant_count",
        ])[0]

        roster = result[
            "active_participant_roster"
        ]

        self.assertEqual(
            result["active_participant_count"],
            2,
        )

        self.assertIn(
            self.manager.name,
            roster,
        )

        self.assertIn(
            self.member.name,
            roster,
        )

        self.assertIn(
            "Primary Project Manager",
            roster,
        )

        self.assertIn(
            "Project Member",
            roster,
        )

        self.assertNotIn(
            "PC7-TASK-SECRET-75291",
            roster,
        )

        membership_model = self._as_user(
            self.Membership,
            self.member,
        )

        self.assertEqual(
            membership_model.search_count([
                (
                    "workspace_id",
                    "=",
                    self.project_a.id,
                ),
            ]),
            1,
        )


    def test_03_roster_excludes_inactive_and_clients(self):
        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.outsider.id,
            "member",
            "PC7 roster invitation",
        )

        roster = project.active_participant_roster

        self.assertNotIn(
            self.outsider.name,
            roster,
        )

        project.action_activate_member(
            self.outsider.id,
            "PC7 roster activation",
        )

        self.assertEqual(
            project.active_participant_count,
            3,
        )

        project.action_suspend_member(
            self.outsider.id,
            "PC7 roster suspension",
        )

        self.assertEqual(
            project.active_participant_count,
            2,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "PC7 client membership",
        )

        project.action_activate_member(
            self.client.id,
            "PC7 client activation",
        )

        self.assertEqual(
            project.active_participant_count,
            2,
        )

        self.assertNotIn(
            self.client.name,
            project.active_participant_roster,
        )

    def test_04_unauthorized_roster_access(self):
        for user in (
            self.outsider,
            self.admin,
            self.client,
            self.second_manager,
        ):
            with self.subTest(user=user.login):
                project = self._as_user(
                    self.project_a,
                    user,
                )

                self._reject(
                    AccessError,
                    lambda: project.read([
                        "active_participant_roster",
                        "active_participant_count",
                    ]),
                )

    def test_05_outsider_relational_selectors(self):
        Workspace = self._as_user(
            self.Workspace,
            self.outsider,
        )

        Task = self._as_user(
            self.Task,
            self.outsider,
        )

        Tag = self._as_user(
            self.Tag,
            self.outsider,
        )

        for model, record in (
            (Workspace, self.project_a),
            (Task, self.task),
            (Tag, self.tag),
        ):
            with self.subTest(model=model._name):
                result = model.name_search(
                    name=record.name,
                    operator="=",
                )

                self.assertNotIn(
                    record.id,
                    [
                        record_id
                        for record_id, label in result
                    ],
                )

    def test_06_project_creation_candidates(self):
        ManagerWorkspace = self._as_user(
            self.Workspace,
            self.manager,
        )

        candidates = ManagerWorkspace.search([
            ("is_task_creation_candidate", "=", True),
        ])

        self.assertIn(
            self.project_a.id,
            candidates.ids,
        )

        self.assertNotIn(
            self.project_b.id,
            candidates.ids,
        )

        MemberWorkspace = self._as_user(
            self.Workspace,
            self.member,
        )

        self.assertFalse(
            MemberWorkspace.search([
                (
                    "is_task_creation_candidate",
                    "=",
                    True,
                ),
            ])
        )

        OwnerWorkspace = self._as_user(
            self.Workspace,
            self.owner,
        )

        owner_candidates = OwnerWorkspace.search([
            ("is_task_creation_candidate", "=", True),
        ])

        self.assertIn(
            self.project_a.id,
            owner_candidates.ids,
        )

    def test_07_manager_group_does_not_grant_creation(self):
        admin_project = self._as_user(
            self.project_a,
            self.admin,
        )

        admin_project.action_invite_member(
            self.second_manager.id,
            "member",
            "Ordinary project role",
        )

        admin_project.action_activate_member(
            self.second_manager.id,
            "Activate ordinary project role",
        )

        Workspace = self._as_user(
            self.Workspace,
            self.second_manager,
        )

        self.assertIn(
            self.project_a.id,
            Workspace.search([]).ids,
        )

        self.assertNotIn(
            self.project_a.id,
            Workspace.search([
                (
                    "is_task_creation_candidate",
                    "=",
                    True,
                ),
            ]).ids,
        )

        Task = self._as_user(
            self.Task,
            self.second_manager,
        )

        self._reject(
            AccessError,
            lambda: Task.create({
                "name": "Unauthorized Creation",
                "workspace_id": self.project_a.id,
            }),
        )

        tag = self._as_user(
            self.tag,
            self.second_manager,
        )

        self.assertFalse(tag.can_manage_tag)

        self._reject(
            AccessError,
            lambda: tag.write({
                "name": "Unauthorized tag update",
            }),
        )


    def test_08_workflow_button_eligibility(self):
        manager_task = self._as_user(
            self.task,
            self.manager,
        )

        member_task = self._as_user(
            self.task,
            self.member,
        )

        manager_task.action_transition("to_do")

        self.assertTrue(
            manager_task.can_start_task
        )

        self.assertTrue(
            member_task.can_start_task
        )

        self.assertFalse(
            member_task.can_close_task
        )

        manager_task.write({
            "assigned_user_ids": [
                Command.clear(),
            ],
        })

        self.assertFalse(
            manager_task.can_start_task
        )

        self.assertFalse(
            member_task.can_start_task
        )

        manager_task.write({
            "assigned_user_ids": [
                Command.link(self.member.id),
            ],
        })

        Task = self._as_user(
            self.Task,
            self.manager,
        )

        Task.create({
            "name": "Unfinished Child",
            "workspace_id": self.project_a.id,
            "parent_task_id": self.task.id,
        })

        self.assertFalse(
            manager_task.can_close_task
        )

        self._reject(
            ValidationError,
            lambda: manager_task.action_transition(
                "cancelled"
            ),
        )

    def test_09_view_architecture_controls(self):
        project_view = self.env.ref(
            "project_collaboration."
            "view_project_workspace_kanban"
        )

        task_view = self.env.ref(
            "project_collaboration."
            "view_project_task_item_kanban"
        )

        for view in (project_view, task_view):
            arch = etree.fromstring(
                view.arch_db.encode("utf-8")
            )

            self.assertEqual(
                arch.tag,
                "kanban",
            )

            self.assertEqual(
                arch.get("records_draggable"),
                "false",
            )

            self.assertEqual(
                arch.get("quick_create"),
                "false",
            )

            self.assertTrue(
                arch.xpath(
                    ".//t[@t-name='card']"
                )
            )

        calendar_ids = [
            "view_project_task_item_calendar",
            "view_project_task_deadline_calendar",
        ]

        for xmlid in calendar_ids:
            view = self.env.ref(
                f"project_collaboration.{xmlid}"
            )

            arch = etree.fromstring(
                view.arch_db.encode("utf-8")
            )

            self.assertEqual(
                arch.tag,
                "calendar",
            )

            for attribute in (
                "create",
                "edit",
                "delete",
            ):
                self.assertEqual(
                    arch.get(attribute),
                    "false",
                )

    def test_10_roster_revocation_and_protection(self):
        manager_project = self._as_user(
            self.project_a,
            self.manager,
        )

        member_project = self._as_user(
            self.project_a,
            self.member,
        )

        self.assertEqual(
            member_project.active_participant_count,
            2,
        )

        self._reject(
            AccessError,
            lambda: manager_project.write({
                "active_participant_roster":
                    "Forged roster",
            }),
        )

        manager_project.action_suspend_member(
            self.member.id,
            "PC7 roster revocation",
        )

        self.assertEqual(
            manager_project.active_participant_count,
            1,
        )

        self._reject(
            AccessError,
            lambda: member_project.read([
                "active_participant_roster",
            ]),
        )
