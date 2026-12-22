import base64
import json

from odoo import fields

from odoo.exceptions import AccessError

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


TASK_MODEL = "project.task.item"


@tagged(
    "post_install",
    "-at_install",
    "pc_phase08_final_acceptance",
)
class TestPhase08FinalAcceptance(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.channel = cls.env[
            "discuss.channel"
        ].sudo().search([
            ("workspace_id", "=", cls.project_a.id),
        ])

        assert len(cls.channel) == 1

        cls.task = cls._as_user(
            cls.env[TASK_MODEL],
            cls.manager,
        ).create({
            "name": "Phase 08 Final Acceptance Task",
            "workspace_id": cls.project_a.id,
        })

        cls.channel_message = cls._as_user(
            cls.channel,
            cls.manager,
        ).message_post(
            body="PC836-PROTECTED-PROJECT-MESSAGE",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        cls.task_message = cls._as_user(
            cls.task,
            cls.manager,
        ).message_post(
            body="PC836-PROTECTED-TASK-MESSAGE",
            mention_partner_ids=[
                cls.member.partner_id.id,
            ],
        )

        cls.deadline = fields.Date.to_string(
            fields.Date.today(),
        )

        cls.activity_summary = (
            "PC836-PROTECTED-ACTIVITY-SUMMARY"
        )

        cls.activity_id = cls._as_user(
            cls.task,
            cls.manager,
        ).pc_schedule_activity(
            cls.member.id,
            cls.activity_summary,
            cls.deadline,
            "",
        )


    # -------------------------------------------------
    # HTTP and RPC helpers
    # -------------------------------------------------

    def _login(self, user):

        self.authenticate(
            user.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )


    def _json(self, route, params):

        response = self.url_open(
            route,
            json=self.build_rpc_payload(params),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()


    def _rpc(
        self,
        model,
        method,
        args,
        kwargs=None,
    ):

        return self._json(
            "/web/dataset/call_kw",
            {
                "model": model,
                "method": method,
                "args": args,
                "kwargs": kwargs or {},
            },
        )


    def _ok(self, response):

        self.assertNotIn(
            "error",
            response,
            response,
        )

        self.assertIn(
            "result",
            response,
            response,
        )

        return response["result"]


    def _denied(self, response):

        self.assertIn(
            "error",
            response,
            response,
        )

        self.assertIn(
            response["error"].get(
                "data", {}
            ).get("name"),
            (
                "odoo.exceptions.AccessError",
                "werkzeug.exceptions.NotFound",
            ),
            response,
        )

        self.assertNotIn(
            "result",
            response,
            response,
        )


    def _history(self, model, record_id):

        return self._json(
            "/mail/thread/messages",
            {
                "thread_model": model,
                "thread_id": record_id,
                "fetch_params": {},
            },
        )


    def _channel_history(self):

        return self._history(
            "discuss.channel",
            self.channel.id,
        )


    def _task_history(self):

        return self._history(
            TASK_MODEL,
            self.task.id,
        )


    def _activity_panel(self):

        return self._rpc(
            TASK_MODEL,
            "pc_activity_panel",
            [[self.task.id]],
        )


    def _mentions(self):

        return self._json(
            "/project_collaboration/task/mention/suggestions",
            {
                "task_id": self.task.id,
                "search": "",
                "limit": 8,
            },
        )


    # -------------------------------------------------
    # TEST 01
    # Integrated membership revocation
    # -------------------------------------------------

    def test_01_integrated_membership_revocation(self):

        self._login(self.member)

        channel_history = self._ok(
            self._channel_history()
        )

        self.assertIn(
            self.channel_message.id,
            channel_history["messages"],
        )

        task_history = self._ok(
            self._task_history()
        )

        self.assertIn(
            self.task_message.id,
            task_history["messages"],
        )

        activities = self._ok(
            self._activity_panel()
        )

        self.assertIn(
            self.activity_id,
            [
                activity["id"]
                for activity in activities["activities"]
            ],
        )

        mentions = self._ok(
            self._mentions()
        )

        self.assertIn(
            self.manager.partner_id.id,
            [
                candidate["id"]
                for candidate in mentions
            ],
        )

        # Remove membership while the member remains
        # authenticated.

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Phase 08 integrated revocation",
        )

        # Do not authenticate again.

        self._denied(
            self._channel_history()
        )

        self._denied(
            self._task_history()
        )

        self._denied(
            self._activity_panel()
        )

        self._denied(
            self._mentions()
        )

        self._denied(
            self._rpc(
                TASK_MODEL,
                "pc_complete_activity",
                [
                    [self.task.id],
                    self.activity_id,
                    "Completion after revocation",
                ],
            )
        )

        self.env.invalidate_all()

        channel_membership = self.env[
            "discuss.channel.member"
        ].sudo().search([
            ("channel_id", "=", self.channel.id),
            (
                "partner_id",
                "=",
                self.member.partner_id.id,
            ),
        ])

        self.assertFalse(
            channel_membership
        )

        activity = self.env[
            "mail.activity"
        ].sudo().with_context(
            active_test=False,
        ).browse(
            self.activity_id,
        )

        self.assertFalse(
            activity.active
        )

        self.assertEqual(
            activity.pc_lifecycle_state,
            "cancelled",
        )

        # Retained history remains available
        # to the authorized manager.

        self._login(self.manager)

        self.assertIn(
            self.channel_message.id,
            self._ok(
                self._channel_history()
            )["messages"],
        )

        self.assertIn(
            self.task_message.id,
            self._ok(
                self._task_history()
            )["messages"],
        )

        panel = self._ok(
            self._activity_panel()
        )

        retained_activity = next(
            row
            for row in panel["activities"]
            if row["id"] == self.activity_id
        )

        self.assertEqual(
            retained_activity["status"],
            "cancelled",
        )

        self.assertNotIn(
            self.member.partner_id.id,
            [
                candidate["id"]
                for candidate in self._ok(
                    self._mentions()
                )
            ],
        )


    # -------------------------------------------------
    # TEST 02
    # Cross-company context isolation
    # -------------------------------------------------

    def test_02_cross_company_context_isolation(self):

        self._login(self.member)

        # Establish authorized access first.

        self._ok(
            self._activity_panel()
        )

        # This user belongs to both companies.
        # Select only company B in the RPC context.

        wrong_company_context = {
            "allowed_company_ids": [
                self.company_b.id,
            ],
        }

        self._denied(
            self._rpc(
                TASK_MODEL,
                "pc_activity_panel",
                [[self.task.id]],
                {
                    "context": wrong_company_context,
                },
            )
        )

        self._denied(
            self._rpc(
                TASK_MODEL,
                "pc_schedule_activity",
                [
                    [self.task.id],
                    self.member.id,
                    "Wrong company activity",
                    self.deadline,
                    "",
                ],
                {
                    "context": wrong_company_context,
                },
            )
        )

        protected_messages = [
            self.channel_message.id,
            self.task_message.id,
        ]

        result = self._ok(
            self._rpc(
                "mail.message",
                "search_read",
                [
                    [
                        (
                            "id",
                            "in",
                            protected_messages,
                        ),
                    ],
                ],
                {
                    "fields": ["id"],
                    "context": wrong_company_context,
                },
            )
        )

        self.assertEqual(
            result,
            [],
        )


    # -------------------------------------------------
    # TEST 03
    # Generic native activity controller isolation
    # -------------------------------------------------

def test_03_native_activity_controller_isolation(self):

    for user in (
        self.member,
        self.outsider,
    ):

        with self.subTest(user=user.login):

            self._login(user)

            fetch_params = [
                [
                    "mail.thread",
                    {
                        "thread_model": TASK_MODEL,
                        "thread_id": self.task.id,
                        "request_list": [
                            "activities",
                        ],
                    },
                ],
                "systray_get_activities",
            ]

            for route in (
                "/mail/data",
                "/mail/action",
            ):

                with self.subTest(route=route):

                    # Protected generic activity requests
                    # must be rejected completely.

                    response = self._json(
                        route,
                        {
                            "fetch_params": fetch_params,
                        },
                    )

                    self._denied(response)

                    self.assertEqual(
                        response["error"]["data"]["name"],
                        "werkzeug.exceptions.NotFound",
                    )

                    # Ordinary native activity counter
                    # requests must continue functioning.

                    result = self._ok(
                        self._json(
                            route,
                            {
                                "fetch_params": [
                                    "systray_get_activities",
                                ],
                            },
                        )
                    )

                    serialized = json.dumps(result)

                    self.assertIn(
                        "activityGroups",
                        serialized,
                    )

                    self.assertNotIn(
                        self.activity_summary,
                        serialized,
                    )

                    self.assertNotIn(
                        TASK_MODEL,
                        serialized,
                    )

                    activity_rows = result.get(
                        "mail.activity",
                        [],
                    )

                    self.assertNotIn(
                        self.activity_id,
                        [
                            row.get("id")
                            for row in activity_rows
                        ],
                    )

            # Direct native activity completion
            # must remain prohibited.

            self._denied(
                self._rpc(
                    "mail.activity",
                    "action_feedback",
                    [
                        [self.activity_id],
                        "Unauthorized native completion",
                    ],
                )
            )

    # Verify that rejected requests did not
    # modify the protected activity.

    self.env.invalidate_all()

    activity = self.env[
        "mail.activity"
    ].sudo().browse(
        self.activity_id,
    )

    self.assertTrue(
        activity.active
    )

    self.assertEqual(
        activity.pc_lifecycle_state,
        "pending",
    )
    # -------------------------------------------------
    # TEST 04
    # Activity attachment boundary
    # -------------------------------------------------

    def test_04_activity_attachment_boundary(self):

        Attachment = self.env[
            "ir.attachment"
        ].sudo()

        values = {
            "name": "PC836-activity-attachment.txt",
            "type": "binary",
            "datas": base64.b64encode(
                b"Phase 08 attachment boundary"
            ).decode("ascii"),
            "res_model": "mail.activity",
            "res_id": self.activity_id,
        }

        # Direct RPC must not create the attachment.

        self._login(self.member)

        self._denied(
            self._rpc(
                "ir.attachment",
                "create",
                [values],
            )
        )

        # Privileged creation must not bypass
        # the model-level boundary.

        with self.assertRaises(
            AccessError
        ), self.env.cr.savepoint():

            Attachment.create(values)

        # Context defaults must not bypass the guard.

        default_values = {
            key: value
            for key, value in values.items()
            if key not in (
                "res_model",
                "res_id",
            )
        }

        with self.assertRaises(
            AccessError
        ), self.env.cr.savepoint():

            Attachment.with_context(
                default_res_model="mail.activity",
                default_res_id=self.activity_id,
            ).create(default_values)

        # Verify compatibility with ordinary
        # native Odoo activities.

        ordinary_activity = self.env[
            "mail.activity"
        ].sudo().with_context(
            mail_activity_quick_update=True,
        ).create({
            "activity_type_id": self.env.ref(
                "mail.mail_activity_data_todo"
            ).id,

            "res_model_id": self.env[
                "ir.model"
            ]._get_id("res.partner"),

            "res_id": self.member.partner_id.id,

            "user_id": self.member.id,

            "summary": "Ordinary native activity",

            "date_deadline": self.deadline,
        })

        ordinary_attachment = Attachment.create({
            **values,
            "res_id": ordinary_activity.id,
        })

        self.assertTrue(
            ordinary_attachment.exists()
        )

        # An ordinary attachment cannot be
        # moved onto a protected task activity.

        with self.assertRaises(
            AccessError
        ), self.env.cr.savepoint():

            ordinary_attachment.write({
                "res_id": self.activity_id,
            })

        self.assertEqual(
            ordinary_attachment.res_id,
            ordinary_activity.id,
        )

        # Verify no protected activity attachment
        # was created by the rejected operations.

        self.assertFalse(
            Attachment.search([
                ("res_model", "=", "mail.activity"),
                ("res_id", "=", self.activity_id),
            ])
        )


    # -------------------------------------------------
    # TEST 05
    # Task follower and delivery isolation
    # -------------------------------------------------

    def test_05_task_notification_isolation(self):

        Followers = self.env[
            "mail.followers"
        ].sudo()

        Notifications = self.env[
            "mail.notification"
        ].sudo()

        Mail = self.env[
            "mail.mail"
        ].sudo()

        self.assertFalse(
            Followers.search([
                ("res_model", "=", TASK_MODEL),
                ("res_id", "=", self.task.id),
            ])
        )

        task_message_ids = self.env[
            "mail.message"
        ].sudo().search([
            ("model", "=", TASK_MODEL),
            ("res_id", "=", self.task.id),
        ]).ids

        self.assertTrue(
            task_message_ids
        )

        self.assertFalse(
            Notifications.search([
                (
                    "mail_message_id",
                    "in",
                    task_message_ids,
                ),
            ])
        )

        self.assertFalse(
            Mail.search([
                (
                    "mail_message_id",
                    "in",
                    task_message_ids,
                ),
            ])
        )

        # The mention still exists in authorized
        # task discussion history.

        self._login(self.member)

        history = self._ok(
            self._task_history()
        )

        mentions = history["task_mentions"][
            str(self.task_message.id)
        ]

        self.assertIn(
            self.member.partner_id.id,
            [
                mention["id"]
                for mention in mentions
            ],
        )