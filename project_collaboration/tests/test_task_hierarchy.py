
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged("post_install", "-at_install", "pc_hierarchy")
class TestTaskHierarchy(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.company_a.write({
            "workspace_max_task_depth": 5,
        })

        cls.Task = cls.env["project.task.item"]

        cls.root = cls._as_user(
            cls.Task,
            cls.manager,
        ).create({
            "name": "Root Task",
            "workspace_id": cls.project_a.id,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

    def _manager_task(self, task):
        return self._as_user(
            task,
            self.manager,
        )

    def _new_task(
        self,
        name,
        parent=None,
        assigned=True,
    ):
        values = {
            "name": name,
            "workspace_id": self.project_a.id,
        }

        if parent:
            values["parent_task_id"] = parent.id

        if assigned:
            values["assigned_user_ids"] = [
                Command.set([self.member.id]),
            ]

        return self._as_user(
            self.Task,
            self.manager,
        ).create(values)

    def _reject(self, exception, operation):
        with self.assertRaises(exception):
            with self.env.cr.savepoint():
                operation()

    def _complete(self, task):
        task = self._manager_task(task)

        task.action_transition("to_do")
        task.action_transition("in_progress")
        task.action_transition("in_review")
        task.action_transition("completed")

    def test_01_nested_tasks_and_depth(self):
        child = self._new_task("Child", self.root)

        grandchild = self._new_task(
            "Grandchild",
            child,
        )

        self.assertEqual(
            self.root.hierarchy_depth,
            1,
        )

        self.assertEqual(
            child.hierarchy_depth,
            2,
        )

        self.assertEqual(
            grandchild.hierarchy_depth,
            3,
        )

        self.assertIn(
            child,
            self.root.child_task_ids,
        )

        self.assertIn(
            grandchild,
            child.child_task_ids,
        )

        self.assertEqual(
            grandchild.parent_path,
            f"{self.root.id}/{child.id}/{grandchild.id}/",
        )

        self.assertFalse(self.root.is_leaf_task)
        self.assertTrue(grandchild.is_leaf_task)

    def test_02_same_company_cross_project_parent(self):
        other = self._as_user(
            self.Task,
            self.second_manager,
        ).create({
            "name": "Other Project Task",
            "workspace_id": self.project_b.id,
        })

        owner_task = self._as_user(
            self.root,
            self.owner,
        )

        self._reject(
            ValidationError,
            lambda: owner_task.write({
                "parent_task_id": other.id,
            }),
        )

    def test_03_cross_company_parent(self):
        manager_b = self._make_user(
            "hierarchy_foreign_manager",
            "project_manager",
            self.company_b,
        )

        registration = self._as_user(
            self.Registration,
            self.owner,
        ).create({
            "name": "Foreign Hierarchy Project",
            "company_id": self.company_b.id,
            "manager_id": manager_b.id,
        })

        foreign_project = self.Workspace.search([
            ("registration_id", "=", registration.id),
        ], limit=1)

        foreign_task = self._as_user(
            self.Task,
            manager_b,
        ).create({
            "name": "Foreign Parent",
            "workspace_id": foreign_project.id,
        })

        self._reject(
            ValidationError,
            lambda: self._as_user(
                self.root,
                self.owner,
            ).write({
                "parent_task_id": foreign_task.id,
            }),
        )

    def test_04_self_parenting_rejected(self):
        self._reject(
            ValidationError,
            lambda: self._manager_task(
                self.root
            ).write({
                "parent_task_id": self.root.id,
            }),
        )

        self.assertFalse(self.root.parent_task_id)

    def test_05_indirect_cycle_rejected(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        grandchild = self._new_task(
            "Grandchild",
            child,
        )

        self._reject(
            ValidationError,
            lambda: self._manager_task(
                self.root
            ).write({
                "parent_task_id": grandchild.id,
            }),
        )

        self.assertFalse(self.root.parent_task_id)

        self.assertEqual(
            grandchild.parent_task_id,
            child,
        )

    def test_06_maximum_depth(self):
        parent = self.root

        for level in range(2, 6):
            parent = self._new_task(
                f"Level {level}",
                parent,
            )

            self.assertEqual(
                parent.hierarchy_depth,
                level,
            )

        self._reject(
            ValidationError,
            lambda: self._new_task(
                "Invalid Level 6",
                parent,
            ),
        )

    
    def test_07_subtree_depth_rejected(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        self._new_task(
            "Grandchild",
            child,
        )

        destination = self._new_task(
            "Destination Root",
        )

        destination = self._new_task(
            "Destination Level 2",
            destination,
        )

        destination = self._new_task(
            "Destination Level 3",
            destination,
        )

        self._reject(
            ValidationError,
            lambda: self._manager_task(
                self.root
            ).write({
                "parent_task_id": destination.id,
            }),
        )

        self.assertFalse(self.root.parent_task_id)

    def test_08_valid_subtree_move(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        grandchild = self._new_task(
            "Grandchild",
            child,
        )

        destination = self._new_task(
            "Destination Root",
        )

        self._manager_task(self.root).write({
            "parent_task_id": destination.id,
        })

        self.assertEqual(
            self.root.hierarchy_depth,
            2,
        )

        self.assertEqual(
            child.hierarchy_depth,
            3,
        )

        self.assertEqual(
            grandchild.hierarchy_depth,
            4,
        )

        self.assertEqual(
            grandchild.parent_path,
            (
                f"{destination.id}/{self.root.id}/"
                f"{child.id}/{grandchild.id}/"
            ),
        )

    def test_09_member_cannot_change_hierarchy(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        member_task = self._as_user(
            child,
            self.member,
        )

        self._reject(
            AccessError,
            lambda: member_task.write({
                "parent_task_id": False,
            }),
        )

        self._reject(
            AccessError,
            lambda: self._as_user(
                self.Task,
                self.member,
            ).create({
                "name": "Unauthorized child",
                "workspace_id": self.project_a.id,
                "parent_task_id": self.root.id,
            }),
        )

    def test_10_equal_weight_leaf_progress(self):
        backend = self._new_task(
            "Backend",
            self.root,
        )

        api_task = self._new_task(
            "API",
            backend,
        )

        database = self._new_task(
            "Database",
            backend,
        )

        frontend = self._new_task(
            "Frontend",
            self.root,
        )

        self._complete(api_task)

        self._manager_task(database).write({
            "progress": 40.0,
        })

        self._manager_task(frontend).write({
            "manual_progress": 20.0,
        })

        self.assertAlmostEqual(
            backend.progress,
            70.0,
        )

        self.assertAlmostEqual(
            self.root.progress,
            160.0 / 3,
            places=5,
        )

        self.assertEqual(
            self.root.eligible_leaf_count,
            3,
        )

        self.assertAlmostEqual(
            self.project_a.progress,
            160.0 / 3,
            places=5,
        )

    def test_11_cancelled_leaves_excluded(self):
        first = self._new_task(
            "First Leaf",
            self.root,
        )

        second = self._new_task(
            "Second Leaf",
            self.root,
        )

        self._manager_task(first).write({
            "progress": 60.0,
        })

        self._manager_task(second).write({
            "progress": 20.0,
        })

        self.assertAlmostEqual(
            self.root.progress,
            40.0,
        )

        self._manager_task(second).action_transition(
            "cancelled"
        )

        self.assertAlmostEqual(
            self.root.progress,
            60.0,
        )

        self.assertEqual(
            self.root.eligible_leaf_count,
            1,
        )

        self._manager_task(first).action_transition(
            "cancelled"
        )

        self.assertEqual(self.root.progress, 0.0)
        self.assertEqual(self.project_a.progress, 0.0)

    def test_12_parent_progress_read_only(self):
        self._new_task(
            "Child",
            self.root,
        )

        for user in (
            self.owner,
            self.manager,
            self.member,
        ):
            for field_name in (
                "progress",
                "manual_progress",
            ):
                with self.subTest(
                    user=user.login,
                    field=field_name,
                ):
                    self._reject(
                        ValidationError,
                        lambda: self._as_user(
                            self.root,
                            user,
                        ).write({
                            field_name: 25.0,
                        }),
                    )



    def test_13_open_descendants_block_closure(self):
        child = self._new_task(
            "Unfinished Child",
            self.root,
        )

        parent = self._manager_task(self.root)

        parent.action_transition("to_do")
        parent.action_transition("in_progress")
        parent.action_transition("in_review")

        self._reject(
            ValidationError,
            lambda: parent.action_transition(
                "completed"
            ),
        )

        self._reject(
            ValidationError,
            lambda: parent.action_transition(
                "cancelled"
            ),
        )

        self.assertEqual(child.state, "new")
        self.assertEqual(self.root.state, "in_review")

    def test_14_parent_completion_no_child_mutation(self):
        completed_child = self._new_task(
            "Completed Child",
            self.root,
        )

        cancelled_child = self._new_task(
            "Cancelled Child",
            self.root,
        )

        self._complete(completed_child)

        self._manager_task(
            cancelled_child
        ).action_transition("cancelled")

        old_completion = completed_child.actual_end

        self._complete(self.root)

        self.assertEqual(
            self.root.state,
            "completed",
        )

        self.assertEqual(self.root.progress, 100.0)

        self.assertEqual(
            completed_child.state,
            "completed",
        )

        self.assertEqual(
            completed_child.actual_end,
            old_completion,
        )

        self.assertEqual(
            cancelled_child.state,
            "cancelled",
        )

        self.assertFalse(cancelled_child.actual_end)

    def test_15_terminal_ancestor_protection(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        self._complete(child)
        self._complete(self.root)

        self._reject(
            ValidationError,
            lambda: self._manager_task(
                child
            ).action_transition("to_do"),
        )

        self._reject(
            ValidationError,
            lambda: self._new_task(
                "Invalid New Child",
                self.root,
            ),
        )

        self._manager_task(
            self.root
        ).action_transition("to_do")

        self.assertEqual(
            self.root.progress,
            100.0,
        )

        self._manager_task(
            child
        ).action_transition("to_do")

        self.assertEqual(child.progress, 0.0)
        self.assertEqual(self.root.progress, 0.0)

    def test_16_company_depth_reduction(self):
        child = self._new_task(
            "Child",
            self.root,
        )

        self._new_task(
            "Grandchild",
            child,
        )

        self._reject(
            ValidationError,
            lambda: self.company_a.write({
                "workspace_max_task_depth": 2,
            }),
        )

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            5,
        )

        self.company_a.write({
            "workspace_max_task_depth": 3,
        })

        self.assertEqual(
            self.company_a.workspace_max_task_depth,
            3,
        )

    def test_17_assignment_and_membership_security(self):
        child = self._new_task(
            "Independent Assignment",
            self.root,
            assigned=False,
        )

        self.assertFalse(child.assigned_user_ids)

        member_task = self._as_user(
            child,
            self.member,
        )

        member_task.read(["name", "progress"])

        self._reject(
            AccessError,
            lambda: member_task.write({
                "progress": 30.0,
            }),
        )

        self._manager_task(child).write({
            "assigned_user_ids": [
                Command.link(self.member.id),
            ],
        })

        member_task.write({
            "progress": 30.0,
        })

        self.assertEqual(child.progress, 30.0)

        outsider_task = self._as_user(
            child,
            self.outsider,
        )

        self._reject(
            AccessError,
            lambda: outsider_task.read(["name"]),
        )

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.member.id,
            "Hierarchy security revocation",
        )

        self.assertFalse(child.assigned_user_ids)
        self.assertFalse(self.root.assigned_user_ids)

        self._reject(
            AccessError,
            lambda: member_task.read(["name"]),
        )

    def test_18_protected_hierarchy_fields(self):
        manager_task = self._manager_task(
            self.root
        )

        for values in (
            {"parent_path": "1/2/3/"},
            {"hierarchy_depth": 99},
            {"is_leaf_task": False},
            {"eligible_leaf_count": 100},
            {"leaf_progress_total": 9999},
            {
                "child_task_ids": [
                    Command.create({
                        "name": "Forged Child",
                        "workspace_id": self.project_a.id,
                    }),
                ],
            },
        ):
            with self.subTest(values=values):
                self._reject(
                    AccessError,
                    lambda: manager_task.write(values),
                )

        model = self._as_user(
            self.Task,
            self.manager,
        ).with_context(
            default_parent_task_id=self.root.id,
            default_manual_progress=95,
        )

        new_root = model.create({
            "name": "Context Defaults Test",
            "workspace_id": self.project_a.id,
        })

        self.assertFalse(new_root.parent_task_id)
        self.assertEqual(new_root.hierarchy_depth, 1)
        self.assertEqual(new_root.progress, 0.0)

