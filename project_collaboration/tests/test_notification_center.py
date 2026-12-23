from odoo import Command
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_notification_center",
)
class TestNotificationCenter(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        ).create({
            "name": "PC93 PRIVATE NOTIFICATION TASK",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([
                    cls.member.id,
                ]),
            ],
        })

        cls.notification = cls.env[
            "project.notification"
        ].sudo().search([
            ("task_id", "=", cls.task.id),
            ("recipient_id", "=", cls.member.id),
            ("event_type", "=", "task_assigned"),
        ], limit=1)

    def _browser(self, user, test_code):

        action = self.env.ref(
            "project_collaboration."
            "action_project_notification_center"
        )

        url = f"/odoo/action-{action.id}"

        js = """
        (async () => {

            const find = selector =>
                document.querySelector(selector);

            const assert = (condition, message) => {

                if (!condition) {

                    throw new Error(message);

                }

            };

            async function waitFor(
                predicate,
                description
            ) {

                const deadline =
                    Date.now() + 25000;

                while (Date.now() < deadline) {

                    const result = predicate();

                    if (result) {

                        return result;

                    }

                    await new Promise(
                        resolve =>
                            setTimeout(resolve, 100)
                    );

                }

                throw new Error(
                    "Timeout: " + description
                );

            }

            const ready = (
                mode = "inbox",
                unreadOnly = null
            ) => waitFor(
                () => {
                    const center = find(
                    ".pc-notification-center"
                );
                
                if (
                    !center
                    || center.dataset.loaded !== "yes"
                    || center.dataset.mode !== mode
                ) {
                    return null;
                }
                
                if (
                    unreadOnly !== null
                    && center.dataset.unreadOnly !== (
                    unreadOnly ? "yes" : "no"
                )
                ) {
                    return null;
                }
                 return center;
                    
                },
                "notification center ready: " + mode
            );

            const assignment = () => find(
                '.pc-notification-row' +
                '[data-event-type="task_assigned"]'
            );

            await ready();

            TEST_CODE

            console.log("test successful");

        })();
        """

        self.browser_js(
            url,
            js.replace(
                "TEST_CODE",
                test_code,
            ),
            login=user.login,
            timeout=90,
        )

    def _rpc(self, method, args=None):

        response = self.url_open(
            "/web/dataset/call_kw",
            json=self.build_rpc_payload({
                "model": (
                    "project.notification.service"
                ),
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

    def test_01_member_notification_center(self):

        self._browser(
            self.member,
            """
            const row = await waitFor(
                assignment,
                "task assignment notification"
            );

            assert(
                row.innerText.includes(
                    "PC93 PRIVATE NOTIFICATION TASK"
                ),
                "Assigned task name missing"
            );

            await waitFor(
                () => find(
                    ".pc-notification-bell"
                ),
                "notification bell"
            );
            """,
        )

    def test_02_outsider_notification_privacy(self):

        self._browser(
            self.outsider,
            """
            assert(
                !assignment(),
                "Unauthorized assignment leaked"
            );

            assert(
                !document.body.innerText.includes(
                    "PC93 PRIVATE NOTIFICATION TASK"
                ),
                "Private task name leaked"
            );
            """,
        )


def test_03_mark_as_read_and_unread_filter(self):

    self._browser(
        self.member,
        """
        find(
            ".pc-notification-unread"
        ).click();

        await ready("inbox", true);

        const row = await waitFor(
            assignment,
            "unread assignment notification"
        );

        const markButton = row.querySelector(
            ".pc-notification-mark"
        );

        assert(
            markButton && !markButton.disabled,
            "Mark-as-read button unavailable"
        );

        markButton.click();

        await waitFor(
            () => {

                const center = find(
                    ".pc-notification-center"
                );

                return (
                    center
                    && center.dataset.loaded === "yes"
                    && center.dataset.unreadOnly === "yes"
                    && !assignment()
                );

            },

            "assignment removed from unread list"
        );

        find(
            ".pc-notification-all"
        ).click();

        await ready("inbox", false);

        await waitFor(

            () => assignment()?.dataset.read
                === "yes",

            "read notification in history"

        );
        """,
    )

    self.notification.invalidate_recordset([
        "read_at",
    ])

    self.assertTrue(
        self.notification.read_at,
        "Notification read status was not persisted.",
    )


def test_04_preference_persistence(self):

    service = self._as_user(
        self.env[
            "project.notification.service"
        ],
        self.member,
    )

    self.assertTrue(
        service.pc_get_preferences()[
            "notify_deadlines"
        ],
        "Deadline notifications should initially "
        "be enabled.",
    )

    self._browser(
        self.member,
        """
        find(
            ".pc-notification-preferences"
        ).click();

        await ready("preferences");

        const checkbox = await waitFor(

            () => find(
                'input[name="notify_deadlines"]'
            ),

            "deadline preference"

        );

        assert(
            checkbox.checked,
            "Initial deadline preference is incorrect"
        );

        checkbox.click();

        assert(
            !checkbox.checked,
            "Deadline checkbox did not change"
        );

        const saveButton = await waitFor(

            () => {

                const button = find(
                    ".pc-notification-save-preferences"
                );

                return (
                    button && !button.disabled
                    ? button
                    : null
                );

            },

            "enabled preference save button"

        );

        saveButton.click();

        await waitFor(

            () => find(
                ".pc-notification-preferences-saved"
            ),

            "preferences saved"

        );

        await ready("preferences");

        find(
            ".pc-notification-inbox"
        ).click();

        await ready("inbox");

        find(
            ".pc-notification-preferences"
        ).click();

        await ready("preferences");

        const updated = await waitFor(

            () => find(
                'input[name="notify_deadlines"]'
            ),

            "reloaded deadline preference"

        );

        assert(
            !updated.checked,
            "Preference was not persisted"
        );
        """,
    )

    # Remove stale ORM cache values before verification.

    self.env.invalidate_all()

    preferences = service.pc_get_preferences()

    self.assertFalse(
        preferences["notify_deadlines"],
        "Deadline preference was not persisted.",
    )

    # Independently verify the preference through
    # a newly authenticated HTTP session.

    self.authenticate(
        self.member.login,
        "pc4-test-password",
    )

    response = self._rpc(
        "pc_get_preferences",
    )

    self.assertNotIn(
        "error",
        response,
    )

    self.assertFalse(
        response["result"]["notify_deadlines"],
        "Saved preference was not returned "
        "from an authenticated RPC request.",
    )
    def test_05_open_authorized_task(self):

        self._browser(
            self.member,
            """
            const row = await waitFor(
                assignment,
                "assignment notification"
            );

            row.querySelector(
                ".pc-notification-open"
            ).click();

            await waitFor(

                () => find(".o_form_view"),

                "authorized task form"

            );

            await waitFor(

                () => {

                    const field = find(
                        '.o_field_widget[name="name"]'
                    );

                    return field && (

                        field.innerText.includes(
                            "PC93 PRIVATE NOTIFICATION TASK"
                        )

                        || field.querySelector(
                            "input"
                        )?.value ===
                            "PC93 PRIVATE NOTIFICATION TASK"

                    );

                },

                "correct task opened"

            );
            """,
        )

    def test_06_removed_member_browser(self):

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Notification UI revocation",
        )

        self._browser(
            self.member,
            """
            assert(
                !assignment(),
                "Revoked notification remains visible"
            );

            assert(
                !document.body.innerText.includes(
                    "PC93 PRIVATE NOTIFICATION TASK"
                ),
                "Revoked private task name leaked"
            );
            """,
        )

    def test_07_forged_notification_token(self):

        self.authenticate(
            self.outsider.login,
            "pc4-test-password",
        )

        result = self._rpc(
            "pc_open_notification",
            [self.notification.token],
        )

        self.assertIn(
            "error",
            result,
        )

        self.assertNotIn(
            "result",
            result,
        )

    def test_08_revocation_in_existing_session(self):

        self.authenticate(
            self.member.login,
            "pc4-test-password",
        )

        before = self._rpc(
            "pc_list_notifications",
        )

        self.assertIn(
            self.notification.token,
            [
                item["token"]
                for item in before["result"]["items"]
            ],
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Existing session revocation",
        )

        after = self._rpc(
            "pc_list_notifications",
        )

        self.assertNotIn(
            self.notification.token,
            [
                item["token"]
                for item in after["result"]["items"]
            ],
        )

        result = self._rpc(
            "pc_open_notification",
            [self.notification.token],
        )

        self.assertIn(
            "error",
            result,
        )

        self.assertNotIn(
            "result",
            result,
        )