import json

from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


BROWSER_HELPERS = """
    function check(condition, description) {
        if (!condition) {
            throw new Error(description);
        }
    }

    async function waitFor(predicate, description) {

        const deadline = Date.now() + 15000;

        while (Date.now() < deadline) {

            if (predicate()) {
                return;
            }

            await new Promise(
                resolve => setTimeout(resolve, 100)
            );
        }

        throw new Error(description);
    }

    function chatter() {
        return document.querySelector(
            ".o_pc_task_chatter"
        );
    }

    function messagesContain(value) {

        const messages = document.querySelector(
            ".o_pc_chatter_messages"
        );

        return Boolean(
            messages
            && messages.innerText.includes(value)
        );
    }

    function setInput(selector, value) {

        const element = document.querySelector(
            selector
        );

        check(
            element,
            "Missing input: " + selector
        );

        element.value = value;

        element.dispatchEvent(
            new Event("input", {
                bubbles: true,
            })
        );
    }

    function click(selector) {

        const element = document.querySelector(
            selector
        );

        check(
            element && !element.disabled,
            "Unavailable button: " + selector
        );

        element.click();
    }

    function verifyRestrictedControls() {

        const root = chatter();

        check(
            root,
            "Protected chatter is missing"
        );

        const selectors = [
            ".o-mail-Chatter-logNote",
            ".o-mail-Chatter-attachFiles",
            ".o-mail-Followers",
            ".o-mail-Chatter-activity",
            ".o-mail-Composer",
            ".o-mail-Message-actions",
            'input[type="file"]',
        ];

        for (const selector of selectors) {

            check(
                !root.querySelector(selector),
                "Unsupported control: " + selector
            );
        }
    }
"""


@tagged(
    "post_install",
    "-at_install",
    "pc_task_chatter_browser",
)
class TestTaskChatterBrowser(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        # Browser authentication uses the fixture user's
        # login as its password.
        #
        # These are isolated test accounts only.

        for user in (
            cls.manager,
            cls.member,
            cls.owner,
        ):

            user.sudo().write({
                "password": user.login,
                "lang": "en_US",
            })

        Task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        )

        cls.task = Task.create({
            "name": "PC833 Browser Task",
            "workspace_id": cls.project_a.id,
        })

        cls.message = cls._as_user(
            cls.task,
            cls.manager,
        ).message_post(
            body="PC833-BROWSER-PRIVATE-HISTORY",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        cls.action_id = cls.env.ref(
            "project_collaboration."
            "action_project_task_items"
        ).id

    def _run_browser(
        self,
        user,
        body,
        *,
        ready=None,
        path=None,
    ):

        if path is None:

            path = (
                f"/odoo/action-{self.action_id}"
                f"/{self.task.id}"
            )

        if ready is None:

            ready = (
                "!!document.querySelector("
                "'.o_form_view')"
                " && "
                "document.body.innerText.includes("
                "'PC833 Browser Task')"
            )

        script = (
            "(async () => {\n"
            + BROWSER_HELPERS
            + body
            + '\nconsole.log("test successful");\n'
            + "})().catch(error => {\n"
            + "console.error(error);\n"
            + "});"
        )

        self.browser_js(
            path,
            script,
            ready=ready,
            login=user.login,
            timeout=60,
        )

    def _find_message(self, marker):

        self.env.invalidate_all()

        message = self.env[
            "mail.message"
        ].sudo().search([
            (
                "model",
                "=",
                "project.task.item",
            ),
            (
                "res_id",
                "=",
                self.task.id,
            ),
            (
                "body",
                "ilike",
                marker,
            ),
        ], limit=1)

        self.assertTrue(
            message,
            "Browser message was not persisted.",
        )

        return message

    # --------------------------------------------------
    # Test 01 - Manager opens and posts through chatter
    # --------------------------------------------------

    def test_01_manager_native_task_chatter(self):

        self._run_browser(
            self.manager,
            """
            await waitFor(
                () => messagesContain(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Authorized history did not load"
            );

            check(
                chatter().querySelector(
                    ".o-mail-Message"
                ),
                "Native message renderer missing"
            );

            verifyRestrictedControls();

            setInput(
                ".o_pc_chatter_draft",
                "PC833-BROWSER-MANAGER-POST"
            );

            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_send:not(:disabled)"
                ),
                "Send button did not become enabled"
            );

            click(".o_pc_chatter_send");

            await waitFor(
                () => messagesContain(
                    "PC833-BROWSER-MANAGER-POST"
                ),
                "Posted message did not appear"
            );
            """,
        )

        message = self._find_message(
            "PC833-BROWSER-MANAGER-POST"
        )

        self.assertEqual(
            message.author_id,
            self.manager.partner_id,
        )

        self.assertEqual(
            message.pc_workspace_id,
            self.project_a,
        )

        self.assertFalse(
            message.attachment_ids
        )

    # --------------------------------------------------
    # Test 02 - Unassigned member searches and replies
    # --------------------------------------------------

    def test_02_member_search_and_reply(self):

        self.assertNotIn(
            self.member,
            self.task.assigned_user_ids,
        )

        self._run_browser(
            self.member,
            """
            await waitFor(
                () => messagesContain(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Member could not read task history"
            );

            verifyRestrictedControls();

            setInput(
                ".o_pc_chatter_search_input",
                "PC833-BROWSER-PRIVATE-HISTORY"
            );

            click(".o_pc_chatter_search");

            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_clear_search"
                ) && messagesContain(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Search results did not load"
            );

            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_reply:not(:disabled)"
                ),
                "Reply button is unavailable"
            );

            click(".o_pc_chatter_reply");
            await waitFor(
                () => Boolean(
                    document.querySelector(
                        ".o_pc_chatter_reply_context"
                    )
                ),
                "Reply context did not appear"
            );

            setInput(
                ".o_pc_chatter_draft",
                "PC833-BROWSER-MEMBER-REPLY"
            );

            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_send:not(:disabled)"
                ),
                "Member cannot send a reply"
            );

            click(".o_pc_chatter_send");

            await waitFor(
                () => messagesContain(
                    "PC833-BROWSER-MEMBER-REPLY"
                ),
                "Reply did not appear"
            );
            """,
        )

        message = self._find_message(
            "PC833-BROWSER-MEMBER-REPLY"
        )

        self.assertEqual(
            message.author_id,
            self.member.partner_id,
        )

        self.assertEqual(
            message.parent_id,
            self.message,
        )

    # --------------------------------------------------
    # Test 03 - Platform owner without membership
    # --------------------------------------------------

    def test_03_platform_owner_cannot_read_chatter(self):

        self._run_browser(
            self.owner,
            """
            check(
                document.querySelector(".o_form_view"),
                "Task form did not open"
            );

            check(
                !document.querySelector(
                    ".o_pc_task_chatter"
                ),
                "Unauthorized chatter was mounted"
            );

            check(
                !document.body.innerText.includes(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Protected message content leaked"
            );

            check(
                !document.querySelector(
                    ".o_pc_chatter_send"
                ),
                "Unauthorized posting control rendered"
            );
            """,
        )

    # --------------------------------------------------
    # Test 04 - Terminal task is history-only
    # --------------------------------------------------

    def test_04_terminal_task_chatter_readonly(self):

        self._as_user(
            self.task,
            self.manager,
        ).action_transition(
            "cancelled"
        )

        self._run_browser(
            self.manager,
            """
            await waitFor(
                () => messagesContain(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Terminal task lost its history"
            );

            check(
                document.querySelector(
                    ".o_pc_chatter_readonly"
                ),
                "Read-only indication is missing"
            );

            check(
                !document.querySelector(
                    ".o_pc_chatter_composer"
                ),
                "Terminal task exposes a composer"
            );

            check(
                !document.querySelector(
                    ".o_pc_chatter_send"
                ),
                "Terminal task exposes a send button"
            );
            """,
        )

    # --------------------------------------------------
    # Test 05 - Removed member browser request
    # --------------------------------------------------

    def test_05_removed_member_browser_history_denied(self):

        self._as_user(
            self.project_a,
            self.manager,
        ).action_remove_member(
            self.member.id,
            "Browser chatter revocation test",
        )

        params = json.dumps({
            "thread_model": "project.task.item",
            "thread_id": self.task.id,
            "fetch_params": {},
        })

        self._run_browser(
            self.member,
            """
            const response = await fetch(
                "/mail/thread/messages",
                {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        jsonrpc: "2.0",
                        method: "call",
                        id: 1,
                        params: TASK_PARAMS,
                    }),
                }
            );

            const result = await response.json();

            check(
                Boolean(result.error),
                "Removed member received history"
            );

            check(
                !Object.hasOwn(result, "result"),
                "Unauthorized result was returned"
            );

            check(
                !JSON.stringify(result).includes(
                    "PC833-BROWSER-PRIVATE-HISTORY"
                ),
                "Protected history leaked after removal"
            );
            """.replace(
                "TASK_PARAMS",
                params,
            ),
            path="/odoo",
            ready=(
                "!!document.querySelector("
                "'.o_main_navbar')"
            ),
        )