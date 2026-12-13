
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_navigation",
)
class TestNavigation(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]

        Task = cls._as_user(
            cls.Task,
            cls.manager,
        )

        now = fields.Datetime.now()

        cls.overdue = Task.create({
            "name": "Overdue Navigation Task",
            "workspace_id": cls.project_a.id,
            "deadline": now - timedelta(days=2),
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

        cls.due_soon = Task.create({
            "name": "Upcoming Navigation Task",
            "workspace_id": cls.project_a.id,
            "deadline": now + timedelta(days=2),
        })

        cls.future = Task.create({
            "name": "Future Navigation Task",
            "workspace_id": cls.project_a.id,
            "deadline": now + timedelta(days=30),
        })

        cls.no_deadline = Task.create({
            "name": "No Deadline",
            "workspace_id": cls.project_a.id,
        })

        cls.cancelled = Task.create({
            "name": "Cancelled Navigation Task",
            "workspace_id": cls.project_a.id,
            "deadline": now - timedelta(days=5),
        })

        cls.cancelled.action_transition(
            "cancelled"
        )

    def _reject(self, exception, operation):
        with self.assertRaises(exception):
            with self.env.cr.savepoint():
                operation()

    def _member_task_model(self):
        return self._as_user(
            self.Task,
            self.member,
        )

    def test_01_overdue_search(self):
        Task = self._member_task_model()

        records = Task.search([
            ("workspace_id", "=", self.project_a.id),
            ("is_overdue", "=", True),
        ])

        self.assertEqual(
            records.ids,
            [self.overdue.id],
        )

    def test_02_due_soon_search(self):
        Task = self._member_task_model()

        records = Task.search([
            ("workspace_id", "=", self.project_a.id),
            ("is_due_soon", "=", True),
        ])

        self.assertEqual(
            records.ids,
            [self.due_soon.id],
        )

    def test_03_negative_deadline_search(self):
        Task = self._member_task_model()

        records = Task.search([
            ("workspace_id", "=", self.project_a.id),
            ("is_overdue", "=", False),
        ])

        self.assertNotIn(
            self.overdue.id,
            records.ids,
        )

        self.assertIn(
            self.no_deadline.id,
            records.ids,
        )

        self.assertIn(
            self.cancelled.id,
            records.ids,
        )

    def test_04_boolean_operator_normalization(self):
        Task = self._member_task_model()

        base_domain = [
            ("workspace_id", "=", self.project_a.id),
        ]

        equal_records = Task.search(
            base_domain + [
                ("is_overdue", "=", True),
            ]
        )

        in_records = Task.search(
            base_domain + [
                ("is_overdue", "in", [True]),
            ]
        )

        self.assertEqual(
            equal_records.ids,
            in_records.ids,
        )

        negative_records = Task.search(
            base_domain + [
                ("is_overdue", "not in", [False]),
            ]
        )

        self.assertEqual(
            equal_records.ids,
            negative_records.ids,
        )


    
    def test_05_my_projects(self):
        Workspace = self._as_user(
            self.Workspace,
            self.member,
        )

        projects = Workspace.search([
            ("is_my_project", "=", True),
        ])

        self.assertIn(
            self.project_a.id,
            projects.ids,
        )

        self.assertNotIn(
            self.project_b.id,
            projects.ids,
        )

    def test_06_projects_i_manage(self):
        Workspace = self._as_user(
            self.Workspace,
            self.manager,
        )

        projects = Workspace.search([
            ("is_managed_by_me", "=", True),
        ])

        self.assertIn(
            self.project_a.id,
            projects.ids,
        )

        self.assertNotIn(
            self.project_b.id,
            projects.ids,
        )

        MemberWorkspace = self._as_user(
            self.Workspace,
            self.member,
        )

        self.assertFalse(
            MemberWorkspace.search([
                ("is_managed_by_me", "=", True),
            ])
        )

    def test_07_project_counters(self):
        project = self._as_user(
            self.project_a,
            self.member,
        )

        self.assertEqual(project.task_count, 5)

        self.assertEqual(
            project.root_task_count,
            5,
        )

        self.assertEqual(
            project.completed_task_count,
            0,
        )

        self.assertEqual(
            project.overdue_task_count,
            1,
        )

        self.assertEqual(
            project.due_soon_task_count,
            1,
        )

    def test_08_visible_membership_counter(self):
        project = self._as_user(
            self.project_a,
            self.member,
        )

        Membership = self._as_user(
            self.Membership,
            self.member,
        )

        expected = Membership.search_count([
            ("workspace_id", "=", self.project_a.id),
        ])

        self.assertEqual(
            project.visible_member_count,
            expected,
        )

    def test_09_project_actions(self):
        project = self._as_user(
            self.project_a,
            self.member,
        )

        action = project.action_open_overdue_tasks()

        self.assertEqual(
            action["res_model"],
            "project.task.item",
        )

        records = self._member_task_model().search(
            action["domain"]
        )

        self.assertEqual(
            records.ids,
            [self.overdue.id],
        )

        calendar = (
            project.action_open_task_calendar()
        )

        self.assertEqual(
            calendar["views"][0][1],
            "calendar",
        )

        self.assertIn(
            ("workspace_id", "=", project.id),
            calendar["domain"],
        )


    def test_10_descendant_navigation(self):
        Task = self._as_user(
            self.Task,
            self.manager,
        )

        child = Task.create({
            "name": "Navigation Child",
            "workspace_id": self.project_a.id,
            "parent_task_id": self.overdue.id,
        })

        grandchild = Task.create({
            "name": "Navigation Grandchild",
            "workspace_id": self.project_a.id,
            "parent_task_id": child.id,
        })

        root = self._as_user(
            self.overdue,
            self.member,
        )

        self.assertEqual(
            root.child_task_count,
            1,
        )

        self.assertEqual(
            root.descendant_task_count,
            2,
        )

        action = root.action_open_all_descendants()

        records = self._member_task_model().search(
            action["domain"]
        )

        self.assertEqual(
            set(records.ids),
            {child.id, grandchild.id},
        )

        project_action = root.action_open_project()

        self.assertEqual(
            project_action["res_id"],
            self.project_a.id,
        )

    def test_11_outsider_navigation_denied(self):
        outsider_project = self._as_user(
            self.project_a,
            self.outsider,
        )

        outsider_task = self._as_user(
            self.overdue,
            self.outsider,
        )

        self._reject(
            AccessError,
            outsider_project.action_open_tasks,
        )

        self._reject(
            AccessError,
            outsider_project.action_open_visible_memberships,
        )

        self._reject(
            AccessError,
            outsider_task.action_open_project,
        )

        self._reject(
            AccessError,
            outsider_task.action_open_all_descendants,
        )

        outsider_model = self._as_user(
            self.Task,
            self.outsider,
        )

        records = outsider_model.search([
            ("is_overdue", "=", True),
            ("workspace_id", "=", self.project_a.id),
        ])

        self.assertFalse(records)

    def test_12_membership_revocation_navigation(self):
        member_task = self._as_user(
            self.overdue,
            self.member,
        )

        member_project = self._as_user(
            self.project_a,
            self.member,
        )

        self.assertTrue(
            member_project.is_my_project
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.member.id,
            "Navigation access revocation test",
        )

        self._reject(
            AccessError,
            member_project.action_open_tasks,
        )

        self._reject(
            AccessError,
            member_task.action_open_project,
        )

        Workspace = self._as_user(
            self.Workspace,
            self.member,
        )

        projects = Workspace.search([
            ("is_my_project", "=", True),
        ])

        self.assertNotIn(
            self.project_a.id,
            projects.ids,
        )

        Task = self._member_task_model()

        records = Task.search([
            ("workspace_id", "=", self.project_a.id),
            ("is_overdue", "=", True),
        ])

        self.assertFalse(records)

