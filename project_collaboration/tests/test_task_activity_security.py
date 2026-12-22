from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_task_activity_security",
)
class TestTaskActivitySecurity(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls.env["project.task.item"]

        cls.task = cls._as_user(
            Task,
            cls.manager,
        ).create({
            "name": "Protected Activity Task",
            "workspace_id": cls.project_a.id,
        })

        cls.foreign_task = cls._as_user(
            Task,
            cls.second_manager,
        ).create({
            "name": "Foreign Activity Task",
            "workspace_id": cls.project_b.id,
        })

        cls.deadline = fields.Date.to_string(
            fields.Date.today()
        )

    def _task_as(self, user):

        return self._as_user(
            self.task,
            user,
        )

    def _schedule(self, actor, assignee=None):

        activity_id = self._task_as(
            actor,
        ).pc_schedule_activity(
            assigned_user_id=(assignee or actor).id,
            summary="Review project documents",
            date_deadline=self.deadline,
            note="Verify all documents.",
        )

        return self.env[
            "mail.activity"
        ].sudo().browse(activity_id)

    def test_01_authorized_native_creation(self):

        activity = self._schedule(
            self.manager,
            self.member,
        )

        self.assertEqual(
            activity.res_model,
            "project.task.item",
        )

        self.assertEqual(
            activity.res_id,
            self.task.id,
        )

        self.assertEqual(
            activity.pc_workspace_id,
            self.project_a,
        )

        self.assertEqual(
            activity.user_id,
            self.member,
        )

        self.assertEqual(
            activity.pc_lifecycle_state,
            "pending",
        )

        followers = self.env[
            "mail.followers"
        ].sudo().search([
            ("res_model", "=", "project.task.item"),
            ("res_id", "=", self.task.id),
        ])

        self.assertFalse(followers)

    def test_02_member_self_assignment(self):

        activity = self._schedule(self.member)

        self.assertEqual(
            activity.user_id,
            self.member,
        )

        with self.assertRaises(AccessError):

            self._schedule(
                self.member,
                self.manager,
            )

    def test_03_unauthorized_assignees(self):

        for user in (
            self.outsider,
            self.foreign_user,
            self.second_manager,
            self.client,
        ):

            with self.subTest(user=user.login):

                with self.assertRaises(AccessError):

                    self._schedule(
                        self.manager,
                        user,
                    )

    def test_04_unauthorized_activity_access(self):

        activity = self._schedule(self.member)

        for user in (
            self.outsider,
            self.foreign_user,
            self.second_manager,
            self.client,
        ):

            with self.subTest(user=user.login):

                with self.assertRaises(AccessError):

                    self._task_as(
                        user,
                    ).pc_list_activities()

                with self.assertRaises(AccessError):

                    self._as_user(
                        activity,
                        user,
                    ).read(["summary"])

                with self.assertRaises(AccessError):

                    self._schedule(user)

    def test_05_direct_native_operations_denied(self):

        activity = self._schedule(self.member)

        with self.assertRaises(AccessError):

            activity.sudo().write({
                "user_id": self.outsider.id,
            })

        with self.assertRaises(AccessError):

            activity.sudo().unlink()

        with self.assertRaises(AccessError):

            activity.sudo().action_feedback()

        with self.assertRaises(AccessError):

            activity.sudo().action_notify()

        with self.assertRaises(AccessError):

            self.env["mail.activity"].sudo().create({
                "res_model_id": self.env["ir.model"]._get(
                    "project.task.item"
                ).id,
                "res_id": self.task.id,
                "user_id": self.member.id,
                "activity_type_id": self.env.ref(
                    "mail.mail_activity_data_todo"
                ).id,
                "summary": "Unauthorized direct activity",
                "date_deadline": self.deadline,
            })

    def test_06_authorized_completion(self):

        activity = self._schedule(self.member)

        with self.assertRaises(AccessError):

            self._task_as(
                self.manager,
            ).pc_complete_activity(activity.id)

        result = self._task_as(
            self.member,
        ).pc_complete_activity(
            activity.id,
            feedback="Documents reviewed.",
        )

        self.assertTrue(result)

        self.assertFalse(activity.active)

        self.assertEqual(
            activity.pc_lifecycle_state,
            "completed",
        )

        self.assertEqual(
            activity.pc_activity_actor_id,
            self.member,
        )

        history = self._task_as(
            self.manager,
        ).pc_list_activities()

        self.assertIn(
            activity.id,
            [item["id"] for item in history],
        )

    def test_07_membership_revocation(self):

        activity = self._schedule(self.member)

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "Activity revocation test",
        )

        self.assertFalse(activity.active)

        self.assertEqual(
            activity.pc_lifecycle_state,
            "cancelled",
        )

        with self.assertRaises(AccessError):

            self._task_as(
                self.member,
            ).pc_list_activities()

        with self.assertRaises(AccessError):

            self._task_as(
                self.member,
            ).pc_complete_activity(activity.id)

    def test_08_cross_task_activity_denied(self):

        activity = self._schedule(self.member)

        foreign_task = self._as_user(
            self.foreign_task,
            self.second_manager,
        )

        with self.assertRaises(AccessError):

            foreign_task.pc_complete_activity(activity.id)

    def test_09_terminal_task_activity_policy(self):

        activity = self._schedule(self.member)

        self._task_as(
            self.manager,
        ).action_transition("cancelled")

        self.assertFalse(activity.active)

        self.assertEqual(
            activity.pc_lifecycle_state,
            "cancelled",
        )

        with self.assertRaises(AccessError):

            self._schedule(self.manager)

    def test_10_generic_native_activity_compatibility(self):

        activity = self.env["mail.activity"].sudo().create({
            "summary": "Ordinary native activity",
            "activity_type_id": self.env.ref(
                "mail.mail_activity_data_todo"
            ).id,
            "user_id": self.env.uid,
            "date_deadline": self.deadline,
        })

        self.assertTrue(activity.exists())

        self.assertFalse(activity.pc_workspace_id)

        activity.write({
            "summary": "Updated ordinary activity",
        })

        self.assertEqual(
            activity.summary,
            "Updated ordinary activity",
        )