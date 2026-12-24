import logging

from time import perf_counter

from odoo import Command
from odoo.tests import TransactionCase, tagged

from .membership_common import MembershipFixtureMixin


_logger = logging.getLogger(__name__)


@tagged(
    "post_install",
    "-at_install",
    "pc_dashboard_ui",
)
class TestDashboardPerformance(
    MembershipFixtureMixin,
    TransactionCase,
):

    @classmethod
    def setUpClass(cls):

        super().setUpClass()

        cls.Service = cls.env[
            "project.dashboard.service"
        ]

        cls.Task = cls.env[
            "project.task.item"
        ]

        cls.manager_b = cls._make_user(
            "performance_manager_b",
            "project_manager",
            cls.company_b,
        )

    def _measure(self, user, scope):

        # Keep fixture creation and pending writes
        # outside the report measurement.

        self.env.flush_all()

        self.env.invalidate_all()

        service = self._as_user(
            self.Service,
            user,
        )

        before = self.env.cr.sql_log_count

        started = perf_counter()

        result = service.pc_get_dashboard_ui(
            scope
        )

        elapsed = perf_counter() - started

        queries = (
            self.env.cr.sql_log_count - before
        )

        _logger.info(
            "PC Dashboard Performance: "
            "scope=%s user=%s queries=%s "
            "elapsed=%.4f seconds",
            scope,
            user.login,
            queries,
            elapsed,
        )

        return result, queries, elapsed

    def _card_count(self, result, key):

        for card in result["cards"]:

            if card["key"] == key:

                return card["count"]

        self.fail(
            "Dashboard card missing: %s" % key
        )

    def _create_project(
        self,
        name,
        company,
        manager,
    ):

        registration = self._as_user(
            self.Registration,
            self.owner,
        ).create({
            "name": name,

            "company_id": company.id,

            "manager_id": manager.id,
        })

        workspace = self.Workspace.search([
            (
                "registration_id",
                "=",
                registration.id,
            ),
        ], limit=1)

        self.assertTrue(workspace)

        return workspace

    def _create_bulk_dataset(self):

        groups = [
            (
                self.company_a,
                self.manager,
                6,
            ),

            (
                self.company_a,
                self.second_manager,
                2,
            ),

            (
                self.company_b,
                self.manager_b,
                2,
            ),
        ]

        for company, manager, count in groups:

            for index in range(count):

                workspace = self._create_project(
                    (
                        "PC104 Performance "
                        f"Company {company.id} "
                        f"Manager {manager.id} "
                        f"Project {index + 1}"
                    ),

                    company,

                    manager,
                )

                values = []

                for number in range(30):

                    values.append({
                        "name": (
                            "PC104 Performance Task "
                            f"{number + 1}"
                        ),

                        "workspace_id": workspace.id,

                        "priority": (
                            "high"
                            if number % 2
                            else "normal"
                        ),

                        "assigned_user_ids": [
                            Command.set([
                                manager.id,
                            ]),
                        ],
                    })

                self._as_user(
                    self.Task,
                    manager,
                ).create(values)

    def test_01_dashboard_performance(self):

        scopes = [
            (
                self.owner,
                "platform",
            ),

            (
                self.admin,
                "company",
            ),

            (
                self.manager,
                "managed",
            ),

            (
                self.manager,
                "personal",
            ),
        ]

        baseline = {}

        for user, scope in scopes:

            baseline[scope] = self._measure(
                user,
                scope,
            )

        personal_before = self._as_user(
            self.Service,
            self.member,
        ).pc_get_dashboard_ui(
            "personal"
        )

        self._create_bulk_dataset()

        results = {}

        for user, scope in scopes:

            with self.subTest(scope=scope):

                result, queries, elapsed = (
                    self._measure(
                        user,
                        scope,
                    )
                )

                baseline_queries = (
                    baseline[scope][1]
                )

                results[scope] = result

                # Initial local development budgets.
                # Detect unexpectedly expensive reads
                # and excessive query growth.

                self.assertLessEqual(
                    queries,
                    200,

                    "Dashboard query budget exceeded",
                )

                self.assertLessEqual(
                    queries,
                    baseline_queries + 70,

                    "Excessive query growth",
                )

                self.assertLess(
                    elapsed,
                    10.0,

                    "Dashboard exceeded local "
                    "response-time budget",
                )

        # Platform Owner sees all 300 new tasks.

        self.assertEqual(
            self._card_count(
                results["platform"],
                "tasks",
            ),

            self._card_count(
                baseline["platform"][0],
                "tasks",
            ) + 300,
        )

        # Manager sees only 180 new tasks
        # from 6 managed projects.

        self.assertEqual(
            self._card_count(
                results["managed"],
                "tasks",
            ),

            self._card_count(
                baseline["managed"][0],
                "tasks",
            ) + 180,
        )

        self.assertEqual(
            self._card_count(
                results["managed"],
                "projects",
            ),

            self._card_count(
                baseline["managed"][0],
                "projects",
            ) + 6,
        )

        # Company Administrator sees only the
        # 8 new registrations in assigned Company A.

        self.assertEqual(
            self._card_count(
                results["company"],
                "registrations",
            ),

            self._card_count(
                baseline["company"][0],
                "registrations",
            ) + 8,
        )

        # Personal reporting for the unrelated
        # member must remain unchanged.

        personal_after = self._as_user(
            self.Service,
            self.member,
        ).pc_get_dashboard_ui(
            "personal"
        )

        self.assertEqual(
            personal_before["cards"],
            personal_after["cards"],
        )

        self.assertEqual(
            personal_before["project_rows"],
            personal_after["project_rows"],
        )