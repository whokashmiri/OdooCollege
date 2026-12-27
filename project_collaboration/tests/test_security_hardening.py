import json

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from unittest.mock import patch

from .test_release_security import (
    ReleaseSecurityFixtureMixin,
)


MODULE = "project_collaboration"


@tagged(
    "post_install",
    "-at_install",
    "pc_security_hardening",
)
class TestSecurityHardening(
    ReleaseSecurityFixtureMixin,
    TransactionCase,
):

    # ==================================================
    # GLOBAL AND GROUP RULE COMPOSITION
    # ==================================================

    def test_01_global_boundary_overrides_group_rule(self):

        member_group = self.env.ref(
            f"{MODULE}."
            "group_collaboration_project_member"
        )

        task_model = self.env[
            "ir.model"
        ]._get("project.task.item")

        # Deliberately permissive group rule.
        #
        # This exists only inside the rolled-back
        # automated test transaction.

        self.env["ir.rule"].sudo().create({
            "name": "PC11 Temporary Permissive Group Rule",
            "model_id": task_model.id,
            "groups": [
                Command.set([member_group.id]),
            ],
            "domain_force": "[(1, '=', 1)]",
            "perm_read": True,
            "perm_write": False,
            "perm_create": False,
            "perm_unlink": False,
        })

        task_ids = [
            self.task_a.id,
            self.task_b.id,
            self.task_c.id,
        ]

        Task = self._as_user(
            self.Task,
            self.member,
        )

        records = Task.search([
            ("id", "in", task_ids),
        ])

        # The permissive group rule must not bypass
        # the mandatory membership boundary.

        self.assertEqual(
            set(records.ids),
            {self.task_a.id},
        )

        hidden_tasks = (
            self.task_b,
            self.task_c,
        )

        for hidden in hidden_tasks:

            with self.subTest(task=hidden.id):

                self._reject(
                    lambda: Task.browse(
                        hidden.id,
                    ).read([
                        "name",
                        "description",
                    ]),
                    AccessError,
                )

    # ==================================================
    # COMBINED ADMINISTRATIVE AND PARTICIPATION ROLES
    # ==================================================

    def test_02_combined_roles_and_revocation(self):

        member_group = self.env.ref(
            f"{MODULE}."
            "group_collaboration_project_member"
        )

        # The existing admin already has an active
        # company administration assignment for A.

        self.admin.write({
            "group_ids": [
                Command.link(member_group.id),
            ],
        })

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_invite_member(
            self.admin.id,
            "member",
            "Combined role security test",
        )

        project.action_activate_member(
            self.admin.id,
            "Combined role activation",
        )

        Task = self._as_user(
            self.Task,
            self.admin,
        )

        Registration = self._as_user(
            self.Registration,
            self.admin,
        )

        Dashboard = self._as_user(
            self.env["project.dashboard.service"],
            self.admin,
        )

        task_ids = [
            self.task_a.id,
            self.task_b.id,
            self.task_c.id,
        ]

        registration_ids = [
            self.registration_a.id,
            self.registration_b.id,
            self.registration_c.id,
        ]

        # Administrative registration access remains
        # restricted to the assigned company.

        registrations = Registration.search([
            ("id", "in", registration_ids),
        ])

        self.assertEqual(
            set(registrations.ids),
            {
                self.registration_a.id,
                self.registration_b.id,
            },
        )

        # Private task access comes from membership,
        # not company administration authority.

        tasks = Task.search([
            ("id", "in", task_ids),
        ])

        self.assertEqual(
            tasks.ids,
            [self.task_a.id],
        )

        # Company reporting cannot disclose private
        # task names, even for a combined-role user.

        company_dashboard = (
            Dashboard.pc_get_dashboard_ui(
                "company",
            )
        )

        payload = json.dumps(
            company_dashboard,
            default=str,
        )

        for task in (
            self.task_a,
            self.task_b,
            self.task_c,
        ):

            self.assertNotIn(
                task.name,
                payload,
            )

        # Active project membership permits discussion
        # history access.

        message = self._as_user(
            self.discussion_message,
            self.admin,
        )

        self.assertTrue(
            message.read(["body"])
        )

        # Remove only the project membership.
        # Company administrator authority is retained.

        project.action_remove_member(
            self.admin.id,
            "Combined role membership revocation",
        )

        self.assertEqual(
            set(
                Registration.search([
                    ("id", "in", registration_ids),
                ]).ids
            ),
            {
                self.registration_a.id,
                self.registration_b.id,
            },
        )

        self.assertFalse(
            Task.search([
                ("id", "in", task_ids),
            ])
        )

        self._reject(
            lambda: message.read(["body"]),
            AccessError,
        )

        self._reject(
            lambda: Task.browse(
                self.task_a.id,
            ).read(["name"]),
            AccessError,
        )

    # ==================================================
    # ARCHIVED PROJECT SECURITY
    # ==================================================

    def test_03_archived_project_isolation(self):

        manager = self.second_manager

        workspace = self._as_user(
            self.project_b,
            manager,
        )

        task = self._as_user(
            self.task_b,
            manager,
        )

        channel = self.Channel.sudo().search([
            ("workspace_id", "=", workspace.id),
        ])

        self.assertEqual(
            len(channel),
            1,
        )

        manager_channel = self._as_user(
            channel,
            manager,
        )

        message = manager_channel.message_post(
            body="PC11 Archived Project Protected History",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        # Close the task before closing the project.

        task.action_transition("cancelled")

        workspace.action_plan()

        workspace.action_start()

        workspace.action_complete()

        owner_workspace = self._as_user(
            self.project_b,
            self.owner,
        )

        owner_workspace.action_archive()

        self.assertFalse(
            owner_workspace.active
        )

        self.assertEqual(
            owner_workspace.state,
            "completed",
        )

        # Approved retention policy:
        # active members may read retained history.

        manager_message = self._as_user(
            message,
            manager,
        )

        self.assertTrue(
            manager_message.read(["body"])
        )

        # Archived discussion history is read-only.

        self._reject(
            lambda: manager_channel.message_post(
                body="Unauthorized archived project post",
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            ),
            AccessError,
        )

        # Other users must not obtain archived content
        # by disabling active-record filtering.

        for user in (
            self.member,
            self.outsider,
            self.foreign_user,
        ):

            with self.subTest(user=user.login):

                Workspace = self._as_user(
                    self.Workspace,
                    user,
                ).with_context(
                    active_test=False,
                )

                Task = self._as_user(
                    self.Task,
                    user,
                ).with_context(
                    active_test=False,
                )

                Message = self._as_user(
                    self.Message,
                    user,
                ).with_context(
                    active_test=False,
                )

                self.assertFalse(
                    Workspace.search([
                        (
                            "id",
                            "=",
                            self.project_b.id,
                        ),
                    ])
                )

                self.assertFalse(
                    Task.search([
                        (
                            "id",
                            "=",
                            self.task_b.id,
                        ),
                    ])
                )

                self.assertFalse(
                    Message.search([
                        (
                            "id",
                            "=",
                            message.id,
                        ),
                    ])
                )

                self._reject(
                    lambda: Workspace.browse(
                        self.project_b.id,
                    ).read(["description"]),
                    AccessError,
                )

                self._reject(
                    lambda: Task.browse(
                        self.task_b.id,
                    ).read(["name"]),
                    AccessError,
                )

                self._reject(
                    lambda: Message.browse(
                        message.id,
                    ).read(["body"]),
                    AccessError,
                )

        self.assertTrue(
            message.sudo().exists()
        )
        
    def test_04_dynamic_channel_authorization(self):

        channel = self._as_user(
            self.channel_a,
            self.member,
        )

        Security = self.env[
            "project.communication.security"
        ]

        # Verify the normal positive case.
        self.assertTrue(
            channel.read(["name"])
        )

        # Simulate a messaging identity becoming
        # ineligible while membership still exists.
        with patch.object(
            type(Security),
            "_has_access",
            return_value=False,
        ):

            self.assertFalse(
                channel.search([
                    ("id", "=", channel.id),
                ])
            )

            self._reject(
                lambda: channel.check_access("read"),
                AccessError,
            )

            self._reject(
                lambda: channel.read(["name"]),
                AccessError,
            )
            
    def test_05_protected_discussion_delivery_denied(self):

        for model_name in (
            "mail.notification",
            "mail.mail",
            "mail.message.schedule",
        ):

            Model = self.env[model_name].sudo()

            with self.subTest(model=model_name):

                self.assertFalse(
                    Model.search([
                        (
                            "mail_message_id",
                            "=",
                            self.discussion_message.id,
                        ),
                    ])
                )

                self._reject(
                    lambda: Model.create({
                        "mail_message_id":
                            self.discussion_message.id,
                    }),
                    AccessError,
                )

                ModelWithDefaults = Model.with_context(
                    default_mail_message_id=(
                        self.discussion_message.id
                    ),
                )

                self._reject(
                    lambda: ModelWithDefaults.create({}),
                    AccessError,
                )

        Notification = self._as_user(
            self.env["mail.notification"],
            self.member,
        )

        self._reject(
            lambda: Notification.create({
                "mail_message_id":
                    self.discussion_message.id,
                "res_partner_id":
                    self.outsider.partner_id.id,
                "notification_type": "inbox",
            }),
            AccessError,
        )
        
    def test_06_discussion_attachment_creation_denied(self):

        targets = [
            (
                "discuss.channel",
                self.channel_a.id,
            ),
            (
                "mail.message",
                self.discussion_message.id,
            ),
        ]

        for user in (
            self.manager,
            self.member,
            self.outsider,
        ):

            Attachment = self._as_user(
                self.env["ir.attachment"],
                user,
            )

            for model_name, record_id in targets:

                with self.subTest(
                    user=user.login,
                    model=model_name,
                ):

                    self._reject(
                        lambda: Attachment.create({
                            "name": "Forbidden.txt",
                            "raw": b"PC11 private content",
                            "res_model": model_name,
                            "res_id": record_id,
                            "public": True,
                        }),
                        AccessError,
                    )

        Attachment = self.env[
            "ir.attachment"
        ].sudo()

        for model_name, record_id in targets:

            with self.subTest(
                target=model_name,
            ):

                self._reject(
                    lambda: Attachment.create({
                        "name": "Forbidden.txt",
                        "raw": b"PC11 private content",
                        "res_model": model_name,
                        "res_id": record_id,
                    }),
                    AccessError,
                )

                self._reject(
                    lambda: Attachment.with_context(
                        default_res_model=model_name,
                        default_res_id=record_id,
                    ).create({
                        "name": "Forbidden default.txt",
                        "raw": b"PC11 private content",
                    }),
                    AccessError,
                )
                
    
    
    
    def test_07_attachment_rebinding_denied(self):

        Attachment = self.env[
            "ir.attachment"
        ].sudo()

        attachment = Attachment.create({

            "name": "Ordinary attachment.txt",

            "raw": b"Ordinary native attachment",

            "public": False,

        })

        self.assertTrue(attachment.exists())

        for model_name, record_id in (
            (
                "discuss.channel",
                self.channel_a.id,
            ),
            (
                "mail.message",
                self.discussion_message.id,
            ),
        ):

            with self.subTest(
                model=model_name,
            ):

                self._reject(
                    lambda: attachment.write({
                        "res_model": model_name,
                        "res_id": record_id,
                        "public": True,
                    }),
                    AccessError,
                )

        self.assertFalse(
            attachment.public
        )
        
        
        
    def test_08_discussion_followers_denied(self):

        Followers = self.env[
            "mail.followers"
        ].sudo()

        for user in (
            self.manager,
            self.member,
            self.outsider,
        ):

            values = {

                "res_model": "discuss.channel",

                "res_id": self.channel_a.id,

                "partner_id": user.partner_id.id,

            }

            with self.subTest(
                user=user.login,
            ):

                self._reject(
                    lambda: Followers.create(values),
                    AccessError,
                )

        self._reject(
            lambda: Followers.with_context(
                default_res_model="discuss.channel",
                default_res_id=self.channel_a.id,
            ).create({
                "partner_id":
                    self.outsider.partner_id.id,
            }),
            AccessError,
        )
        
        
        
    def test_09_discussion_export_denied(self):

        export_group = self.env.ref(
            "base.group_allow_export"
        )

        for user in (
            self.outsider,
            self.foreign_user,
        ):

            # Grant native export capability only
            # to the temporary automated test user.
            user.sudo().write({
                "group_ids": [
                    Command.link(export_group.id),
                ],
            })

            self.assertTrue(
                user.has_group(
                    "base.group_allow_export"
                )
            )

            channel = self._as_user(
                self.channel_a,
                user,
            )

            message = self._as_user(
                self.discussion_message,
                user,
            )

            with self.subTest(
                user=user.login,
            ):

                self._reject(
                    lambda: channel.export_data([
                        "name",
                    ]),
                    AccessError,
                )

                self._reject(
                    lambda: message.export_data([
                        "body",
                    ]),
                    AccessError,
                )

        for user in (
            self.outsider,
            self.foreign_user,
        ):

            channel = self._as_user(
                self.channel_a,
                user,
            )

            message = self._as_user(
                self.discussion_message,
                user,
            )

            with self.subTest(
                user=user.login,
            ):

                self._reject(
                    lambda: channel.export_data([
                        "name",
                    ]),
                    AccessError,
                )

                self._reject(
                    lambda: message.export_data([
                        "body",
                    ]),
                    AccessError,
                )