from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


class TaskMentionFixtureMixin(MembershipFixtureMixin):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        Task = cls.env["project.task.item"]

        cls.task = cls._as_user(
            Task,
            cls.manager,
        ).create({
            "name": "PC834 Protected Mention Task",
            "workspace_id": cls.project_a.id,
        })

        cls.foreign_task = cls._as_user(
            Task,
            cls.second_manager,
        ).create({
            "name": "PC834 Other Project Task",
            "workspace_id": cls.project_b.id,
        })

        project = cls._as_user(
            cls.project_a,
            cls.manager,
        )

        project.action_invite_member(
            cls.client.id,
            "client",
            "Mention security client invitation",
        )

        project.action_activate_member(
            cls.client.id,
            "Mention security client activation",
        )

    def _task_as(self, user):

        return self._as_user(
            self.task,
            user,
        )

    def _suggest(self, user, search="", limit=8):

        return self._task_as(
            user,
        )._pc_search_task_mentions(
            search=search,
            limit=limit,
        )

    def _post_mention(self, user, partner_ids):

        return self._task_as(
            user,
        ).message_post(
            body="PC834 PROTECTED MENTION MESSAGE",
            mention_partner_ids=partner_ids,
        )


@tagged(
    "post_install",
    "-at_install",
    "pc_task_mention_security",
)
class TestTaskMentionSecurity(
    TaskMentionFixtureMixin,
    TransactionCase,
):

    def test_01_only_eligible_members_suggested(self):

        suggestions = self._suggest(
            self.member,
        )

        partner_ids = {
            item["id"]
            for item in suggestions
        }

        self.assertEqual(
            partner_ids,
            {
                self.manager.partner_id.id,
                self.member.partner_id.id,
            },
        )

        for item in suggestions:

            self.assertEqual(
                set(item),
                {"id", "name"},
            )

        filtered = self._suggest(
            self.member,
            search=self.manager.partner_id.name,
        )

        self.assertEqual(
            [item["id"] for item in filtered],
            [self.manager.partner_id.id],
        )

        self.assertLessEqual(
            len(self._suggest(
                self.manager,
                limit=1,
            )),
            1,
        )

    def test_02_unauthorized_callers_denied(self):

        for user in (
            self.owner,
            self.admin,
            self.outsider,
            self.foreign_user,
            self.second_manager,
            self.client,
        ):

            with self.subTest(user=user.login):

                with self.assertRaises(AccessError):

                    self._suggest(user)

                with self.assertRaises(AccessError):

                    self._post_mention(
                        user,
                        [self.manager.partner_id.id],
                    )

    def test_03_native_message_and_mention_metadata(self):

        message = self._post_mention(
            self.member,
            [self.manager.partner_id.id],
        )

        self.assertEqual(
            message.model,
            "project.task.item",
        )

        self.assertEqual(
            message.res_id,
            self.task.id,
        )

        self.assertEqual(
            message.author_id,
            self.member.partner_id,
        )

        self.assertEqual(
            message.pc_workspace_id.id,
            self.project_a.id,
        )

        self.assertEqual(
            message.pc_task_mention_data,
            [{
                "id": self.manager.partner_id.id,
                "name": self.manager.partner_id.name,
            }],
        )

        self.assertIn(
            "@" + self.manager.partner_id.name,
            str(message.body),
        )

        # Mentions must not become native recipients.

        self.assertFalse(
            message.sudo().partner_ids
        )

        notifications = self.env[
            "mail.notification"
        ].sudo().search([
            (
                "mail_message_id",
                "=",
                message.id,
            ),
        ])

        self.assertFalse(notifications)

    def test_04_invalid_recipients_are_rejected(self):

        manager_partner_id = (
            self.manager.partner_id.id
        )

        invalid_values = [
            [self.owner.partner_id.id],
            [self.admin.partner_id.id],
            [self.outsider.partner_id.id],
            [self.foreign_user.partner_id.id],
            [self.second_manager.partner_id.id],
            [self.client.partner_id.id],
            [
                manager_partner_id,
                self.outsider.partner_id.id,
            ],
            [
                manager_partner_id,
                manager_partner_id,
            ],
            [True],
            [-1],
            [0],
            [2147483647],
            [str(manager_partner_id)],
            [[6, 0, [manager_partner_id]]],
            [manager_partner_id] * 11,
            manager_partner_id,
            False,
            "invalid",
            {},
        ]

        Message = self.env[
            "mail.message"
        ].sudo()

        domain = [
            (
                "model",
                "=",
                "project.task.item",
            ),
            ("res_id", "=", self.task.id),
        ]

        before = Message.search_count(domain)

        for invalid_ids in invalid_values:

            with self.subTest(
                invalid_ids=invalid_ids,
            ):

                with self.assertRaises(AccessError):

                    self._post_mention(
                        self.member,
                        invalid_ids,
                    )

        self.assertEqual(
            Message.search_count(domain),
            before,
        )

    def test_05_direct_creation_and_modification_denied(self):

        data = [{
            "id": self.manager.partner_id.id,
            "name": self.manager.partner_id.name,
        }]

        Message = self._as_user(
            self.env["mail.message"],
            self.member,
        )

    # -----------------------------------------
    # 1. Direct metadata injection.
    # -----------------------------------------

        with self.assertRaises(AccessError):

            Message.create({
                "model": "project.task.item",
                "res_id": self.task.id,
                "body": "Forged message",
                "message_type": "comment",
                "pc_task_mention_data": data,
            })

    # -----------------------------------------
    # 2. Context-default injection without sudo.
    # -----------------------------------------

        MessageWithDefault = Message.with_context(
            default_pc_task_mention_data=data,
        )

        self.assertIn(
            "default_pc_task_mention_data",
            MessageWithDefault.env.context,
        )

        with self.assertRaises(AccessError):

            MessageWithDefault.create({
                "body": "Forged generic message",
                "message_type": "comment",
            })

    # -----------------------------------------
    # 3. Context-default injection with sudo.
    #
    # Elevate first, then supply the default.
    # -----------------------------------------

        PrivilegedMessage = Message.sudo().with_context(
            default_pc_task_mention_data=data,
        )

        self.assertIn(
            "default_pc_task_mention_data",
            PrivilegedMessage.env.context,
        )

        with self.assertRaises(AccessError):

            PrivilegedMessage.create({
                "body": "Forged privileged message",
                "message_type": "comment",
            })

    # -----------------------------------------
    # 4. Valid authorized mention.
    # -----------------------------------------

        message = self._post_mention(
            self.member,
            [self.manager.partner_id.id],
        )

        self.assertEqual(
            message.pc_task_mention_data,
            data,
        )

    # -----------------------------------------
    # 5. Direct metadata modification.
    # -----------------------------------------

        with self.assertRaises(AccessError):

            message.sudo().write({
                "pc_task_mention_data": [],
            })

    # -----------------------------------------
    # 6. Native recipient injection.
    # -----------------------------------------

        with self.assertRaises(AccessError):

            self._task_as(
                self.member,
            ).message_post(
                body="Native recipient injection",
                partner_ids=[
                    self.manager.partner_id.id,
                ],
            )

    def test_06_authorized_history_metadata(self):

        message = self._post_mention(
            self.member,
            [self.manager.partner_id.id],
        )

        Messages = self._as_user(
            self.env["mail.message"],
            self.manager,
        )

        result = Messages._pc_fetch_task_history(
            self.task.id,
        )

        self.assertIn(
            message.id,
            result["messages"].ids,
        )

        self.assertEqual(
            result["task_mentions"][
                str(message.id)
            ],
            message.pc_task_mention_data,
        )

        self.assertIn(
            "task_attachments",
            result,
        )

        for user in (
            self.outsider,
            self.foreign_user,
            self.second_manager,
        ):

            Unauthorized = self._as_user(
                self.env["mail.message"],
                user,
            )

            with self.assertRaises(AccessError):

                Unauthorized._pc_fetch_task_history(
                    self.task.id,
                )

            with self.assertRaises(AccessError):

                Unauthorized.browse(
                    message.id,
                ).read([
                    "pc_task_mention_data",
                ])

    def test_07_removed_recipient_and_history_revocation(self):

        message = self._post_mention(
            self.manager,
            [self.member.partner_id.id],
        )

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "Mention security removal",
        )

        suggestions = self._suggest(
            self.manager,
        )

        self.assertNotIn(
            self.member.partner_id.id,
            [item["id"] for item in suggestions],
        )

        with self.assertRaises(AccessError):

            self._post_mention(
                self.manager,
                [self.member.partner_id.id],
            )

        with self.assertRaises(AccessError):

            self._suggest(
                self.member,
            )

        with self.assertRaises(AccessError):

            self._as_user(
                message,
                self.member,
            ).read([
                "pc_task_mention_data",
            ])

        # Historical mention is retained for the manager.

        self.assertEqual(
            self._as_user(
                message,
                self.manager,
            ).pc_task_mention_data[0]["id"],
            self.member.partner_id.id,
        )

    def test_08_terminal_task_is_history_only(self):

        message = self._post_mention(
            self.manager,
            [self.member.partner_id.id],
        )

        self._task_as(
            self.manager,
        ).action_transition(
            "cancelled",
        )

        with self.assertRaises(AccessError):

            self._suggest(
                self.manager,
            )

        with self.assertRaises(AccessError):

            self._post_mention(
                self.manager,
                [self.member.partner_id.id],
            )

        result = self._as_user(
            message,
            self.manager,
        ).read([
        "pc_task_mention_data",
        ])

        self.assertEqual(
            result[0]["pc_task_mention_data"],
            [{
                "id": self.member.partner_id.id,
                "name": self.member.partner_id.name,
            }],
        )

    def test_09_suspended_member_not_mentionable(self):

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_suspend_member(
            self.member.id,
            "Mention security suspension",
        )

        suggestions = self._suggest(
            self.manager,
        )

        self.assertNotIn(
            self.member.partner_id.id,
            [item["id"] for item in suggestions],
        )

        with self.assertRaises(AccessError):

            self._post_mention(
                self.manager,
                [self.member.partner_id.id],
            )

        with self.assertRaises(AccessError):

            self._suggest(
                self.member,
            )


    def test_10_native_email_compatibility(self):

        Mail = self.env["mail.mail"].sudo()

        values = {
            "subject": "PC834 Native Email Compatibility",
            "body_html": "<p>Native email regression test</p>",
            "email_from": "sender@example.invalid",
            "email_to": "recipient@example.invalid",
            "auto_delete": False,
        }

    # -----------------------------------------
    # 1. Native delegated email creation works.
    # -----------------------------------------

        mail = Mail.create(dict(values))

        self.assertTrue(mail.exists())

        self.assertTrue(
            mail.mail_message_id.exists()
        )

        self.assertFalse(
            mail.mail_message_id.pc_task_mention_data
        )

    # -----------------------------------------
    # 2. Native empty metadata is harmless.
    # -----------------------------------------

        mail_with_empty_metadata = Mail.create({
            **values,
            "pc_task_mention_data": [],
        })

        self.assertFalse(
            mail_with_empty_metadata
            .mail_message_id
            .pc_task_mention_data
        )

    # -----------------------------------------
    # 3. Nonempty metadata injection is denied.
    # -----------------------------------------

        with self.assertRaises(AccessError):

            Mail.create({
                **values,
                "pc_task_mention_data": [{
                    "id": self.manager.partner_id.id,
                    "name": self.manager.partner_id.name,
                }],
            })

    # -----------------------------------------
    # 4. Context-default injection is denied.
    # -----------------------------------------

        with self.assertRaises(AccessError):

            Mail.with_context(
                default_pc_task_mention_data=[{
                    "id": self.manager.partner_id.id,
                    "name": self.manager.partner_id.name,
                }],
            ).create(dict(values))

@tagged(
    "post_install",
    "-at_install",
    "pc_task_mention_http",
)
class TestTaskMentionHTTP(
    TaskMentionFixtureMixin,
    HttpCase,
):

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
            json=self.build_rpc_payload(
                params
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()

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

    def _http_suggest(
        self,
        task_id=None,
        search="",
        limit=8,
    ):

        return self._json(
            "/project_collaboration/task/mention/suggestions",
            {
                "task_id": (
                    self.task.id
                    if task_id is None
                    else task_id
                ),
                "search": search,
                "limit": limit,
            },
        )

    def _http_post(self, partner_ids, extra=None):

        return self._json(
            "/mail/message/post",
            {
                "thread_model": "project.task.item",
                "thread_id": self.task.id,
                "post_data": {
                    "body": "<p>PC834 HTTP mention</p>",
                    "message_type": "comment",
                    "mention_partner_ids": partner_ids,
                    **(extra or {}),
                },
            },
        )

    def _http_history(self):

        return self._json(
            "/mail/thread/messages",
            {
                "thread_model": "project.task.item",
                "thread_id": self.task.id,
                "fetch_params": {},
            },
        )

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

    def test_01_authorized_search_and_post(self):

        self._login(
            self.member,
        )

        candidates = self._ok(
            self._http_suggest()
        )

        self.assertEqual(
            {
                item["id"]
                for item in candidates
            },
            {
                self.manager.partner_id.id,
                self.member.partner_id.id,
            },
        )

        result = self._ok(
            self._http_post([
                self.manager.partner_id.id,
            ])
        )

        message = self.env[
            "mail.message"
        ].sudo().browse(
            result["message_id"],
        )

        self.assertTrue(
            message.exists(),
        )

        self.assertEqual(
            message.author_id.id,
            self.member.partner_id.id,
        )

        history = self._ok(
            self._http_history()
        )

        self.assertEqual(
            history["task_mentions"][
                str(message.id)
            ][0]["id"],
            self.manager.partner_id.id,
        )

    def test_02_nonmembers_and_other_projects_denied(self):

        for user in (
            self.owner,
            self.admin,
            self.outsider,
            self.foreign_user,
            self.second_manager,
            self.client,
        ):

            with self.subTest(user=user.login):

                self._login(user)

                self._denied(
                    self._http_suggest()
                )

        self._login(
            self.member,
        )

        self._denied(
            self._http_suggest(
                task_id=self.foreign_task.id,
            )
        )

    def test_03_forged_recipients_and_parameters_denied(self):

        self._login(
            self.member,
        )

        for partner_ids in (
            [self.outsider.partner_id.id],
            [self.foreign_user.partner_id.id],
            [self.client.partner_id.id],
            [self.second_manager.partner_id.id],
            [True],
        ):

            self._denied(
                self._http_post(partner_ids)
            )

        self._denied(
            self._http_post(
                [self.manager.partner_id.id],
                extra={
                    "partner_ids": [
                        self.outsider.partner_id.id,
                    ],
                },
            )
        )

        self._denied(
            self._http_suggest(
                limit=1000,
            )
        )

        self._denied(
            self._http_suggest(
                search="A" * 101,
            )
        )

    def test_04_direct_rpc_access_denied(self):

        message = self._post_mention(
            self.manager,
            [self.member.partner_id.id],
        )

        self._login(
            self.outsider,
        )

        self._denied(
            self._rpc(
                "mail.message",
                "read",
                [
                    [message.id],
                    ["pc_task_mention_data"],
                ],
            )
        )

        search_result = self._ok(
            self._rpc(
                "mail.message",
                "search_read",
                [[
                    ("id", "=", message.id),
                ]],
                {
                    "fields": [
                        "pc_task_mention_data",
                    ],
                },
            )
        )

        self.assertEqual(
            search_result,
            [],
        )

        self._login(
            self.member,
        )

        self._denied(
            self._rpc(
                "project.task.item",
                "_pc_mention_candidates",
                [[self.task.id]],
            )
        )

        self._denied(
            self._rpc(
                "mail.message",
                "write",
                [
                    [message.id],
                    {
                        "pc_task_mention_data": [],
                    },
                ],
            )
        )

    def test_05_existing_session_revocation(self):

        self._login(
            self.member,
        )

        self._ok(
            self._http_suggest()
        )

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "HTTP mention session revocation",
        )

        # Do not authenticate again.

        self._denied(
            self._http_suggest()
        )

        self._denied(
            self._http_post([
                self.manager.partner_id.id,
            ])
        )

        self._denied(
            self._http_history()
        )


@tagged(
    "post_install",
    "-at_install",
    "pc_task_mention_browser",
)
class TestTaskMentionBrowser(
    TaskMentionFixtureMixin,
    HttpCase,
):

    def test_01_member_mentions_from_task_chatter(self):

        action = self.env.ref(
            "project_collaboration.action_project_task_items"
        )

        url = (
            f"/odoo/action-{action.id}/"
            f"{self.task.id}"
        )

        member_partner_id = (
            self.member.partner_id.id
        )

        manager_partner_id = (
            self.manager.partner_id.id
        )

        outsider_partner_id = (
            self.outsider.partner_id.id
        )

        js = """
        (async () => {

            async function waitFor(
                predicate,
                description
            ) {

                const deadline =
                    Date.now() + 20000;

                while (Date.now() < deadline) {

                    const value = predicate();

                    if (value) {
                        return value;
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

            const toggle = await waitFor(
                () => document.querySelector(
                    ".pc-mention-toggle"
                ),
                "mention composer"
            );

            toggle.click();

            const search = await waitFor(
                () => document.querySelector(
                    ".pc-mention-search"
                ),
                "mention search"
            );

const searchTerm = "PC4 Test";

// -----------------------------------------
// 1. Start the authorized member search.
// -----------------------------------------

search.value = searchTerm;

search.dispatchEvent(
    new Event("input", {
        bubbles: true,
    })
);

// -----------------------------------------
// 2. Wait for the CURRENT search to finish.
// -----------------------------------------

const results = await waitFor(
    () => {

        const container = document.querySelector(
            ".pc-mention-results"
        );

        if (!container) {
            return null;
        }

        if (container.dataset.search !== searchTerm) {
            return null;
        }

        if (
            container.getAttribute("aria-busy")
                !== "false"
        ) {
            return null;
        }

        return container;
    },
    "current mention search results"
);

// -----------------------------------------
// 3. Find the authorized manager.
// -----------------------------------------

const manager = results.querySelector(
    '.pc-mention-result' +
    '[data-partner-id="MANAGER_ID"]'
);

if (!manager || manager.disabled) {

    throw new Error(
        "Eligible manager missing or disabled"
    );
}

// -----------------------------------------
// 4. Verify membership isolation.
// -----------------------------------------

if (!results.querySelector(
    '.pc-mention-result' +
    '[data-partner-id="MEMBER_ID"]'
)) {

    throw new Error(
        "Active member missing"
    );
}

if (results.querySelector(
    '.pc-mention-result' +
    '[data-partner-id="OUTSIDER_ID"]'
)) {

    throw new Error(
        "Unauthorized partner leaked"
    );
}

// -----------------------------------------
// 5. Select the authorized manager.
// -----------------------------------------

manager.click();

// Verify the actual selected-recipient state.

await waitFor(
    () => document.querySelector(
        '.pc-mention-selected' +
        '[data-partner-id="MANAGER_ID"]'
    ),
    "selected manager mention"
);

// -----------------------------------------
// 6. Enter the message body.
// -----------------------------------------

const body = await waitFor(
    () => {

        const textarea = document.querySelector(
            ".pc-mention-body"
        );

        return textarea && !textarea.disabled
            ? textarea
            : null;
    },
    "available mention textarea"
);

body.focus();

body.value =
    "PC834-BROWSER-MENTION-SUCCESS";

body.dispatchEvent(
    new Event("input", {
        bubbles: true,
    })
);

body.dispatchEvent(
    new Event("change", {
        bubbles: true,
    })
);

body.blur();

// -----------------------------------------
// 7. Wait for valid composer state.
// -----------------------------------------

const send = await waitFor(
    () => {

        const button = document.querySelector(
            ".pc-mention-send"
        );

        return button && !button.disabled
            ? button
            : null;
    },
    "enabled send button"
);

// -----------------------------------------
// 8. Post through the real UI.
// -----------------------------------------

send.click();

            await waitFor(
                () => document.querySelector(
                    ".o_pc_chatter_messages"
                )?.innerText.includes(
                    "PC834-BROWSER-MENTION-SUCCESS"
                ),
                "message in native chatter"
            );

            console.log("test successful");

        })();
        """

        js = (
            js.replace(
                "MANAGER_ID",
                str(manager_partner_id),
            )
            .replace(
                "MEMBER_ID",
                str(member_partner_id),
            )
            .replace(
                "OUTSIDER_ID",
                str(outsider_partner_id),
            )
        )

        self.browser_js(
            url,
            js,
            login=self.member.login,
            timeout=90,
        )

        self.env.invalidate_all()

        messages = self.env[
            "mail.message"
        ].sudo().search([
            ("model", "=", "project.task.item"),
            ("res_id", "=", self.task.id),
            ("body", "ilike", "PC834-BROWSER-MENTION-SUCCESS"),
        ])

        self.assertEqual(
            len(messages),
            1,
            "Exactly one mention message must be created.",
        )

        self.assertEqual(
            messages.author_id.id,
            self.member.partner_id.id,
        )

        self.assertEqual(
            messages.pc_workspace_id.id,
            self.project_a.id,
        )

        self.assertEqual(
            messages.pc_task_mention_data,
            [{
                "id": self.manager.partner_id.id,
                "name": self.manager.partner_id.name,
            }],
        )

        self.assertFalse(
            messages.partner_ids,
            "Mentions must not become native recipients.",
        )