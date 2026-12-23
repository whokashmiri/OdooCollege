from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_notification_events",
)
class TestNotificationEvents(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.Task = cls.env[
            "project.task.item"
        ]

        cls.task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "PC92 Protected Task",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([
                    cls.member.id,
                ]),
            ],
        })

    def _project(self):

        return self._as_user(
            self.project_a,
            self.manager,
        )

    def _task(self, user):

        return self._as_user(
            self.task,
            user,
        )

    def _service(self, user):

        return self._as_user(
            self.env[
                "project.notification.service"
            ],
            user,
        )

    def _notifications(
        self,
        event_type,
        *,
        user=None,
        task=None,
    ):

        domain = [
            (
                "workspace_id",
                "=",
                self.project_a.id,
            ),
            (
                "event_type",
                "=",
                event_type,
            ),
        ]

        if user:

            domain.append(
                (
                    "recipient_id",
                    "=",
                    user.id,
                )
            )

        if task:

            domain.append(
                ("task_id", "=", task.id)
            )

        return self.env[
            "project.notification"
        ].sudo().search(domain)

    def _remind(self, tasks, now):

        return self.env[
            "project.notification.service"
        ].sudo()._generate_deadline_notifications(
            tasks,
            now=now,
        )

    def test_01_membership_invitation(self):

        self._project().action_invite_member(
            self.outsider.id,
            "member",
            "Notification invitation test",
        )

        notices = self._notifications(
            "membership_invited",
            user=self.outsider,
        )

        self.assertEqual(len(notices), 1)

        items = self._service(
            self.outsider,
        ).pc_list_notifications()["items"]

        invitations = [
            item
            for item in items
            if (
                item["event_type"]
                == "membership_invited"
            )
        ]

        self.assertEqual(
            len(invitations),
            1,
        )

        self.assertFalse(
            invitations[0]["target"]
        )

    def test_02_membership_lifecycle(self):

        project = self._project()

        existing = self._notifications(
            "membership_activated",
            user=self.member,
        )

        self.assertTrue(existing)

        project.action_suspend_member(
            self.member.id,
            "Notification suspension test",
        )

        suspended = self._notifications(
            "membership_suspended",
            user=self.member,
        )

        self.assertEqual(
            len(suspended),
            1,
        )

        self.assertTrue(
            all(existing.mapped("superseded"))
        )

        project.action_remove_member(
            self.member.id,
            "Notification removal test",
        )

        removed = self._notifications(
            "membership_removed",
            user=self.member,
        )

        self.assertEqual(
            len(removed),
            1,
        )

        self.assertTrue(
            suspended.superseded
        )

    def test_03_initial_assignment(self):

        notices = self._notifications(
            "task_assigned",
            task=self.task,
        )

        self.assertEqual(
            notices.recipient_id.ids,
            [self.member.id],
        )

        self.assertEqual(
            len(notices),
            1,
        )

    def test_04_reassignment_and_noop(self):

        task = self._task(
            self.manager,
        )

        task.write({
            "assigned_user_ids": [
                Command.set([
                    self.manager.id,
                ]),
            ],
        })

        notices = self._notifications(
            "task_reassigned",
            task=self.task,
        )

        self.assertEqual(
            set(notices.recipient_id.ids),
            {
                self.member.id,
                self.manager.id,
            },
        )

        task.write({
            "assigned_user_ids": [
                Command.set([
                    self.manager.id,
                ]),
            ],
        })

        self.assertEqual(
            len(
                self._notifications(
                    "task_reassigned",
                    task=self.task,
                )
            ),
            2,
        )

    def test_05_outsider_cannot_generate_events(self):

        with self.assertRaises(AccessError):

            self._task(
                self.outsider,
            ).write({
                "assigned_user_ids": [
                    Command.set([
                        self.outsider.id,
                    ]),
                ],
            })

        self.assertFalse(
            self._notifications(
                "task_reassigned",
                user=self.outsider,
                task=self.task,
            )
        )

    def test_06_workflow_and_completion(self):

        task = self._task(
            self.manager,
        )

        task.action_transition("to_do")
        task.action_transition("in_progress")
        task.action_transition("in_review")
        task.action_transition("completed")

        state_notices = self._notifications(
            "task_status_changed",
            user=self.member,
            task=self.task,
        )

        completion_notices = (
            self._notifications(
                "task_completed",
                user=self.member,
                task=self.task,
            )
        )

        self.assertEqual(
            len(state_notices),
            3,
        )

        self.assertEqual(
            len(completion_notices),
            1,
        )

        self.assertFalse(
            self._notifications(
                "task_completed",
                user=self.outsider,
                task=self.task,
            )
        )

    def test_07_mentions(self):

        self._task(
            self.manager,
        ).message_post(
            body="Please review the task.",
            mention_partner_ids=[
                self.member.partner_id.id,
            ],
        )

        self.assertEqual(
            len(
                self._notifications(
                    "task_mention",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

        self.assertFalse(
            self._notifications(
                "task_mention",
                user=self.outsider,
                task=self.task,
            )
        )

    def test_08_reply_and_mention_deduplication(self):

        parent = self._task(
            self.member,
        ).message_post(
            body="The work is ready.",
        )

        self._task(
            self.manager,
        ).message_post(
            body="Thank you.",
            parent_id=parent.id,
        )

        self.assertEqual(
            len(
                self._notifications(
                    "task_reply",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

        self._task(
            self.manager,
        ).message_post(
            body="Please proceed.",
            parent_id=parent.id,
            mention_partner_ids=[
                self.member.partner_id.id,
            ],
        )

        self.assertEqual(
            len(
                self._notifications(
                    "task_mention",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

        self.assertEqual(
            len(
                self._notifications(
                    "task_reply",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

    def test_09_upcoming_deadline_idempotency(self):

        now = fields.Datetime.now()

        self._task(self.manager).write({
            "deadline": (
                now + timedelta(days=3)
            ),
        })

        first = self._remind(
            self.task,
            now,
        )

        second = self._remind(
            self.task,
            now,
        )

        self.assertEqual(first, 1)

        self.assertEqual(second, 0)

        self.assertEqual(
            len(
                self._notifications(
                    "deadline_upcoming",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

    def test_10_overdue_deadline_idempotency(self):

        now = fields.Datetime.now()

        self._task(self.manager).write({
            "deadline": (
                now - timedelta(days=2)
            ),
        })

        self.assertEqual(
            self._remind(self.task, now),
            1,
        )

        self.assertEqual(
            self._remind(self.task, now),
            0,
        )

        self.assertEqual(
            len(
                self._notifications(
                    "deadline_overdue",
                    user=self.member,
                    task=self.task,
                )
            ),
            1,
        )

    def test_11_deadline_preferences(self):

        self._service(
            self.member,
        ).pc_set_preferences({
            "notify_deadlines": False,
        })

        now = fields.Datetime.now()

        self._task(self.manager).write({
            "deadline": (
                now + timedelta(days=2)
            ),
        })

        self.assertEqual(
            self._remind(self.task, now),
            0,
        )

    def test_12_terminal_task_no_reminders(self):

        now = fields.Datetime.now()

        task = self._task(self.manager)

        task.write({
            "deadline": (
                now - timedelta(days=1)
            ),
        })

        task.action_transition(
            "cancelled",
        )

        self.assertEqual(
            self._remind(self.task, now),
            0,
        )

    def test_13_membership_revocation(self):

        now = fields.Datetime.now()

        self._task(self.manager).write({
            "deadline": (
                now + timedelta(days=2)
            ),
        })

        self._project().action_remove_member(
            self.member.id,
            "Notification revocation test",
        )

        self.assertEqual(
            self._remind(self.task, now),
            0,
        )

        items = self._service(
            self.member,
        ).pc_list_notifications()["items"]

        self.assertFalse(
            any(
                item["event_type"] in (
                    "task_assigned",
                    "deadline_upcoming",
                    "deadline_overdue",
                )
                for item in items
            )
        )

    def test_14_announcement_recipients(self):

        self._project().action_pc_announce(
            "Please attend the project meeting."
        )

        notices = self._notifications(
            "project_announcement",
        )

        self.assertEqual(
            notices.recipient_id.ids,
            [self.member.id],
        )

    def test_15_unauthorized_announcement(self):

        project = self._as_user(
            self.project_a,
            self.member,
        )

        with self.assertRaises(AccessError):

            project.action_pc_announce(
                "Unauthorized announcement."
            )

        self.assertFalse(
            self._notifications(
                "project_announcement",
            )
        )

    def test_16_private_scheduler_authority(self):

        service = self._service(
            self.member,
        )

        with self.assertRaises(AccessError):

            service._cron_generate_deadline_notifications()