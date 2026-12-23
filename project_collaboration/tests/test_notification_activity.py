from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_notification_activity",
)
class TestNotificationActivity(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        ).create({
            "name": "PC93 Protected Activity Task",
            "workspace_id": cls.project_a.id,
        })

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

    def _deadline(self):

        return fields.Date.to_string(
            fields.Date.today()
            + timedelta(days=3)
        )

    def _schedule(self):

        return self._task(
            self.manager,
        ).pc_schedule_activity(
            self.member.id,
            "Private activity review",
            self._deadline(),
            "Private activity notes",
        )

    def _notices(self, user):

        return self.env[
            "project.notification"
        ].sudo().search([
            ("recipient_id", "=", user.id),
            ("task_id", "=", self.task.id),
            ("event_type", "=", "activity_assigned"),
        ])

    def test_01_activity_assignment_notification(self):

        activity_id = self._schedule()

        self.assertTrue(activity_id)

        self.assertEqual(
            len(self._notices(self.member)),
            1,
        )

        self.assertFalse(
            self._notices(self.outsider)
        )

    def test_02_activity_reassignment(self):

        activity_id = self._schedule()

        task = self._task(
            self.manager,
        )

        task.pc_change_activity(
            activity_id,
            self._deadline(),
            assigned_user_id=self.manager.id,
        )

        self.assertEqual(
            len(self._notices(self.manager)),
            1,
        )

        self.assertEqual(
            len(self._notices(self.member)),
            1,
        )

    def test_03_no_duplicate_on_reschedule(self):

        activity_id = self._schedule()

        task = self._task(
            self.manager,
        )

        task.pc_change_activity(
            activity_id,
            self._deadline(),
            assigned_user_id=self.member.id,
        )

        task.pc_change_activity(
            activity_id,
            self._deadline(),
        )

        self.assertEqual(
            len(self._notices(self.member)),
            1,
        )

    def test_04_unauthorized_activity_assignment(self):

        with self.assertRaises(AccessError):

            self._task(
                self.manager,
            ).pc_schedule_activity(
                self.outsider.id,
                "Unauthorized activity",
                self._deadline(),
            )

        self.assertFalse(
            self._notices(self.outsider)
        )

    def test_05_activity_notification_preferences(self):

        self._service(
            self.member,
        ).pc_set_preferences({
            "notify_task_updates": False,
        })

        activity_id = self._schedule()

        self.assertTrue(activity_id)

        self.assertFalse(
            self._notices(self.member)
        )

    def test_06_activity_notification_revocation(self):

        self._schedule()

        notice = self._notices(
            self.member,
        )

        self.assertEqual(len(notice), 1)

        token = notice.token

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Activity notification revocation",
        )

        service = self._service(
            self.member,
        )

        items = (
            service.pc_list_notifications()
            ["items"]
        )

        self.assertNotIn(
            token,
            [item["token"] for item in items],
        )

        with self.assertRaises(AccessError):

            service.pc_open_notification(
                token,
            )