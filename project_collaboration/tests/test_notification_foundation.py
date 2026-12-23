from odoo.exceptions import (AccessError,ValidationError,)
from unittest.mock import patch
from odoo.tests import HttpCase, tagged
from .membership_common import MembershipFixtureMixin


SERVICE_MODEL = "project.notification.service"

NOTIFICATION_MODEL = "project.notification"

PREFERENCE_MODEL = "project.notification.preference"

TASK_MODEL = "project.task.item"


@tagged(
    "post_install",
    "-at_install",
    "pc_notification_foundation",
)
class TestNotificationFoundation(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.task = cls._as_user(
            cls.env[TASK_MODEL],
            cls.manager,
        ).create({
            "name": "PC91 Notification Foundation Task",
            "workspace_id": cls.project_a.id,
        })


    # ==================================================
    # Test helpers
    # ==================================================

    def _service(self, user, companies=None):

        return self._as_user(
            self.env[SERVICE_MODEL],
            user,
            companies=companies,
        )


    def _emit(
        self,
        recipients,
        source_key,
        event_type="task_assigned",
    ):

        return self.env[
            SERVICE_MODEL
        ].sudo()._emit(
            event_type,
            self.project_a,
            recipients,
            task=self.task,
            source_key=source_key,
        )


    def _items(self, user):

        return self._service(
            user,
        ).pc_list_notifications()["items"]

    def setUp(self):

        super().setUp()

        self.env[
            "project.notification"
        ].sudo().search([
            (
                "workspace_id",
                "in",
                (
                    self.project_a
                    | self.project_b
                ).ids,
            ),
        ]).unlink()

        event_patcher = patch.object(
            type(
                self.env[
                    "project.notification.service"
                ]
            ),
            "_publish_business_event",
            return_value=0,
        )

        event_patcher.start()

        self.addCleanup(
            event_patcher.stop,
        )

    # ==================================================
    # TEST 01
    # Recipient authorization and duplicate prevention
    # ==================================================

    def test_01_authorized_recipients_and_duplicates(self):

        recipients = (
            self.member
            | self.outsider
            | self.foreign_user
            | self.owner
            | self.admin
            | self.client
        )

        created = self._emit(
            recipients,
            "assignment-event-001",
        )

        self.assertEqual(
            created,
            1,
        )

        notifications = self._items(
            self.member,
        )

        self.assertEqual(
            len(notifications),
            1,
        )

        notification = notifications[0]

        self.assertEqual(
            notification["event_type"],
            "task_assigned",
        )

        self.assertEqual(
            notification["task_name"],
            self.task.display_name,
        )

        self.assertFalse(
            notification["is_read"]
        )

        self.assertNotIn(
            "id",
            notification,
        )

        self.assertNotIn(
            "event_key",
            notification,
        )

        for user in (
            self.outsider,
            self.foreign_user,
            self.owner,
            self.admin,
            self.client,
        ):

            with self.subTest(user=user.login):

                self.assertEqual(
                    self._items(user),
                    [],
                )

        # Executing the same event again
        # must not create another notification.

        repeated = self._emit(
            recipients,
            "assignment-event-001",
        )

        self.assertEqual(
            repeated,
            0,
        )

        self.assertEqual(
            len(self._items(self.member)),
            1,
        )


    # ==================================================
    # TEST 02
    # Generic membership notifications
    # ==================================================

    def test_02_membership_event_privacy(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.outsider.id,
            "member",
            "PC91 membership invitation",
        )

        Service = self.env[
            SERVICE_MODEL
        ].sudo()

        created = Service._emit(
            "membership_invited",
            self.project_a,
            self.outsider,
            source_key="invitation-event-001",
        )

        self.assertEqual(
            created,
            1,
        )

        items = self._items(
            self.outsider,
        )

        self.assertEqual(
            len(items),
            1,
        )

        invitation = items[0]

        self.assertEqual(
            invitation["event_type"],
            "membership_invited",
        )

        self.assertIsNone(
            invitation["target"],
        )

        self.assertNotIn(
            "project_name",
            invitation,
        )

        self.assertNotIn(
            "workspace_id",
            invitation,
        )

        self.assertNotIn(
            "task_name",
            invitation,
        )

        # Opening a membership event must not
        # navigate to the underlying project.

        result = self._service(
            self.outsider,
        ).pc_open_notification(
            invitation["token"],
        )

        self.assertFalse(
            result
        )

        project.action_activate_member(
            self.outsider.id,
            "PC91 membership activation",
        )

        Service._emit(
            "membership_activated",
            self.project_a,
            self.outsider,
            source_key="activation-event-001",
        )

        self.assertEqual(
            [
                item["event_type"]
                for item in self._items(
                    self.outsider,
                )
            ],
            ["membership_activated"],
        )

        project.action_remove_member(
            self.outsider.id,
            "PC91 membership removal",
        )

        Service._emit(
            "membership_removed",
            self.project_a,
            self.outsider,
            source_key="removal-event-001",
        )

        items = self._items(
            self.outsider,
        )

        self.assertEqual(
            len(items),
            1,
        )

        self.assertEqual(
            items[0]["event_type"],
            "membership_removed",
        )

        self.assertNotIn(
            "project_name",
            items[0],
        )

        self.assertIsNone(
            items[0]["target"],
        )


    # ==================================================
    # TEST 03
    # Membership revocation and company isolation
    # ==================================================

    def test_03_revocation_and_company_isolation(self):

        self._emit(
            self.member | self.manager,
            "security-event-001",
        )

        member_service = self._service(
            self.member,
        )

        member_token = self._items(
            self.member,
        )[0]["token"]

        manager_token = self._items(
            self.manager,
        )[0]["token"]

        # The member must not open another user's
        # notification, even when both can view the task.

        with self.assertRaises(AccessError):

            member_service.pc_open_notification(
                manager_token,
            )

        # Select only Company B.

        wrong_company = self._service(
            self.member,
            companies=self.company_b,
        )

        self.assertEqual(
            wrong_company.pc_list_notifications()[
                "items"
            ],
            [],
        )

        self.assertEqual(
            wrong_company.pc_get_unread_count(),
            0,
        )

        with self.assertRaises(AccessError):

            wrong_company.pc_open_notification(
                member_token,
            )

        # Revoke membership.

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "PC91 notification revocation",
        )

        self.assertEqual(
            member_service.pc_list_notifications()[
                "items"
            ],
            [],
        )

        self.assertEqual(
            member_service.pc_get_unread_count(),
            0,
        )

        with self.assertRaises(AccessError):

            member_service.pc_mark_read(
                member_token,
            )

        with self.assertRaises(AccessError):

            member_service.pc_open_notification(
                member_token,
            )

        self.assertEqual(
            len(self._items(self.manager)),
            1,
        )

        # The private record remains retained.
        # Only future access has been revoked.

        retained = self.env[
            NOTIFICATION_MODEL
        ].sudo().search([
            ("token", "=", member_token),
        ])

        self.assertTrue(
            retained.exists()
        )


    # ==================================================
    # TEST 04
    # Notification preference isolation
    # ==================================================

    def test_04_notification_preferences(self):

        member_service = self._service(
            self.member,
        )

        preferences = member_service.pc_get_preferences()

        self.assertTrue(
            preferences["notify_task_updates"]
        )

        preferences = member_service.pc_set_preferences({
            "notify_task_updates": False,
        })

        self.assertFalse(
            preferences["notify_task_updates"]
        )

        manager_preferences = self._service(
            self.manager,
        ).pc_get_preferences()

        self.assertTrue(
            manager_preferences[
                "notify_task_updates"
            ]
        )

        # Only the manager should receive this
        # notification because the member opted out.

        created = self._emit(
            self.member | self.manager,
            "preference-event-001",
        )

        self.assertEqual(
            created,
            1,
        )

        self.assertEqual(
            self._items(self.member),
            [],
        )

        self.assertEqual(
            len(self._items(self.manager)),
            1,
        )

        # Deadline preferences remain enabled.

        self.assertEqual(
            self._emit(
                self.member,
                "deadline-event-001",
                event_type="deadline_upcoming",
            ),
            1,
        )

        # Reject attempts to modify another user.

        with self.assertRaises(
            ValidationError,
        ):

            member_service.pc_set_preferences({
                "user_id": self.manager.id,
            })

        # Reject non-Boolean values.

        with self.assertRaises(
            ValidationError,
        ):

            member_service.pc_set_preferences({
                "notify_task_updates": "False",
            })


    # ==================================================
    # TEST 05
    # Pagination, unread counts and secure navigation
    # ==================================================

    def test_05_notification_inbox_lifecycle(self):

        for index in range(3):

            self._emit(
                self.member,
                f"inbox-event-{index}",
            )

        service = self._service(
            self.member,
        )

        self.assertEqual(
            service.pc_get_unread_count(),
            3,
        )

        first_page = service.pc_list_notifications(
            limit=1,
        )

        self.assertEqual(
            len(first_page["items"]),
            1,
        )

        self.assertTrue(
            first_page["next_cursor"]
        )

        second_page = service.pc_list_notifications(
            limit=1,
            cursor=first_page["next_cursor"],
        )

        first_token = first_page["items"][0]["token"]

        second_token = second_page["items"][0]["token"]

        self.assertNotEqual(
            first_token,
            second_token,
        )

        action = service.pc_open_notification(
            first_token,
        )

        self.assertEqual(
            action["res_model"],
            TASK_MODEL,
        )

        self.assertEqual(
            action["res_id"],
            self.task.id,
        )

        self.assertEqual(
            service.pc_get_unread_count(),
            2,
        )

        service.pc_mark_read(first_token)

        # Reading the same notification again
        # must not change the unread count.

        self.assertEqual(
            service.pc_get_unread_count(),
            2,
        )

        unread = service.pc_list_notifications(
            unread_only=True,
        )

        self.assertEqual(
            len(unread["items"]),
            2,
        )

        self.assertNotIn(
            first_token,
            [
                item["token"]
                for item in unread["items"]
            ],
        )

        for invalid_limit in (
            0,
            -1,
            101,
            True,
        ):

            with self.subTest(limit=invalid_limit):

                with self.assertRaises(
                    ValidationError,
                ):

                    service.pc_list_notifications(
                        limit=invalid_limit,
                    )


    # ==================================================
    # TEST 06
    # Direct storage model operations are denied
    # ==================================================

    def test_06_direct_storage_access_denied(self):

        self._emit(
            self.member,
            "storage-event-001",
        )

        notification = self.env[
            NOTIFICATION_MODEL
        ].sudo().search([
            (
                "recipient_id",
                "=",
                self.member.id,
            ),
        ], limit=1)

        self.assertTrue(
            notification
        )

        Notification = self._as_user(
            self.env[NOTIFICATION_MODEL],
            self.member,
        )

        record = Notification.browse(
            notification.id,
        )

        with self.assertRaises(AccessError):

            Notification.search([])

        with self.assertRaises(AccessError):

            record.read(["token"])

        with self.assertRaises(AccessError):

            record.write({
                "recipient_id": self.manager.id,
            })

        with self.assertRaises(AccessError):

            record.unlink()

        with self.assertRaises(AccessError):

            Notification.create({
                "recipient_id": self.member.id,
                "workspace_id": self.project_a.id,
                "task_id": self.task.id,
                "event_type": "task_assigned",
                "event_key": "unauthorized-event",
                "token": "a" * 32,
            })

        Preference = self._as_user(
            self.env[PREFERENCE_MODEL],
            self.member,
        )

        with self.assertRaises(AccessError):

            Preference.search([])

        with self.assertRaises(AccessError):

            Preference.create({
                "user_id": self.manager.id,
            })

        # Even a direct server-side call under
        # an ordinary user's environment is denied.

        with self.assertRaises(AccessError):

            self._service(
                self.member,
            )._emit(
                "task_assigned",
                self.project_a,
                self.member,
                task=self.task,
                source_key="unauthorized-emission",
            )


    # ==================================================
    # TEST 07
    # Actual HTTP/RPC service authorization
    # ==================================================

    def test_07_http_rpc_notification_security(self):

        self._emit(
            self.member | self.manager,
            "rpc-event-001",
        )

        manager_token = self._items(
            self.manager,
        )[0]["token"]

        self.authenticate(
            self.member.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            self.member.id,
        )

        def rpc(
            model,
            method,
            args=None,
        ):

            response = self.url_open(
                "/web/dataset/call_kw",
                json=self.build_rpc_payload({
                    "model": model,
                    "method": method,
                    "args": args or [],
                    "kwargs": {},
                }),
            )

            self.assertEqual(
                response.status_code,
                200,
                response.text,
            )

            return response.json()

        def ok(response):

            self.assertNotIn(
                "error",
                response,
                response,
            )

            self.assertIn(
                "result",
                response,
            )

            return response["result"]

        def denied(response):

            self.assertIn(
                "error",
                response,
            )

            self.assertEqual(
                response["error"].get(
                    "data", {}
                ).get("name"),
                "odoo.exceptions.AccessError",
                response,
            )

            self.assertNotIn(
                "result",
                response,
            )

        items = ok(
            rpc(
                SERVICE_MODEL,
                "pc_list_notifications",
            )
        )["items"]

        self.assertEqual(
            len(items),
            1,
        )

        member_token = items[0]["token"]

        denied(
            rpc(
                SERVICE_MODEL,
                "pc_open_notification",
                [manager_token],
            )
        )

        denied(
            rpc(
                NOTIFICATION_MODEL,
                "search_read",
                [[]],
            )
        )

        denied(
            rpc(
                SERVICE_MODEL,
                "_notification_storage",
            )
        )

        denied(
            rpc(
                SERVICE_MODEL,
                "_emit",
            )
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "PC91 existing session revocation",
        )

        # Do not authenticate again.

        self.assertEqual(
            ok(
                rpc(
                    SERVICE_MODEL,
                    "pc_list_notifications",
                )
            )["items"],
            [],
        )

        self.assertEqual(
            ok(
                rpc(
                    SERVICE_MODEL,
                    "pc_get_unread_count",
                )
            ),
            0,
        )

        denied(
            rpc(
                SERVICE_MODEL,
                "pc_open_notification",
                [member_token],
            )
        )