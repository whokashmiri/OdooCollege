import json

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_dashboard_ui",
)
class TestDashboardBrowser(
    MembershipFixtureMixin,
    HttpCase,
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

        cls.Snapshot = cls.env[
            "project.client.progress.snapshot"
        ]

        cls.dashboard_action = cls.env.ref(
            "project_collaboration."
            "action_project_collaboration_dashboard"
        )

        project = cls._as_user(
            cls.project_a,
            cls.manager,
        )

        project.action_invite_member(
            cls.client.id,
            "client",
            "Dashboard browser client invitation",
        )

        project.action_activate_member(
            cls.client.id,
            "Dashboard browser client activation",
        )

        cls.client_membership = (
            cls.Membership.search([
                (
                    "workspace_id",
                    "=",
                    cls.project_a.id,
                ),

                ("user_id", "=", cls.client.id),
            ], limit=1)
        )

        tasks = cls._as_user(
            cls.Task,
            cls.manager,
        )

        now = fields.Datetime.now()

        cls.member_task = tasks.create({
            "name": "PC104 MEMBER AUTHORIZED TASK",

            "workspace_id": cls.project_a.id,

            "priority": "high",

            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],

            "deadline": now + timedelta(days=2),
        })

        cls.manager_task = tasks.create({
            "name": "PC104 MANAGER ONLY TASK",

            "workspace_id": cls.project_a.id,

            "priority": "normal",

            "assigned_user_ids": [
                Command.set([cls.manager.id]),
            ],

            "deadline": now - timedelta(days=2),
        })

        cls.member_task.write({
            "manual_progress": 20.0,
        })

        cls.manager_task.write({
            "manual_progress": 60.0,
        })

        cls.hidden_task = cls._as_user(
            cls.Task,
            cls.second_manager,
        ).create({
            "name": "PC104 PRIVATE OTHER PROJECT",

            "workspace_id": cls.project_b.id,

            "priority": "urgent",
        })

    # ==================================================
    # HELPERS
    # ==================================================

    def _publish(self):

        return self._as_user(
            self.Service,
            self.manager,
        ).pc_publish_client_progress(
            self.project_a.id,
            self.client_membership.id,
        )

    def _browser(
        self,
        user,
        scope,
        body,
    ):

        helpers = """
            const q = selector =>
                document.querySelector(selector);

            const assert = (condition, message) => {
                if (!condition) {
                    throw new Error(message);
                }
            };

            const waitFor = async (
                predicate,
                message
            ) => {

                const deadline = (
                    Date.now() + 25000
                );

                while (Date.now() < deadline) {

                    if (predicate()) {
                        return;
                    }

                    await new Promise(
                        resolve =>
                            setTimeout(resolve, 100)
                    );
                }

                throw new Error(
                    "Timeout: " + message
                );
            };

            const ready = scope => q(
                '.o_pc_dashboard[data-status="ready"]'
                + '[data-scope="' + scope + '"]'
            );

            const root = () =>
                q(".o_pc_dashboard");

            const text = () =>
                root()?.innerText || "";

            const cardCount = key => {

                const card = q(
                    '[data-card="' + key + '"]'
                );

                return Number(
                    card?.querySelector(
                        ".pc-value"
                    )?.textContent
                );
            };

            const click = selector => {

                const element = q(selector);

                assert(
                    element,
                    "Missing element: " + selector
                );

                element.click();
            };
        """

        script = (
            "(async () => {\n"

            + helpers

            + "\nawait waitFor("
            " () => ready("

            + json.dumps(scope)

            + "), 'Dashboard initialization');\n"

            + body

            + '\nconsole.log("test successful");'

            + "\n})()"
        )

        self.browser_js(
            "/odoo/action-%s"
            % self.dashboard_action.id,

            script,

            login=user.login,

            timeout=90,
        )

    def _rpc(
        self,
        method,
        args,
        kwargs=None,
    ):

        response = self.url_open(
            "/web/dataset/call_kw",

            json=self.build_rpc_payload({
                "model": "project.dashboard.service",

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

    # ==================================================
    # PLATFORM OWNER
    # ==================================================

    def test_01_platform_dashboard_browser(self):

        self._browser(
            self.owner,

            "platform",

            """
            assert(
                cardCount("projects") >= 2,
                "Project count missing"
            );

            assert(
                q('[data-chart="project_states"]'),
                "Project state chart missing"
            );

            assert(
                q('[data-chart="task_priorities"]'),
                "Task priority chart missing"
            );
            """

            + """
            click(
                '[data-company-id="%s"] '
                + '[data-metric="tasks"]'
            );

            await waitFor(
                () => q(".o_list_renderer")
                    && document.body.innerText.includes(
                        "PC104 MEMBER AUTHORIZED TASK"
                    ),
                "Company task drill-down"
            );
            """ % self.company_a.id,
        )

    # ==================================================
    # COMPANY ADMINISTRATOR
    # ==================================================

    def test_02_company_admin_dashboard_browser(
        self,
    ):

        self._browser(
            self.admin,

            "company",

            """
            assert(
                cardCount("registrations") === 2,
                "Registration count incorrect"
            );

            assert(
                !q('[data-card="tasks"]'),
                "Private task KPI exposed"
            );

            assert(
                !q('[data-chart="task_priorities"]'),
                "Private task chart exposed"
            );

            assert(
                !text().includes(
                    "PC104 PRIVATE OTHER PROJECT"
                ),
                "Private task name exposed"
            );

            click(
                '[data-card="registrations"]'
            );

            await waitFor(
                () => q(".o_list_renderer"),
                "Registration drill-down"
            );
            """,
        )

    # ==================================================
    # PROJECT MANAGER
    # ==================================================

    def test_03_manager_dashboard_browser(self):

        self._browser(
            self.manager,

            "managed",

            """
            assert(
                cardCount("projects") === 1,
                "Incorrect managed project count"
            );

            assert(
                cardCount("tasks") === 2,
                "Incorrect managed task count"
            );

            assert(
                q(".pc-workload-section"),
                "Workload missing"
            );

            assert(
                text().includes("40.00%"),
                "Project progress incorrect"
            );

            assert(
                !text().includes(
                    "PC104 PRIVATE OTHER PROJECT"
                ),
                "Other project task leaked"
            );

            click(
                '[data-chart="task_priorities"] '
                + '[data-value="high"]'
            );

            await waitFor(
                () => q(".o_list_renderer")
                    && document.body.innerText.includes(
                        "PC104 MEMBER AUTHORIZED TASK"
                    ),
                "Priority chart drill-down"
            );

            assert(
                !document.body.innerText.includes(
                    "PC104 MANAGER ONLY TASK"
                ),
                "Priority filter not applied"
            );
            """,
        )

    # ==================================================
    # PROJECT MEMBER
    # ==================================================

    def test_04_personal_dashboard_browser(self):

        self._browser(
            self.member,

            "personal",

            """
            assert(
                cardCount("tasks") === 1,
                "Personal task count incorrect"
            );

            assert(
                !q(".pc-workload-section"),
                "Workload exposed in personal scope"
            );

            assert(
                !q('[data-action="client-sharing"]'),
                "Publication action exposed"
            );

            assert(
                !text().includes(
                    "PC104 MANAGER ONLY TASK"
                ),
                "Unassigned task leaked"
            );

            click('[data-card="tasks"]');

            await waitFor(
                () => q(".o_list_renderer")
                    && document.body.innerText.includes(
                        "PC104 MEMBER AUTHORIZED TASK"
                    ),
                "Personal task navigation"
            );
            """,
        )

    # ==================================================
    # READ-ONLY CLIENT
    # ==================================================

    def test_05_unpublished_client_browser(self):

        self._browser(
            self.client,

            "client",

            """
            assert(
                q('[data-empty="client"]'),
                "Missing unpublished state"
            );

            assert(
                !q(".pc-client-card"),
                "Unpublished progress exposed"
            );

            assert(
                !q('[data-card="tasks"]'),
                "Client task count exposed"
            );
            """,
        )

    def test_06_published_client_browser(self):

        self._publish()

        self._browser(
            self.client,

            "client",

            """
            assert(
                q('.pc-client-card[data-progress="40"]'),
                "Published progress missing"
            );

            assert(
                !q(".pc-chart-grid"),
                "Private chart exposed"
            );

            assert(
                !q(".pc-deadline-section"),
                "Private deadlines exposed"
            );

            assert(
                !q('[data-action="client-sharing"]'),
                "Publication controls exposed"
            );

            assert(
                !text().includes(
                    "PC104 MEMBER AUTHORIZED TASK"
                ),
                "Private task name exposed"
            );
            """,
        )

    # ==================================================
    # PUBLICATION LIFECYCLE
    # ==================================================

    def test_07_publication_and_revocation_browser(
        self,
    ):

        self._browser(
            self.manager,

            "managed",

            """
            click(
                '[data-action="client-sharing"]'
            );

            await waitFor(
                () => q(
                    '[data-membership-id="%s"]'
                ),
                "Client candidate"
            );

            click(
                '[data-membership-id="%s"] '
                + '[data-action="publish-progress"]'
            );

            await waitFor(
                () => q(
                    '[data-membership-id="%s"]'
                    + '[data-published="yes"]'
                ),
                "Publication confirmed"
            );

            click(
                '[data-membership-id="%s"] '
                + '[data-action="revoke-progress"]'
            );

            await waitFor(
                () => q(
                    '[data-membership-id="%s"]'
                    + '[data-published="no"]'
                ),
                "Revocation confirmed"
            );
            """ % (
                self.client_membership.id,

                self.client_membership.id,

                self.client_membership.id,

                self.client_membership.id,

                self.client_membership.id,
            ),
        )

        self.env.invalidate_all()

        snapshot = self.Snapshot.search([
            (
                "membership_id",
                "=",
                self.client_membership.id,
            ),
        ], limit=1)

        self.assertTrue(snapshot)

        self.assertTrue(
            snapshot.revoked_at
        )

    def test_08_scope_switching_browser(self):

        self._browser(
            self.manager,

            "managed",

            """
            assert(
                cardCount("tasks") === 2,
                "Managed report incorrect"
            );

            click(
                '[data-scope-option="personal"]'
            );

            await waitFor(
                () => ready("personal"),
                "Personal scope"
            );

            assert(
                cardCount("tasks") === 1,
                "Personal scope count incorrect"
            );

            assert(
                !q(".pc-workload-section"),
                "Stale managed data exposed"
            );

            assert(
                !q('[data-action="client-sharing"]'),
                "Stale publication control"
            );

            click(
                '[data-scope-option="managed"]'
            );

            await waitFor(
                () => ready("managed"),
                "Managed scope restored"
            );

            assert(
                cardCount("tasks") === 2,
                "Managed report not restored"
            );
            """,
        )

    def test_09_removed_member_browser(self):

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.member.id,
            "Dashboard browser revocation",
        )

        self._browser(
            self.member,

            "personal",

            """
            assert(
                q('[data-empty="projects"]'),
                "Suspended project exposed"
            );

            assert(
                cardCount("tasks") === 0,
                "Suspended task count leaked"
            );

            assert(
                !text().includes(
                    "PC104 MEMBER AUTHORIZED TASK"
                ),
                "Suspended task name leaked"
            );
            """,
        )

    def test_10_revoked_client_browser(self):

        self._publish()

        self._as_user(
            self.project_a,
            self.manager,
        ).action_suspend_member(
            self.client.id,
            "Client dashboard revocation",
        )

        self._browser(
            self.client,

            "client",

            """
            assert(
                q('[data-empty="client"]'),
                "Revoked progress still available"
            );

            assert(
                !q(".pc-client-card"),
                "Revoked publication leaked"
            );
            """,
        )

    # ==================================================
    # COMPANY CONTEXT AND RPC SECURITY
    # ==================================================

    def test_11_company_context_isolation(self):

        self.authenticate(
            self.admin.login,
            "pc4-test-password",
        )

        allowed = self._rpc(
            "pc_get_dashboard_ui",
            ["company"],
            {
                "context": {
                    "allowed_company_ids": [
                        self.company_a.id,
                    ],
                },
            },
        )

        self.assertNotIn(
            "error",
            allowed,
        )

        self.assertEqual(
            {
                row["company_id"]

                for row in allowed[
                    "result"
                ]["company_rows"]
            },
            {self.company_a.id},
        )

        other = self._rpc(
            "pc_get_dashboard_ui",
            ["company"],
            {
                "context": {
                    "allowed_company_ids": [
                        self.company_b.id,
                    ],
                },
            },
        )

        self.assertNotIn(
            "error",
            other,
        )

        self.assertEqual(
            other["result"]["company_rows"],
            [],
        )

    def test_12_forged_ui_rpc_security(self):

        self.authenticate(
            self.member.login,
            "pc4-test-password",
        )

        denied = self._rpc(
            "pc_get_dashboard_ui",
            ["platform"],
        )

        self.assertIn("error", denied)

        denied = self._rpc(
            "pc_get_dashboard_ui",
            ["managed"],
        )

        self.assertIn("error", denied)

        denied = self._rpc(
            "pc_get_dashboard_action",
            [
                "personal",
                "tasks",
            ],
            {
                "workspace_id": self.project_b.id,
            },
        )

        self.assertIn("error", denied)

        denied = self._rpc(
            "_pc_ui_platform",
            [],
        )

        self.assertIn("error", denied)