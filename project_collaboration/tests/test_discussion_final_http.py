from urllib.parse import quote, urlsplit
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_discussion_final_http")
class TestDiscussionFinalHTTP(MembershipFixtureMixin, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Channel = cls.env["discuss.channel"]
        cls.channel = Channel.sudo().search([
            ("workspace_id", "=", cls.project_a.id),
        ])
        assert len(cls.channel) == 1, "Expected one synchronized project channel"
        cls.message = cls._as_user(cls.channel, cls.manager).message_post(
            body="PC82-FINAL-PROTECTED-HISTORY",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
        cls.normal = cls._as_user(Channel, cls.member)._create_group(
            [cls.member.partner_id.id, cls.manager.partner_id.id],
            name="PC82 ordinary Discuss",
        )
        cls.normal_message = cls._as_user(cls.normal, cls.member).message_post(
            body="PC82-FINAL-NATIVE-HISTORY",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

    def _login(self, user):
        if user:
            self.authenticate(user.login, "pc4-test-password")
            self.assertEqual(self.session.uid, user.id)
        else:
            self.authenticate(None, None)
            self.assertFalse(self.session.uid)

    def _json(self, route, params, **http_kwargs):
        response = self.url_open(
            route, json=self.build_rpc_payload(params), **http_kwargs
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _rpc(self, model, method, args, kwargs=None):
        return self._json("/web/dataset/call_kw", {
            "model": model,
            "method": method,
            "args": args,
            "kwargs": kwargs or {},
        })

    def _ok(self, response):
        self.assertNotIn("error", response, response)
        self.assertIn("result", response, response)
        return response["result"]

    def _ok_void(self, response):

        self.assertNotIn(
            "error",
            response,
            response,
        )

        self.assertEqual(
            response.get("jsonrpc"),
            "2.0",
            response,
        )

        self.assertIn(
            "id",
            response,
            response,
        )

        self.assertIsNone(
            response.get("result"),
            response,
        )
    
    def _denied(self, response):
        self.assertIn("error", response, response)
        self.assertIn(
            response["error"].get("data", {}).get("name"),
            ("odoo.exceptions.AccessError", "werkzeug.exceptions.NotFound"),
            response,
        )
        self.assertNotIn("result", response, response)

    def _history(self, channel_id):
        return self._json("/mail/thread/messages", {
            "thread_model": "discuss.channel",
            "thread_id": channel_id,
            "fetch_params": {},
        })

    def _channel_call(self, route, **params):
        return self._json(route, {"channel_id": self.channel.id, **params})

    def _reaction_values(self, message=None):
        return {
            "message_id": (message or self.message).id,
            "partner_id": self.member.partner_id.id,
            "content": "👍",
        }

    def test_01_generic_history_member(self):
        self._login(self.member)
        history = self._ok(self._history(self.channel.id))
        self.assertIn(self.message.id, history["messages"])

    def test_02_generic_history_nonmembers(self):
        for user in (self.outsider, self.owner):
            with self.subTest(user=user.login):
                self._login(user)
                self._denied(self._history(self.channel.id))

    def test_03_generic_history_missing_channel(self):
        self._login(self.member)
        self._denied(self._history(2147483647))

    def test_04_generic_history_revocation_same_session(self):
        self._login(self.member)
        self.assertIn(
            self.message.id, self._ok(self._history(self.channel.id))["messages"]
        )
        self._as_user(self.project_a, self.manager).action_suspend_member(
            self.member.id, "PC82 regression revocation"
        )
        self._denied(self._history(self.channel.id))

    def test_05_generic_history_ordinary_group(self):
        self._login(self.member)
        result = self._ok(self._history(self.normal.id))
        self.assertIn(self.normal_message.id, result["messages"])
        self.assertNotIn(self.message.id, result["messages"])

    def test_06_direct_rpc_channel_message_member_access(self):
        member = self.env["discuss.channel.member"].sudo().search([
            ("channel_id", "=", self.channel.id),
            ("partner_id", "=", self.member.partner_id.id),
        ], limit=1)
        self.assertTrue(member)
        records = (
            ("discuss.channel", self.channel.id),
            ("mail.message", self.message.id),
            ("discuss.channel.member", member.id),
        )
        self._login(self.member)
        for model, rid in records:
            with self.subTest(model=model):
                result = self._ok(self._rpc(
                    model, "read", [[rid]], {"fields": ["id"]}
                ))
                self.assertEqual(result[0]["id"], rid)
        for user in (self.outsider, self.owner):
            self._login(user)
            for model, rid in records:
                with self.subTest(user=user.login, model=model):
                    self.assertEqual(self._ok(self._rpc(
                        model, "search", [[["id", "=", rid]]]
                    )), [])
                    self._denied(self._rpc(
                        model, "read", [[rid]], {"fields": ["id"]}
                    ))

    def test_07_direct_rpc_message_mutations(self):
        self._login(self.member)
        vals = {
            "model": "discuss.channel", "res_id": self.channel.id,
            "body": "direct forbidden", "message_type": "comment",
        }
        self._denied(self._rpc("mail.message", "create", [vals], {
            "context": {"_pc_discussion_post": "forged"},
        }))
        self._denied(self._rpc(
            "mail.message", "write", [[self.message.id], {"body": "changed"}]
        ))
        self._denied(self._rpc("mail.message", "unlink", [[self.message.id]]))
        self.message.invalidate_recordset(["body"])
        self.assertIn("PC82-FINAL-PROTECTED-HISTORY", self.message.sudo().body)

    def test_08_direct_rpc_channel_member_mutations(self):
        self._login(self.member)
        self._denied(self._rpc("discuss.channel", "add_members", [
            [self.channel.id],
        ], {"partner_ids": [self.outsider.partner_id.id]}))
        self._denied(self._rpc("discuss.channel.member", "create", [{
            "channel_id": self.channel.id,
            "partner_id": self.outsider.partner_id.id,
        }]))
        self._denied(self._rpc(
            "discuss.channel", "write", [[self.channel.id], {"name": "changed"}]
        ))
        self.assertFalse(self.env["discuss.channel.member"].sudo().search([
            ("channel_id", "=", self.channel.id),
            ("partner_id", "=", self.outsider.partner_id.id),
        ]))

    def test_09_direct_rpc_reaction_create_and_defaults(self):
        self._login(self.member)
        vals = self._reaction_values()
        self._denied(self._rpc("mail.message.reaction", "create", [vals]))
        vals.pop("message_id")
        self._denied(self._rpc("mail.message.reaction", "create", [vals], {
            "context": {"default_message_id": self.message.id},
        }))
        self.assertFalse(self.env["mail.message.reaction"].sudo().search([
            ("message_id", "=", self.message.id),
        ]))

    def test_10_ordinary_reaction_lifecycle_and_reparenting(self):
        Reaction = self.env["mail.message.reaction"].sudo()
        reaction = Reaction.create(self._reaction_values(self.normal_message))
        self.assertTrue(reaction.exists())
        with self.assertRaises(AccessError):
            reaction.write({"message_id": self.message.id})
        self.assertEqual(reaction.message_id.id, self.normal_message.id)
        reaction.write({"content": "✅"})
        reaction.unlink()
        self.assertFalse(reaction.exists())
        self._login(self.member)
        params = {"message_id": self.normal_message.id, "content": "👍"}
        self._ok(self._json("/mail/message/reaction", {**params, "action": "add"}))
        self.assertTrue(Reaction.search([
            ("message_id", "=", self.normal_message.id),
            ("partner_id", "=", self.member.partner_id.id),
            ("content", "=", "👍"),
        ]))
        self._ok(self._json("/mail/message/reaction", {**params, "action": "remove"}))
        self.assertFalse(Reaction.search([
            ("message_id", "=", self.normal_message.id),
            ("partner_id", "=", self.member.partner_id.id),
            ("content", "=", "👍"),
        ]))

    def test_11_legacy_reaction_is_hidden_and_immutable(self):
        # Deliberate contradictory fixture: simulate a pre-hardening row.
        # This SQL is test-only; never use it to edit live reactions.
        Reaction = self.env["mail.message.reaction"].sudo()
        reaction = Reaction.create(self._reaction_values(self.normal_message))
        reaction.flush_recordset(["message_id"])
        self.env.cr.execute(
            "UPDATE mail_message_reaction SET message_id = %s WHERE id = %s",
            (self.message.id, reaction.id),
        )
        reaction.invalidate_recordset(["message_id"])
        self.assertEqual(reaction.message_id.id, self.message.id)
        for user in (self.member, self.outsider):
            self._login(user)
            result = self._rpc("mail.message.reaction", "search", [
                [["id", "=", reaction.id]],
            ])
            # Native ACLs may deny the entire model; neither result can expose it.
            if "error" in result:
                self._denied(result)
            else:
                self.assertEqual(self._ok(result), [])
            self._denied(self._rpc("mail.message.reaction", "read", [
                [reaction.id],
            ], {"fields": ["id", "content"]}))
            self._denied(self._rpc("mail.message.reaction", "write", [
                [reaction.id], {"content": "changed"},
            ]))
            self._denied(self._rpc("mail.message.reaction", "unlink", [
                [reaction.id],
            ]))
        with self.assertRaises(AccessError):
            reaction.write({"content": "changed"})
        with self.assertRaises(AccessError):
            reaction.unlink()

    def test_12_sudo_cannot_create_project_reaction(self):
        Reaction = self.env["mail.message.reaction"].sudo()
        with self.assertRaises(AccessError):
            Reaction.create(self._reaction_values())

    def test_13_channel_join_members_and_pins(self):
        self._login(self.member)
        self._ok(self._channel_call(
            "/discuss/channel/members", known_member_ids=[]
        ))
        self._ok(self._channel_call("/discuss/channel/pinned_messages"))
        self._ok(self._channel_call("/discuss/channel/join"))
        self._login(self.outsider)
        for route, params in (
            ("/discuss/channel/members", {"known_member_ids": []}),
            ("/discuss/channel/pinned_messages", {}),
            ("/discuss/channel/join", {}),
        ):
            with self.subTest(route=route):
                self._denied(self._channel_call(route, **params))

    def test_14_privileged_subchannel_and_avatar(self):
        self._login(self.member)
        self._denied(self._json("/discuss/channel/sub_channel/create", {
            "parent_channel_id": self.channel.id, "name": "Forbidden",
        }))
        # Nonempty syntactically valid base64; write guard executes before image processing.
        self._denied(self._channel_call(
            "/discuss/channel/update_avatar", data="aGVsbG8="
        ))

    def test_15_recipient_and_follower_routes(self):
        self._login(self.member)
        thread = {"thread_model": "discuss.channel", "thread_id": self.channel.id}
        for route, params in (
            ("/mail/thread/recipients", thread),
            ("/mail/thread/recipients/get_suggested_recipients", {
                **thread, "partner_ids": [self.outsider.partner_id.id],
            }),
            ("/mail/partner/from_email", {**thread, "emails": ["test@example.invalid"]}),
            ("/mail/thread/subscribe", {
                "res_model": "discuss.channel", "res_id": self.channel.id,
                "partner_ids": [self.outsider.partner_id.id],
            }),
            ("/mail/thread/unsubscribe", {
                "res_model": "discuss.channel", "res_id": self.channel.id,
                "partner_ids": [self.member.partner_id.id],
            }),
        ):
            with self.subTest(route=route):
                self._denied(self._json(route, params))

        # Model-level positive control: ordinary native Discuss remains usable.
        normal_thread = {
            "thread_model": "discuss.channel",
            "thread_id": self.normal.id,
        }
        self._ok(self._json("/mail/thread/recipients", normal_thread))
        self._ok(self._json("/mail/partner/from_email", {
            **normal_thread, "emails": [],
        }))
        # A protected reply cannot be used to suggest recipients in a normal group.
        self._denied(self._json("/mail/thread/recipients", {
            **normal_thread, "message_id": self.message.id,
        }))
        partner_thread = {
            "thread_model": "res.partner",
            "thread_id": self.member.partner_id.id,
        }
        # Verify access to this otherwise ordinary non-Discuss mail.thread.
        self._ok(self._json("/mail/thread/recipients", partner_thread))
        self._denied(self._json("/mail/thread/recipients", {
            **partner_thread, "message_id": self.message.id,
        }))

        # An inaccessible project must also fail closed rather than use an
        # empty Discuss recordset to search for generic recipients.
        self._login(self.outsider)
        self._denied(self._json("/mail/thread/recipients", thread))
        self._denied(self._json(
            "/mail/thread/recipients/get_suggested_recipients",
            {**thread, "partner_ids": [self.manager.partner_id.id]},
        ))

    def test_16_read_markers_and_typing(self):
        self._login(self.member)
        self._ok_void(self._channel_call(
            "/discuss/channel/mark_as_read", last_message_id=self.message.id
        ))
        self._denied(self._channel_call(
            "/discuss/channel/mark_as_read", last_message_id=self.normal_message.id
        ))
        self._denied(self._channel_call(
            "/discuss/channel/set_new_message_separator",
            message_id=self.normal_message.id,
        ))
        self._ok_void(self._channel_call(
            "/discuss/channel/notify_typing", is_typing=True
        ))
        member = self.env["discuss.channel.member"].sudo().search([
            ("channel_id", "=", self.channel.id),
            ("partner_id", "=", self.member.partner_id.id),
        ], limit=1)
        self.assertTrue(member)
        member = self._as_user(member, self.member)
        with self.assertRaises(AccessError):
            member._mark_as_read(self.normal_message.id)
        with self.assertRaises(AccessError):
            member._set_new_message_separator(self.normal_message.id)

        # An attacker cannot mint the server-only native-boundary permit by
        # supplying matching uid/channel/value with a forged context token.
        forged = (
            "forged",
            self.member.id,
            self.channel.id,
            self.normal_message.id,
        )
        with self.assertRaises(AccessError):
            member.with_context(
                _pc_native_separator_grant=forged,
            )._set_new_message_separator(self.normal_message.id)

        # A real project post must succeed even when the native unread
        # separator is message.id + 1 (not necessarily a real message).
        posted = self._as_user(self.channel, self.member).message_post(
            body="PC82 native separator posting regression",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
        self.assertEqual(posted.sudo().res_id, self.channel.id)
        self.assertEqual(posted.sudo().pc_workspace_id.id, self.project_a.id)

        # Native read markers and typing remain available for normal groups.
        self._ok_void(self._json("/discuss/channel/mark_as_read", {
            "channel_id": self.normal.id,
            "last_message_id": self.normal_message.id,
        }))
        self._ok_void(self._json("/discuss/channel/notify_typing", {
            "channel_id": self.normal.id,
            "is_typing": True,
        }))
        self._login(self.outsider)
        self._denied(self._channel_call(
            "/discuss/channel/notify_typing", is_typing=True
        ))

    def test_17_valid_native_guest_cookie(self):
        Guest = self.env["mail.guest"].sudo()
        guest = Guest.create({"name": "PC82 Guest"})
        self.normal.sudo()._add_members(
            guests=guest, post_joined_message=False
        )
        # Confirmed from the uploaded native Odoo 19 mail.guest source.
        token = guest._format_auth_cookie()
        self.assertIsInstance(token, str)
        self.assertEqual(Guest._get_guest_from_token(token).id, guest.id)
        self._login(None)
        cookies = {Guest._cookie_name: token}
        ordinary = self._ok(self._json("/discuss/channel/messages", {
            "channel_id": self.normal.id,
        }, cookies=cookies))
        self.assertIn(self.normal_message.id, ordinary["messages"])
        for route, params in (
            ("/discuss/channel/messages", {"channel_id": self.channel.id}),
            ("/discuss/channel/members", {
                "channel_id": self.channel.id, "known_member_ids": [],
            }),
            ("/discuss/channel/pinned_messages", {"channel_id": self.channel.id}),
            ("/discuss/channel/join", {"channel_id": self.channel.id}),
            ("/mail/message/post", {
                "thread_model": "discuss.channel", "thread_id": self.channel.id,
                "post_data": {"body": "guest forbidden", "message_type": "comment"},
            }),
            ("/mail/message/reaction", {
                "message_id": self.message.id, "content": "👍", "action": "add",
            }),
        ):
            with self.subTest(route=route):
                self._denied(self._json(route, params, cookies=cookies))
        self.assertFalse(self.env["discuss.channel.member"].sudo().search([
            ("channel_id", "=", self.channel.id), ("guest_id", "=", guest.id),
        ]))

    def test_18_cross_channel_links_and_direct_followers(self):
        with self.assertRaises(AccessError):
            self.normal.sudo().write({"parent_channel_id": self.channel.id})
        normal_member = self.env["discuss.channel.member"].sudo().search([
            ("channel_id", "=", self.normal.id),
            ("partner_id", "=", self.member.partner_id.id),
        ], limit=1)
        self.assertTrue(normal_member)
        with self.assertRaises(AccessError):
            normal_member.write({"seen_message_id": self.message.id})
        self._login(self.member)
        self._denied(self._rpc("discuss.channel", "message_subscribe", [
            [self.channel.id], [self.outsider.partner_id.id],
        ]))
        self._denied(self._rpc("discuss.channel", "message_unsubscribe", [
            [self.channel.id], [self.member.partner_id.id],
        ]))


    def _invitation_urls(self, channel):
        # Tokens here belong exclusively to rollback test fixtures.
        token = channel.sudo().uuid
        self.assertTrue(token, "Expected the native fixture invitation token")
        token = quote(token, safe="")
        return (
            f"/chat/{channel.id}/{token}",
            f"/chat/{token}",
            f"/chat/{token}/test-invite",
            f"/meet/{token}",
            f"/meet/{token}/test-invite",
        )

    def _enable_native_token_routes(self):
        # Enable the ordinary token feature inside the test transaction only.
        self.env["ir.config_parameter"].sudo().set_param(
            "mail.chat_from_token", "True"
        )

    def _get_page(self, path, **kwargs):
        return self.url_open(path, allow_redirects=False, **kwargs)

    def _assert_page_denied(self, path, **kwargs):
        response = self._get_page(path, **kwargs)
        self.assertEqual(response.status_code, 404,
                         "Protected native page did not return NotFound")

    def _assert_page_allowed(self, path, **kwargs):
        response = self._get_page(path, **kwargs)
        self.assertIn(response.status_code, (200, 301, 302, 303, 307, 308),
                      "Ordinary native page was not available")
        if response.is_redirect:
            target = urlsplit(response.headers.get("Location", ""))
            self.assertNotIn("/web/login", target.path,
                             "Native positive control redirected to login")
        return response

    def test_19_controller_dispatch_and_ordinary_invitation(self):
        self._enable_native_token_routes()
        self._login(self.member)
        # This is the exact registry routing_map() seen in the local diagnostic.
        targets = {
            "/mail/thread/messages",
            "/mail/thread/recipients",
            "/mail/thread/recipients/get_suggested_recipients",
            "/mail/partner/from_email",
            "/mail/thread/subscribe",
            "/mail/thread/unsubscribe",
            "/discuss/channel/mark_as_read",
            "/discuss/channel/set_new_message_separator",
            "/discuss/channel/notify_typing",
            "/discuss/channel/<int:channel_id>",
            "/chat/<int:channel_id>/<string:invitation_token>",
            "/chat/<string:create_token>",
            "/chat/<string:create_token>/<string:channel_name>",
            "/meet/<string:create_token>",
            "/meet/<string:create_token>/<string:channel_name>",
        }
        expected_module = (
            "odoo.addons.project_collaboration.controllers.discussion_security"
        )
        matches = {path: [] for path in targets}
        for rule in self.env["ir.http"].routing_map().iter_rules():
            if rule.rule in matches:
                matches[rule.rule].append(rule.endpoint)
        for path, endpoints in matches.items():
            with self.subTest(route=path):
                self.assertTrue(endpoints, "Expected native route not registered")
                self.assertTrue(
                    all(
                        getattr(endpoint, "__module__", None) == expected_module
                        for endpoint in endpoints
                    ),
                    f"Custom controller is not the selected endpoint for {path}",
                )

        # Ordinary token features must remain enabled and available.
        for index, path in enumerate(self._invitation_urls(self.normal)):
            with self.subTest(native_invite_variant=index):
                self._assert_page_allowed(path)

    def test_20_protected_invitation_tokens_denied(self):
        self._enable_native_token_routes()
        Member = self.env["discuss.channel.member"].sudo()
        Guest = self.env["mail.guest"].sudo()
        domain = [("channel_id", "=", self.channel.id)]
        before = Member.search(domain).ids
        guests_before = Guest.search_count([])
        for user in (None, self.outsider, self.owner, self.member):
            with self.subTest(user=user.login if user else "public"):
                self._login(user)
                if user != self.member:
                    self._assert_page_denied(
                        f"/discuss/channel/{self.channel.id}"
                    )
                for index, path in enumerate(self._invitation_urls(self.channel)):
                    with self.subTest(invite_variant=index):
                        self._assert_page_denied(path)
        self.assertCountEqual(Member.search(domain).ids, before)
        self.assertEqual(Guest.search_count([]), guests_before)

    def test_21_valid_guest_protected_invitation_denied(self):
        self._enable_native_token_routes()
        Guest = self.env["mail.guest"].sudo()
        guest = Guest.create({"name": "PC82 native invitation guest"})
        self.normal.sudo()._add_members(
            guests=guest, post_joined_message=False
        )
        token = guest._format_auth_cookie()
        self.assertEqual(Guest._get_guest_from_token(token).id, guest.id)
        self._login(None)
        cookies = {Guest._cookie_name: token}
        normal = self._ok(self._json("/discuss/channel/messages", {
            "channel_id": self.normal.id,
        }, cookies=cookies))
        self.assertIn(self.normal_message.id, normal["messages"])
        self._assert_page_allowed(
            self._invitation_urls(self.normal)[0], cookies=cookies
        )
        Member = self.env["discuss.channel.member"].sudo()
        before = Member.search([("channel_id", "=", self.channel.id)]).ids
        for index, path in enumerate(self._invitation_urls(self.channel)):
            with self.subTest(invite_variant=index):
                self._assert_page_denied(path, cookies=cookies)
        self.assertCountEqual(
            Member.search([("channel_id", "=", self.channel.id)]).ids, before
        )
        self.assertFalse(Member.search([
            ("channel_id", "=", self.channel.id),
            ("guest_id", "=", guest.id),
        ]))

    def test_22_invitation_and_direct_page_revocation(self):
        self._enable_native_token_routes()
        self._login(self.member)
        direct = f"/discuss/channel/{self.channel.id}"
        # Native authenticated project entry remains available to an active member.
        self._assert_page_allowed(direct)
        self._as_user(self.project_a, self.manager).action_suspend_member(
            self.member.id, "PC82 invitation regression revocation"
        )
        self._assert_page_denied(direct)
        for index, path in enumerate(self._invitation_urls(self.channel)):
            with self.subTest(invite_variant=index):
                self._assert_page_denied(path)
