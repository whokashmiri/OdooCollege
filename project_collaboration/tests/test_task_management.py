from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import (
    AccessError,
    ValidationError,
    UserError,
)
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_task")
class TestTaskManagement(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Task = cls.env["project.task.item"]
        cls.Tag = cls.env["project.task.tag"]

        cls.task_secret = (
            "PC5-PROTECTED-TASK-CONTENT-93521"
        )

        cls.task = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "Implement Customer API",
            "workspace_id": cls.project_a.id,
            "description": cls.task_secret,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
            "estimated_hours": 16.0,
            "priority": "high",
        })

    def _manager_task(self):
        return self._as_user(
            self.task,
            self.manager,
        )

    def _member_task(self):
        return self._as_user(
            self.task,
            self.member,
        )

    def _manager_project(self):
        return self._as_user(
            self.project_a,
            self.manager,
        )

    def _admin_project(self):
        return self._as_user(
            self.project_a,
            self.admin,
        )

    def _reject(self, exception, operation):
        with self.assertRaises(exception):
            with self.env.cr.savepoint():
                operation()

    def _complete_task(self):
        task = self._manager_task()

        task.action_transition("to_do")
        task.action_transition("in_progress")
        task.action_transition("in_review")
        task.action_transition("completed")

    def test_01_task_creation_identity(self):
        self.assertTrue(
            self.task.reference.startswith("TSK-")
        )

        self.assertEqual(
            self.task.workspace_id,
            self.project_a,
        )

        self.assertEqual(
            self.task.company_id,
            self.company_a,
        )

        self.assertEqual(
            self.task.created_by_id,
            self.manager,
        )

        self.assertEqual(self.task.state, "new")
        self.assertEqual(self.task.progress, 0.0)

        second = self._as_user(
            self.Task,
            self.manager,
        ).create({
            "name": "Second Task",
            "workspace_id": self.project_a.id,
        })

        self.assertNotEqual(
            second.reference,
            self.task.reference,
        )

    def test_02_unauthorized_creation_denied(self):
        for user in (
            self.member,
            self.outsider,
            self.admin,
            self.client,
            self.foreign_user,
        ):
            with self.subTest(user=user.login):
                model = self._as_user(
                    self.Task,
                    user,
                )

                self._reject(
                    AccessError,
                    lambda: model.create({
                        "name": "Unauthorized task",
                        "workspace_id": self.project_a.id,
                    }),
                )

        self._reject(
            AccessError,
            lambda: self._as_user(
                self.Task,
                self.manager,
            ).create({
                "name": "Cross-project task",
                "workspace_id": self.project_b.id,
            }),
        )

    def test_03_member_can_read_project_tasks(self):
        result = self._member_task().read([
            "description",
        ])

        self.assertEqual(
            result[0]["description"],
            self.task_secret,
        )

        project = self._manager_project()

        project.action_invite_member(
            self.outsider.id,
            "member",
            "Additional project participant",
        )

        project.action_activate_member(
            self.outsider.id,
            "Participant approved",
        )

        task = self._as_user(
            self.task,
            self.outsider,
        )

        self.assertEqual(
            task.read(["description"])[0]["description"],
            self.task_secret,
        )

        self.assertNotIn(
            self.outsider,
            self.task.assigned_user_ids,
        )

    def test_04_unauthorized_record_discovery(self):
        for user in (
            self.outsider,
            self.foreign_user,
            self.admin,
            self.client,
            self.second_manager,
        ):
            with self.subTest(user=user.login):
                model = self._as_user(
                    self.Task,
                    user,
                )

                self._reject(
                    AccessError,
                    lambda: model.browse(
                        self.task.id
                    ).read(["description"]),
                )

                try:
                    with self.env.cr.savepoint():
                        records = model.search_read(
                            [
                                ("id", "=", self.task.id),
                            ],
                            ["description"],
                        )

                        self.assertFalse(records)

                        names = model.name_search(
                            self.task.name,
                        )

                        self.assertNotIn(
                            self.task.id,
                            [
                                record_id
                                for record_id, label in names
                            ],
                        )

                except AccessError:
                    pass

    def test_05_owner_global_exception(self):
        task = self._as_user(
            self.task,
            self.owner,
            self.company_b,
        )

        self.assertEqual(
            task.read(["description"])[0]["description"],
            self.task_secret,
        )

        task.write({
            "priority": "critical",
        })

        self.assertEqual(
            self.task.priority,
            "critical",
        )

    def test_06_membership_role_over_application_role(self):
        admin_project = self._admin_project()

        admin_project.action_invite_member(
            self.second_manager.id,
            "member",
            "Ordinary project membership",
        )

        admin_project.action_activate_member(
            self.second_manager.id,
            "Approved ordinary membership",
        )

        task = self._as_user(
            self.task,
            self.second_manager,
        )

        self._reject(
            AccessError,
            lambda: task.write({
                "priority": "critical",
            }),
        )

        self._manager_task().write({
            "assigned_user_ids": [
                Command.link(self.second_manager.id),
            ],
        })

        task.write({
            "progress": 20.0,
        })

        self.assertEqual(self.task.progress, 20.0)



    def test_07_invalid_membership_states_rejected(self):
        project = self._manager_project()
        task = self._manager_task()

        project.action_invite_member(
            self.outsider.id,
            "member",
            "Assignment eligibility test",
        )

        def attempt_assignment():
            task.write({
                "assigned_user_ids": [
                    Command.link(self.outsider.id),
                ],
            })

        self._reject(
            ValidationError,
            attempt_assignment,
        )

        project.action_activate_member(
            self.outsider.id,
            "Activate participant",
        )

        project.action_suspend_member(
            self.outsider.id,
            "Suspend participant",
        )

        self._reject(
            ValidationError,
            attempt_assignment,
        )

        project.action_remove_member(
            self.outsider.id,
            "Remove participant",
        )

        self._reject(
            ValidationError,
            attempt_assignment,
        )

        project.action_invite_member(
            self.client.id,
            "client",
            "Client membership",
        )

        project.action_activate_member(
            self.client.id,
            "Activate client",
        )

        self._reject(
            ValidationError,
            lambda: task.write({
                "assigned_user_ids": [
                    Command.link(self.client.id),
                ],
            }),
        )

    def test_08_cross_project_assignment_rejected(self):
        for user in (
            self.foreign_user,
            self.second_manager,
        ):
            with self.subTest(user=user.login):
                self._reject(
                    ValidationError,
                    lambda: self._manager_task().write({
                        "assigned_user_ids": [
                            Command.link(user.id),
                        ],
                    }),
                )

    def test_09_destructive_commands_denied(self):
        task = self._manager_task()

        commands = [
            Command.create({"name": "Forbidden user"}),
            Command.update(
                self.member.id,
                {"name": "Unauthorized user edit"},
            ),
            Command.delete(self.member.id),
        ]

        for command in commands:
            with self.subTest(command=command):
                self._reject(
                    AccessError,
                    lambda: task.write({
                        "assigned_user_ids": [command],
                    }),
                )

        self._reject(
            AccessError,
            lambda: task.write({
                "tag_ids": [
                    Command.create({
                        "name": "Unauthorized inline tag",
                    }),
                ],
            }),
        )

    def test_10_tag_project_consistency(self):
        tag_a = self._as_user(
            self.Tag,
            self.manager,
        ).create({
            "name": "Backend",
            "workspace_id": self.project_a.id,
        })

        tag_b = self._as_user(
            self.Tag,
            self.second_manager,
        ).create({
            "name": "Reporting",
            "workspace_id": self.project_b.id,
        })

        task = self._manager_task()

        task.write({
            "tag_ids": [
                Command.link(tag_a.id),
            ],
        })

        self.assertIn(tag_a, self.task.tag_ids)

        self._reject(
            ValidationError,
            lambda: task.write({
                "tag_ids": [
                    Command.link(tag_b.id),
                ],
            }),
        )

        self._reject(
            AccessError,
            lambda: self._as_user(
                tag_a,
                self.member,
            ).write({
                "name": "Unauthorized tag edit",
            }),
        )

    def test_11_invalid_dates_and_numbers(self):
        task = self._manager_task()
        now = fields.Datetime.now()

        self._reject(
            ValidationError,
            lambda: task.write({
                "planned_start": now,
                "planned_end": now - timedelta(hours=1),
            }),
        )

        for values in (
            {"estimated_hours": -1},
            {"actual_hours": -1},
            {"progress": -10},
            {"progress": 100},
            {"progress": 101},
        ):
            self._reject(
                ValidationError,
                lambda: task.write(values),
            )

        task.write({
            "planned_start": now,
            "planned_end": now + timedelta(hours=4),
            "estimated_hours": 4,
        })

        self.assertEqual(
            self.task.estimated_hours,
            4.0,
        )

    def test_12_protected_task_fields(self):
        task = self._manager_task()

        for values in (
            {"workspace_id": self.project_b.id},
            {"company_id": self.company_b.id},
            {"reference": "FORGED"},
            {"created_by_id": self.owner.id},
            {"state": "completed"},
            {"actual_start": fields.Datetime.now()},
            {"actual_end": fields.Datetime.now()},
            {"last_completed_at": fields.Datetime.now()},
            {"assignment_history": "Forged history"},
        ):
            self._reject(
                AccessError,
                lambda: task.write(values),
            )

    def test_13_context_defaults_cannot_forge_state(self):
        model = self._as_user(
            self.Task,
            self.manager,
        ).with_context(
            default_state="completed",
            default_progress=100,
            default_created_by_id=self.owner.id,
        )

        task = model.create({
            "name": "Context security test",
            "workspace_id": self.project_a.id,
        })

        self.assertEqual(task.state, "new")
        self.assertEqual(task.progress, 0.0)
        self.assertEqual(
            task.created_by_id.id,
            self.manager.id,
        )

    def test_14_member_field_permissions(self):
        task = self._member_task()

        task.write({
            "progress": 45.0,
            "actual_hours": 6.0,
        })

        self.assertEqual(
            self.task.progress,
            45.0,
        )

        self.assertEqual(
            self.task.actual_hours,
            6.0,
        )

        for values in (
            {"description": "Unauthorized"},
            {"priority": "critical"},
            {"estimated_hours": 100},
            {"assigned_user_ids": [Command.clear()]},
            {"state": "completed"},
        ):
            self._reject(
                AccessError,
                lambda: task.write(values),
            )

        self._manager_task().write({
            "assigned_user_ids": [
                Command.clear(),
            ],
        })

        self._reject(
            AccessError,
            lambda: task.write({
                "progress": 50.0,
            }),
        )



    def test_15_valid_workflow(self):
        manager_task = self._manager_task()
        member_task = self._member_task()

        manager_task.action_transition("to_do")

        member_task.action_transition(
            "in_progress"
        )

        self.assertTrue(
            self.task.actual_start
        )

        member_task.action_transition(
            "blocked"
        )

        member_task.action_transition(
            "in_progress"
        )

        member_task.action_transition(
            "in_review"
        )

        manager_task.action_transition(
            "completed"
        )

        self.assertEqual(
            self.task.state,
            "completed",
        )

        self.assertEqual(
            self.task.progress,
            100.0,
        )

        self.assertTrue(
            self.task.actual_end
        )

        self.assertEqual(
            self.task.actual_end,
            self.task.last_completed_at,
        )

    def test_16_invalid_workflow_rejected(self):
        manager_task = self._manager_task()
        member_task = self._member_task()

        self._reject(
            ValidationError,
            lambda: manager_task.action_transition(
                "completed"
            ),
        )

        self._reject(
            AccessError,
            lambda: member_task.action_transition(
                "to_do"
            ),
        )

        manager_task.action_transition("to_do")

        manager_task.write({
            "assigned_user_ids": [
                Command.clear(),
            ],
        })

        self._reject(
            ValidationError,
            lambda: manager_task.action_transition(
                "in_progress"
            ),
        )

        manager_task.write({
            "assigned_user_ids": [
                Command.link(self.member.id),
            ],
        })

        member_task.action_transition(
            "in_progress"
        )

        member_task.action_transition(
            "in_review"
        )

        self._reject(
            AccessError,
            lambda: member_task.action_transition(
                "completed"
            ),
        )

    def test_17_reopen_completed_task(self):
        self._complete_task()

        original_start = self.task.actual_start
        original_completion = self.task.actual_end

        self._manager_task().action_transition(
            "to_do"
        )

        self.assertEqual(self.task.state, "to_do")
        self.assertFalse(self.task.actual_end)
        self.assertEqual(self.task.progress, 0.0)

        self.assertEqual(
            self.task.actual_start,
            original_start,
        )

        self.assertEqual(
            self.task.last_completed_at,
            original_completion,
        )

    def test_18_overdue_and_cancelled_tasks(self):
        task = self._manager_task()

        task.write({
            "deadline": (
                fields.Datetime.now()
                - timedelta(hours=1)
            ),
        })

        self.assertTrue(self.task.is_overdue)

        task.action_transition("cancelled")

        self.assertFalse(self.task.is_overdue)

        self._reject(
            ValidationError,
            lambda: task.action_transition(
                "to_do"
            ),
        )

        self._reject(
            ValidationError,
            lambda: task.write({
                "progress": 30.0,
            }),
        )



    def test_19_suspension_revokes_assignment(self):
        self._manager_project().action_suspend_member(
            self.member.id,
            "Task assignment revocation",
        )

        self.assertTrue(self.task.exists())

        self.assertNotIn(
            self.member,
            self.task.assigned_user_ids,
        )

        self.assertIn(
            "Membership eligibility revoked",
            self.task.assignment_history,
        )

        self._reject(
            AccessError,
            lambda: self._member_task().read([
                "description",
            ]),
        )

        self._manager_project().action_activate_member(
            self.member.id,
            "Membership restored",
        )

        self.assertNotIn(
            self.member,
            self.task.assigned_user_ids,
        )

        self.assertEqual(
            self._member_task().read([
                "description",
            ])[0]["description"],
            self.task_secret,
        )

        self._reject(
            AccessError,
            lambda: self._member_task().write({
                "progress": 25.0,
            }),
        )

    def test_20_native_eligibility_revocation(self):
        group = self.env.ref(
            "project_collaboration."
            "group_collaboration_project_member"
        )

        self.member.write({
            "group_ids": [
                Command.unlink(group.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self.assertNotIn(
            self.member,
            self.task.assigned_user_ids,
        )

        self.member.write({
            "group_ids": [
                Command.link(group.id),
            ],
        })

        self.assertEqual(
            self.membership.state,
            "suspended",
        )

        self.assertFalse(
            self.task.assigned_user_ids
        )

    def test_21_project_completion_protection(self):
        project = self._manager_project()

        project.action_plan()
        project.action_start()

        self._reject(
            ValidationError,
            project.action_complete,
        )

        self._complete_task()

        project.action_complete()

        self.assertEqual(
            self.project_a.state,
            "completed",
        )

        self._reject(
            ValidationError,
            lambda: self._as_user(
                self.Task,
                self.manager,
            ).create({
                "name": "Forbidden terminal task",
                "workspace_id": self.project_a.id,
            }),
        )

        self._reject(
            ValidationError,
            lambda: self._manager_task()
            .action_transition("to_do"),
        )

    def test_22_related_record_disclosure(self):
        membership = self._as_user(
            self.membership,
            self.admin,
        )

        operations = [
            lambda: membership.web_read({
                "workspace_id": {
                    "fields": {
                        "task_ids": {
                            "fields": {
                                "description": {},
                            },
                        },
                    },
                },
            }),
            lambda: membership.export_data([
                "workspace_id/task_ids/description",
            ]),
        ]

        for operation in operations:
            try:
                with self.env.cr.savepoint():
                    result = operation()

                    self.assertNotIn(
                        self.task_secret,
                        str(result),
                    )

            except (AccessError, UserError):
                pass

        try:
            with self.env.cr.savepoint():
                records = self._as_user(
                    self.Membership,
                    self.admin,
                ).search([
                    ("id", "=", self.membership.id),
                    (
                        "workspace_id",
                        "any",
                        [
                            (
                                "task_ids",
                                "any",
                                [
                                    (
                                        "description",
                                        "=",
                                        self.task_secret,
                                    ),
                                ],
                            ),
                        ],
                    ),
                ])

                self.assertFalse(records)

        except AccessError:
            pass

    def test_23_history_and_deletion_protection(self):
        owner_task = self._as_user(
            self.task,
            self.owner,
        )

        self._reject(
            AccessError,
            owner_task.unlink,
        )

        self._reject(
            AccessError,
            owner_task.copy,
        )

        self._manager_task().write({
            "assigned_user_ids": [
                Command.clear(),
            ],
        })

        self.assertIn(
            "Assignment updated",
            self.task.assignment_history,
        )

        self.assertTrue(self.task.exists())

        self._reject(
            AccessError,
            lambda: owner_task.write({
                "assignment_history": False,
            }),
        )

    def test_24_security_guard_integration(self):
        guard = self.env.ref(
            "project_collaboration.security_guard"
        )

        previous_epoch = guard.epoch

        self._manager_task().write({
            "progress": 25.0,
        })

        self.assertNotEqual(
            guard.epoch,
            previous_epoch,
        )

        previous_epoch = guard.epoch

        self._manager_task().action_transition(
            "to_do"
        )

        self.assertNotEqual(
            guard.epoch,
            previous_epoch,
        )

        previous_epoch = guard.epoch

        self._manager_project().action_remove_member(
            self.member.id,
            "Guard integration test",
        )

        self.assertNotEqual(
            guard.epoch,
            previous_epoch,
        )

        self.assertEqual(
            self.membership.state,
            "removed",
        )

        self.assertFalse(
            self.task.assigned_user_ids
        )
