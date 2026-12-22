from unittest.mock import patch

from odoo import fields

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


TASK_MODEL = "project.task.item"


@tagged(
    "post_install",
    "-at_install",
    "pc_task_activity_integration",
)
class TestTaskActivityIntegration(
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
            "name": "PC835 Activity Integration Task",
            "workspace_id": cls.project_a.id,
        })

        cls.deadline = fields.Date.to_string(
            fields.Date.today(),
        )


    def _login(self, user):

        self.authenticate(
            user.login,
            "pc4-test-password",
        )

        self.assertEqual(
            self.session.uid,
            user.id,
        )


    def _rpc(
        self,
        model,
        method,
        args,
        kwargs=None,
    ):

        response = self.url_open(
            "/web/dataset/call_kw",
            json=self.build_rpc_payload({
                "model": model,
                "method": method,
                "args": args,
                "kwargs": kwargs or {},
            }),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()


    def _task_rpc(self, method, *args):

        return self._rpc(
            TASK_MODEL,
            method,
            [
                [self.task.id],
                *args,
            ],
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
        )

        return response["result"]


    def _denied(self, response):

        self.assertIn(
            "error",
            response,
            response,
        )

        self.assertNotIn(
            "result",
            response,
        )


    def _schedule(
        self,
        actor,
        assignee,
        summary="PC835 Protected Activity",
    ):

        return self._as_user(
            self.task,
            actor,
        ).pc_schedule_activity(
            assignee.id,
            summary,
            self.deadline,
            "",
        )


    def _activity(self, activity_id):

        self.env.invalidate_all()

        return self.env[
            "mail.activity"
        ].sudo().with_context(
            active_test=False,
        ).browse(activity_id)


    # -------------------------------------------------
    # TEST 01
    # Authorized lifecycle operations over actual RPC
    # -------------------------------------------------

    def test_01_role_lifecycle(self):

        self._login(self.manager)

        panel = self._ok(
            self._task_rpc("pc_activity_panel")
        )

        candidates = {
            item["id"]
            for item in panel["assignees"]
        }

        self.assertTrue(panel["is_manager"])

        self.assertIn(
            self.member.id,
            candidates,
        )

        self.assertNotIn(
            self.outsider.id,
            candidates,
        )

        activity_id = self._ok(
            self._task_rpc(
                "pc_schedule_activity",
                self.member.id,
                "PC835 RPC Lifecycle",
                self.deadline,
                "",
            )
        )

        # Manager cannot complete another user's activity.

        self._denied(
            self._task_rpc(
                "pc_complete_activity",
                activity_id,
                "Unauthorized completion",
            )
        )

        self._login(self.member)

        panel = self._ok(
            self._task_rpc("pc_activity_panel")
        )

        self.assertFalse(
            panel["is_manager"]
        )

        self.assertEqual(
            {
                item["id"]
                for item in panel["assignees"]
            },
            {self.member.id},
        )

        # Member cannot reassign an activity.

        self._denied(
            self._task_rpc(
                "pc_change_activity",
                activity_id,
                self.deadline,
                self.manager.id,
            )
        )

        # Member can reschedule their own activity.

        self._ok(
            self._task_rpc(
                "pc_change_activity",
                activity_id,
                fields.Date.to_string(
                    fields.Date.add(
                        fields.Date.today(),
                        days=2,
                    )
                ),
                None,
            )
        )

        self._login(self.manager)

        # Manager can reassign it to themselves.

        self._ok(
            self._task_rpc(
                "pc_change_activity",
                activity_id,
                self.deadline,
                self.manager.id,
            )
        )

        self.assertEqual(
            self._activity(activity_id).user_id,
            self.manager,
        )

        # The assigned manager can now complete it.

        self._ok(
            self._task_rpc(
                "pc_complete_activity",
                activity_id,
                "Verified successfully",
            )
        )

        activity = self._activity(activity_id)

        self.assertFalse(activity.active)

        self.assertEqual(
            activity.pc_lifecycle_state,
            "completed",
        )

        # Verify cancellation through RPC.

        cancelled_id = self._ok(
            self._task_rpc(
                "pc_schedule_activity",
                self.manager.id,
                "PC835 Cancel Activity",
                self.deadline,
                "",
            )
        )

        self._ok(
            self._task_rpc(
                "pc_cancel_activity",
                cancelled_id,
                "No longer required",
            )
        )

        self.assertEqual(
            self._activity(
                cancelled_id
            ).pc_lifecycle_state,
            "cancelled",
        )


    # -------------------------------------------------
    # TEST 02
    # Direct RPC protection and session revocation
    # -------------------------------------------------

    def test_02_direct_rpc_and_revocation(self):

        activity_id = self._schedule(
            self.member,
            self.member,
        )

        self._login(self.member)

        panel = self._ok(
            self._task_rpc("pc_activity_panel")
        )

        self.assertIn(
            activity_id,
            [
                row["id"]
                for row in panel["activities"]
            ],
        )

        # Even a member must not read protected activity
        # records through unrestricted native RPC.

        result = self._ok(
            self._rpc(
                "mail.activity",
                "search_read",
                [
                    [
                        ("id", "=", activity_id),
                    ],
                ],
                {
                    "fields": [
                        "summary",
                        "user_id",
                    ],
                },
            )
        )

        self.assertEqual(result, [])

        self._denied(
            self._rpc(
                "mail.activity",
                "read",
                [
                    [activity_id],
                    ["summary"],
                ],
            )
        )

        self._denied(
            self._rpc(
                "mail.activity",
                "write",
                [
                    [activity_id],
                    {
                        "summary": "Unauthorized edit",
                    },
                ],
            )
        )

        # A non-member cannot open the activity panel.

        self._login(self.outsider)

        self._denied(
            self._task_rpc("pc_activity_panel")
        )

        # Restore the authorized session.

        self._login(self.member)

        self._ok(
            self._task_rpc("pc_activity_panel")
        )

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "PC835 activity revocation",
        )

        # Do not authenticate again.
        # Existing session authorization must be revoked.

        self._denied(
            self._task_rpc("pc_activity_panel")
        )

        self._denied(
            self._task_rpc(
                "pc_complete_activity",
                activity_id,
                "Completion after removal",
            )
        )

        activity = self._activity(activity_id)

        self.assertFalse(activity.active)

        self.assertEqual(
            activity.pc_lifecycle_state,
            "cancelled",
        )


    # -------------------------------------------------
    # TEST 03
    # Native systray and bus isolation
    # -------------------------------------------------

    def test_03_native_notification_isolation(self):

        users = self._as_user(
            self.env["res.users"],
            self.member,
        )

        before = users._get_activity_groups()

        Bus = type(self.env["bus.bus"])

        with patch.object(
            Bus,
            "_sendone",
            autospec=True,
        ) as mocked_send:

            activity_id = self._schedule(
                self.manager,
                self.member,
            )

            for call in mocked_send.call_args_list:

                args = call.args

                event = (
                    args[2]
                    if len(args) > 2
                    else call.kwargs.get(
                        "notification_type"
                    )
                )

                self.assertNotEqual(
                    event,
                    "mail.activity/updated",
                )

        after = users._get_activity_groups()

        before_counts = {
            group.get("model"):
                group.get("total_count")
            for group in before
        }

        after_counts = {
            group.get("model"):
                group.get("total_count")
            for group in after
        }

        self.assertEqual(
            before_counts,
            after_counts,
        )

        self.assertNotIn(
            TASK_MODEL,
            after_counts,
        )

        self.assertTrue(
            self._activity(activity_id).exists()
        )


    # -------------------------------------------------
    # TEST 04
    # Real browser creation and completion
    # -------------------------------------------------

    def test_04_browser_activity_lifecycle(self):

        action = self.env.ref(
            "project_collaboration.action_project_task_items"
        )

        url = (
            f"/odoo/action-{action.id}/"
            f"{self.task.id}"
        )

        js = """
        (async () => {

            async function waitFor(predicate, description) {

                const deadline = Date.now() + 20000;

                while (Date.now() < deadline) {

                    const value = predicate();

                    if (value) {
                        return value;
                    }

                    await new Promise(
                        resolve => setTimeout(resolve, 100)
                    );
                }

                throw new Error(
                    "Timeout: " + description
                );
            }


            function fill(element, value) {

                element.value = value;

                element.dispatchEvent(
                    new Event("input", {
                        bubbles: true,
                    })
                );

                element.dispatchEvent(
                    new Event("change", {
                        bubbles: true,
                    })
                );
            }


            const toggle = await waitFor(
                () => document.querySelector(
                    ".pc-activity-toggle"
                ),
                "Activity panel",
            );

            toggle.click();


            const summary = await waitFor(
                () => document.querySelector(
                    ".pc-activity-summary"
                ),
                "Activity summary",
            );

            fill(
                summary,
                "PC835 BROWSER ACTIVITY",
            );


            const schedule = await waitFor(
                () => {

                    const button = document.querySelector(
                        ".pc-activity-schedule"
                    );

                    return button && !button.disabled
                        ? button
                        : false;
                },
                "Enabled schedule button",
            );

            schedule.click();


            const row = await waitFor(
                () => Array.from(
                    document.querySelectorAll(
                        ".pc-activity-row"
                    )
                ).find(
                    item => item.innerText.includes(
                        "PC835 BROWSER ACTIVITY"
                    )
                ),
                "New activity",
            );


            row.querySelector(
                ".pc-activity-complete"
            ).click();


            const feedback = await waitFor(
                () => document.querySelector(
                    ".pc-activity-feedback"
                ),
                "Completion feedback",
            );

            fill(
                feedback,
                "Browser verification completed",
            );


            const confirm = await waitFor(
                () => {

                    const button = document.querySelector(
                        ".pc-activity-confirm"
                    );

                    return button && !button.disabled
                        ? button
                        : false;
                },
                "Completion confirmation",
            );

            confirm.click();


            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_messages"
                )?.innerText.includes(
                    "PC835 BROWSER ACTIVITY"
                ),
                "Protected completion message",
            );

            console.log("test successful");

        })();
        """

        self.browser_js(
            url,
            js,
            login=self.member.login,
            timeout=90,
        )

        self.env.invalidate_all()

        activity = self.env[
            "mail.activity"
        ].sudo().with_context(
            active_test=False,
        ).search([
            ("res_model", "=", TASK_MODEL),
            ("res_id", "=", self.task.id),
            (
                "summary",
                "=",
                "PC835 BROWSER ACTIVITY",
            ),
        ], limit=1)

        self.assertTrue(activity)

        self.assertEqual(
            activity.user_id,
            self.member,
        )

        self.assertEqual(
            activity.pc_lifecycle_state,
            "completed",
        )

        self.assertFalse(activity.active)