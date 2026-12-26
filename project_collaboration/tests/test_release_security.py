from odoo import Command

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


class ReleaseSecurityFixtureMixin(MembershipFixtureMixin):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]
        cls.Channel = cls.env["discuss.channel"]
        cls.Message = cls.env["mail.message"]

        # Create a genuine second-company project.
        # The existing project_b belongs to Company A.

        cls.manager_b = cls._make_user(
            "release_manager_b",
            "project_manager",
            cls.company_b,
        )

        cls.registration_c = cls._as_user(
            cls.Registration,
            cls.owner,
        ).create({
            "name": "PC11 Company B Project",
            "company_id": cls.company_b.id,
            "manager_id": cls.manager_b.id,
        })

        cls.project_c = cls.Workspace.search([
            ("registration_id", "=", cls.registration_c.id),
        ])

        assert len(cls.project_c) == 1

        # Project A: visible to our active member.

        cls.task_a = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "PC11 Authorized Task",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

        # Project B: same company, different manager.

        cls.task_b = cls._as_user(
            cls.Task,
            cls.second_manager,
        ).create({
            "name": "PC11 Same Company Confidential Task",
            "workspace_id": cls.project_b.id,
        })

        # Project C: different company.

        cls.task_c = cls._as_user(
            cls.Task,
            cls.manager_b,
        ).create({
            "name": "PC11 Other Company Confidential Task",
            "workspace_id": cls.project_c.id,
        })

        cls.channel_a = cls.Channel.sudo().search([
            ("workspace_id", "=", cls.project_a.id),
        ])

        assert len(cls.channel_a) == 1

        # Create messages using the member's real permissions.

        cls.discussion_message = cls._as_user(
            cls.channel_a,
            cls.member,
        ).message_post(
            body="PC11 Protected Discussion Content",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

        cls.task_message = cls._as_user(
            cls.task_a,
            cls.member,
        ).message_post(
            body="PC11 Protected Task Chatter Content",
        )

    def _reject(self, operation, exception=AccessError):

        with self.assertRaises(exception):

            with self.env.cr.savepoint():

                operation()


@tagged(
    "post_install",
    "-at_install",
    "pc_release_security",
)
class TestReleaseSecurity(
    ReleaseSecurityFixtureMixin,
    TransactionCase,
):

    # ==================================================
    # MULTI-COMPANY AND PROJECT SECURITY
    # ==================================================

    def test_01_owner_and_company_admin_boundaries(self):

        registration_ids = [
            self.registration_a.id,
            self.registration_b.id,
            self.registration_c.id,
        ]

        owner_registrations = self._as_user(
            self.Registration,
            self.owner,
        ).search([
            ("id", "in", registration_ids),
        ])

        self.assertEqual(
            set(owner_registrations.ids),
            set(registration_ids),
        )

        admin_registrations = self._as_user(
            self.Registration,
            self.admin,
        ).search([
            ("id", "in", registration_ids),
        ])

        self.assertEqual(
            set(admin_registrations.ids),
            {
                self.registration_a.id,
                self.registration_b.id,
            },
        )

        self._reject(
            lambda: self._as_user(
                self.registration_c,
                self.admin,
            ).read(["name"])
        )

        self._reject(
            lambda: self._as_user(
                self.project_a,
                self.admin,
            ).read(["description"])
        )

    def test_02_multi_company_membership_isolation(self):

        workspace_ids = [
            self.project_a.id,
            self.project_b.id,
            self.project_c.id,
        ]

        task_ids = [
            self.task_a.id,
            self.task_b.id,
            self.task_c.id,
        ]

        company_cases = [
            (
                self.company_a | self.company_b,
                [self.project_a.id],
                [self.task_a.id],
            ),
            (
                self.company_a,
                [self.project_a.id],
                [self.task_a.id],
            ),
            (
                self.company_b,
                [],
                [],
            ),
        ]

        for companies, expected_projects, expected_tasks in company_cases:

            with self.subTest(companies=companies.ids):

                Workspace = self._as_user(
                    self.Workspace,
                    self.member,
                    companies,
                )

                Task = self._as_user(
                    self.Task,
                    self.member,
                    companies,
                )

                projects = Workspace.search([
                    ("id", "in", workspace_ids),
                ])

                tasks = Task.search([
                    ("id", "in", task_ids),
                ])

                self.assertEqual(
                    set(projects.ids),
                    set(expected_projects),
                )

                self.assertEqual(
                    set(tasks.ids),
                    set(expected_tasks),
                )

    def test_03_nonmember_search_and_autocomplete(self):

        for user in (
            self.outsider,
            self.foreign_user,
        ):

            with self.subTest(user=user.login):

                Task = self._as_user(
                    self.Task,
                    user,
                )

                domain = [
                    ("id", "=", self.task_a.id),
                ]

                self.assertFalse(
                    Task.search(domain)
                )

                self.assertEqual(
                    Task.search_count(domain),
                    0,
                )

                self.assertEqual(
                    Task.search_read(
                        domain,
                        ["name"],
                    ),
                    [],
                )

                self.assertEqual(
                    Task.name_search(
                        name="PC11 Authorized Task",
                        domain=domain,
                    ),
                    [],
                )

                self._reject(
                    lambda: Task.browse(
                        self.task_a.id,
                    ).read(["name"])
                )

    def test_04_relational_access_and_direct_ids(self):

        task = self._as_user(
            self.task_a,
            self.member,
        )

        self.assertEqual(
            task.workspace_id.id,
            self.project_a.id,
        )

        self.assertEqual(
            task.company_id.id,
            self.company_a.id,
        )

        self.assertEqual(
            task.workspace_id.description,
            self.secret,
        )

        for hidden_task in (
            self.task_b,
            self.task_c,
        ):

            with self.subTest(task=hidden_task.id):

                record = self._as_user(
                    hidden_task,
                    self.member,
                )

                self._reject(
                    lambda: record.read([
                        "name",
                        "workspace_id",
                        "company_id",
                    ])
                )

                self._reject(
                    lambda: record.name
                )

    # ==================================================
    # TASK CRUD AND BUSINESS AUTHORIZATION
    # ==================================================

    def test_05_unauthorized_task_creation(self):

        ManagerTask = self._as_user(
            self.Task,
            self.manager,
        )

        for workspace in (
            self.project_b,
            self.project_c,
        ):

            with self.subTest(workspace=workspace.id):

                self._reject(
                    lambda: ManagerTask.create({
                        "name": "Unauthorized Task",
                        "workspace_id": workspace.id,
                    })
                )

        self._reject(
            lambda: ManagerTask.create({
                "name": "Forged Company Task",
                "workspace_id": self.project_a.id,
                "company_id": self.company_b.id,
            })
        )

        MemberTask = self._as_user(
            self.Task,
            self.member,
        )

        self._reject(
            lambda: MemberTask.create({
                "name": "Unauthorized Member Creation",
                "workspace_id": self.project_a.id,
            })
        )

    def test_06_bulk_write_and_unlink_security(self):

        task = self._as_user(
            self.task_a,
            self.manager,
        )

        # Positive control: manager can update own task.

        task.write({
            "name": "PC11 Authorized Update",
        })

        self.assertEqual(
            task.name,
            "PC11 Authorized Update",
        )

        mixed_tasks = self._as_user(
            self.task_a | self.task_b,
            self.manager,
        )

        self._reject(
            lambda: mixed_tasks.write({
                "name": "PC11 Unauthorized Bulk Update",
            })
        )

        self.assertEqual(
            self.task_a.name,
            "PC11 Authorized Update",
        )

        self.assertEqual(
            self.task_b.name,
            "PC11 Same Company Confidential Task",
        )

        self._reject(
            lambda: task.unlink()
        )

        self.assertTrue(
            self.task_a.exists()
        )

    def test_07_invalid_dates_and_assignments(self):

        task = self._as_user(
            self.task_a,
            self.manager,
        )

        self._reject(
            lambda: task.write({
                "planned_start": "2027-01-10 09:00:00",
                "planned_end": "2027-01-09 09:00:00",
            }),
            ValidationError,
        )

        for user in (
            self.outsider,
            self.foreign_user,
            self.client,
        ):

            with self.subTest(user=user.login):

                self._reject(
                    lambda: task.write({
                        "assigned_user_ids": [
                            Command.set([user.id]),
                        ],
                    }),
                    ValidationError,
                )

        self.assertEqual(
            task.assigned_user_ids.ids,
            [self.member.id],
        )

    def test_08_hierarchy_integrity_and_progress(self):

        Task = self._as_user(
            self.Task,
            self.manager,
        )

        parent = Task.create({
            "name": "PC11 Parent",
            "workspace_id": self.project_a.id,
        })

        child_one = Task.create({
            "name": "PC11 Child One",
            "workspace_id": self.project_a.id,
            "parent_task_id": parent.id,
        })

        child_two = Task.create({
            "name": "PC11 Child Two",
            "workspace_id": self.project_a.id,
            "parent_task_id": parent.id,
        })

        child_one.write({
            "manual_progress": 20.0,
        })

        child_two.write({
            "manual_progress": 60.0,
        })

        self.assertAlmostEqual(
            parent.progress,
            40.0,
        )

        # A parent cannot become its own descendant.

        self._reject(
            lambda: parent.write({
                "parent_task_id": child_one.id,
            }),
            ValidationError,
        )

        # Reject foreign-project parents.

        for foreign_task in (
            self.task_b,
            self.task_c,
        ):

            with self.subTest(task=foreign_task.id):

                self._reject(
                    lambda: child_one.write({
                        "parent_task_id": foreign_task.id,
                    }),
                    AccessError,
                )
                self.assertEqual(
                    child_one.parent_task_id.id,
                    parent.id,
                )

        # Cancelled leaves are excluded from progress.

        child_two.action_transition("cancelled")

        self.assertEqual(
            parent.eligible_leaf_count,
            1,
        )

        self.assertAlmostEqual(
            parent.progress,
            20.0,
        )

    def test_09_completion_and_reopening(self):

        task = self._as_user(
            self.task_a,
            self.manager,
        )

        for state in (
            "to_do",
            "in_progress",
            "in_review",
            "completed",
        ):

            task.action_transition(state)

        self.assertEqual(
            task.state,
            "completed",
        )

        self.assertTrue(task.actual_start)

        self.assertTrue(task.actual_end)

        self.assertTrue(task.last_completed_at)

        self.assertAlmostEqual(
            task.progress,
            100.0,
        )

        previous_completion = task.last_completed_at

        task.action_transition("to_do")

        self.assertEqual(
            task.state,
            "to_do",
        )

        self.assertFalse(task.actual_end)

        self.assertEqual(
            task.last_completed_at,
            previous_completion,
        )

        self.assertAlmostEqual(
            task.progress,
            0.0,
        )

    # ==================================================
    # MEMBERSHIP SECURITY
    # ==================================================

    def test_10_membership_direct_mutation_denied(self):

        Membership = self._as_user(
            self.Membership,
            self.manager,
        )

        domain = [
            ("workspace_id", "=", self.project_a.id),
            ("user_id", "=", self.member.id),
        ]

        self._reject(
            lambda: Membership.create({
                "workspace_id": self.project_a.id,
                "user_id": self.member.id,
                "role": "member",
                "state": "active",
            })
        )

        record = Membership.browse(
            self.membership.id,
        )

        self._reject(
            lambda: record.write({
                "role": "manager",
            })
        )

        self._reject(
            lambda: record.unlink()
        )

        self.assertEqual(
            self.Membership.search_count(domain),
            1,
        )

        self.assertEqual(
            self.membership.role,
            "member",
        )

    # ==================================================
    # EXPORT SECURITY
    # ==================================================

    def test_11_export_respects_membership(self):

        # Enable Odoo's native export capability only
        # for the temporary test account.

        export_group = self.env.ref(
            "base.group_allow_export"
        )

        self.member.write({
            "group_ids": [
                Command.link(export_group.id),
            ],
        })

        task = self._as_user(
            self.task_a,
            self.member,
        )

        result = task.export_data([
            "name",
            "workspace_id/name",
        ])

        self.assertEqual(
            result["datas"][0][0],
            self.task_a.name,
        )

        self.assertEqual(
            result["datas"][0][1],
            self.project_a.name,
        )

        for hidden_task in (
            self.task_b,
            self.task_c,
        ):

            with self.subTest(task=hidden_task.id):

                self._reject(
                    lambda: self._as_user(
                        hidden_task,
                        self.member,
                    ).export_data([
                        "name",
                        "workspace_id/name",
                    ])
                )

    # ==================================================
    # CROSS-FEATURE MEMBERSHIP REVOCATION
    # ==================================================

    def _assert_member_communication_access(self):

        channel = self._as_user(
            self.channel_a,
            self.member,
        )

        channel.read(["name"])

        for message in (
            self.discussion_message,
            self.task_message,
        ):

            record = self._as_user(
                message,
                self.member,
            )

            self.assertTrue(
                record.read(["body"])
            )

    def _assert_access_revoked(self):

        Task = self._as_user(
            self.Task,
            self.member,
        )

        Message = self._as_user(
            self.Message,
            self.member,
        )

        self.assertFalse(
            Task.with_context(
                active_test=False,
            ).search([
                ("id", "=", self.task_a.id),
            ])
        )

        protected_records = [
            (self.project_a, "name"),
            (self.task_a, "name"),
            (self.channel_a, "name"),
            (self.discussion_message, "body"),
            (self.task_message, "body"),
        ]

        for record, field in protected_records:

            with self.subTest(model=record._name):

                caller_record = self._as_user(
                    record,
                    self.member,
                ).with_context(
                    active_test=False,
                )

                self._reject(
                    lambda: caller_record.read([field])
                )

        self.assertFalse(
            Message.search([
                ("id", "in", [
                    self.discussion_message.id,
                    self.task_message.id,
                ]),
            ])
        )

        self._reject(
            lambda: self._as_user(
                self.channel_a,
                self.member,
            ).message_post(
                body="Unauthorized after revocation",
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
        )

        self._reject(
            lambda: self._as_user(
                self.task_a,
                self.member,
            ).message_post(
                body="Unauthorized after revocation",
            )
        )

    def test_12_suspension_revokes_multiple_features(self):

        self._assert_member_communication_access()

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_suspend_member(
            self.member.id,
            "Phase 11 suspension verification",
        )

        self._assert_access_revoked()

    def test_13_removal_revokes_multiple_features(self):

        self._assert_member_communication_access()

        project = self._as_user(
            self.project_a,
            self.manager,
        )

        project.action_remove_member(
            self.member.id,
            "Phase 11 removal verification",
        )

        self._assert_access_revoked()

        # Retention policy: history is not destroyed.

        self.assertTrue(
            self.discussion_message.sudo().exists()
        )

        self.assertTrue(
            self.task_message.sudo().exists()
        )
