from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_task_communication_security")
class TestTaskCommunicationSecurity(MembershipFixtureMixin, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Task = cls._as_user(cls.env["project.task.item"], cls.manager)
        cls.task = Task.create({
            "name": "PC83 task collaboration authorization fixture",
            "workspace_id": cls.project_a.id,
        })

    def test_01_active_manager_read_and_post(self):
        task = self._as_user(self.task, self.manager)
        self.assertTrue(task._pc_require_task_communication_access())
        self.assertTrue(
            task._pc_require_task_communication_access(posting=True)
        )

    def test_02_unassigned_active_member_read_and_post(self):
        task = self._as_user(self.task, self.member)
        self.assertNotIn(
            self.member.id, self.task.sudo().assigned_user_ids.ids
        )
        self.assertTrue(task._pc_require_task_communication_access())
        self.assertTrue(
            task._pc_require_task_communication_access(posting=True)
        )
        # Discussion participation does not grant operational task edits.
        with self.assertRaises(AccessError):
            task.write({"actual_hours": 1.0})

    def test_03_nonmember_and_owner_denied_even_with_sudo(self):
        for user in (self.outsider, self.owner):
            for posting in (False, True):
                for elevate in (False, True):
                    with self.subTest(
                        user=user.id, posting=posting, elevate=elevate
                    ):
                        task = self._as_user(self.task, user).sudo(elevate)
                        with self.assertRaises(AccessError):
                            task._pc_require_task_communication_access(
                                posting=posting
                            )

    def test_04_suspension_rechecks_same_recordset(self):
        task = self._as_user(self.task, self.member)
        self.assertTrue(task._pc_require_task_communication_access())
        self._as_user(
            self.project_a, self.manager
        ).action_suspend_member(
            self.member.id, "PC83 task communication revocation"
        )
        for posting in (False, True):
            with self.subTest(posting=posting):
                with self.assertRaises(AccessError):
                    task._pc_require_task_communication_access(
                        posting=posting
                    )

    def test_05_cancelled_task_history_read_only(self):
        self._as_user(
            self.task, self.manager
        ).action_transition("cancelled")
        for user in (self.manager, self.member):
            task = self._as_user(self.task, user)
            with self.subTest(user=user.id):
                self.assertTrue(task._pc_require_task_communication_access())
                with self.assertRaises(AccessError):
                    task._pc_require_task_communication_access(posting=True)

    def test_06_missing_or_empty_task_denied(self):
        Task = self._as_user(self.env["project.task.item"], self.manager)
        # -(existing id) cannot be a persisted ORM record ID.
        for task in (Task.browse(), Task.browse(-self.task.id)):
            for posting in (False, True):
                with self.subTest(task_ids=task.ids, posting=posting):
                    with self.assertRaises(AccessError):
                        task._pc_require_task_communication_access(
                            posting=posting
                        )
