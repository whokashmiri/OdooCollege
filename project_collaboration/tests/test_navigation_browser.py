
import json

from odoo import Command
from odoo.tests import HttpCase, tagged

from .membership_common import MembershipFixtureMixin


@tagged(
    "post_install",
    "-at_install",
    "pc_navigation_browser",
)
class TestNavigationBrowser(
    MembershipFixtureMixin,
    HttpCase,
):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # browser_js authenticates with
        # login as both username and password.
        #
        # Only isolated test fixture users
        # receive these temporary passwords.
        for user in (
            cls.manager,
            cls.member,
            cls.outsider,
        ):
            user.sudo().write({
                "password": user.login,
                "lang": "en_US",
            })

        Task = cls._as_user(
            cls.env["project.task.item"],
            cls.manager,
        )

        cls.task_title = "PC7-BROWSER-TASK-94821"
        cls.task_secret = "PC7-BROWSER-SECRET-72913"

        cls.task = Task.create({
            "name": cls.task_title,
            "workspace_id": cls.project_a.id,
            "description": cls.task_secret,
            "assigned_user_ids": [
                Command.set([cls.member.id]),
            ],
        })

        cls.task.action_transition("to_do")

        cls.task_action_id = cls.env.ref(
            "project_collaboration."
            "action_project_task_items"
        ).id

    def _task_url(self):
        return (
            f"/odoo/action-{self.task_action_id}"
            f"/{self.task.id}"
        )

    def _board_url(self):
        return (
            f"/odoo/action-{self.task_action_id}"
        )

    def test_01_manager_task_form(self):
        self.browser_js(
            self._task_url(),
            """
            (() => {
                const form = document.querySelector(
                    ".o_form_view"
                );

                function visibleButton(label) {
                    return Array.from(
                        form.querySelectorAll("button")
                    ).some(button =>
                        button.textContent.trim() === label
                        && button.getClientRects().length
                        && !button.disabled
                    );
                }

                if (!visibleButton("Start Task")) {
                    throw new Error(
                        "Manager Start Task button missing"
                    );
                }

                if (!visibleButton("Cancel Task")) {
                    throw new Error(
                        "Manager Cancel Task button missing"
                    );
                }

                console.log("test successful");
            })();
            """,
            ready=(
                "!!document.querySelector('.o_form_view')"
                " && document.body.innerText.includes("
                + json.dumps(self.task_title)
                + ")"
            ),
            login=self.manager.login,
            timeout=120,
        )

    def test_02_member_task_form(self):
        self.browser_js(
            self._task_url(),
            """
            (() => {
                const form = document.querySelector(
                    ".o_form_view"
                );

                function visibleButton(label) {
                    return Array.from(
                        form.querySelectorAll("button")
                    ).some(button =>
                        button.textContent.trim() === label
                        && button.getClientRects().length
                        && !button.disabled
                    );
                }

                if (!visibleButton("Start Task")) {
                    throw new Error(
                        "Assigned member cannot start task"
                    );
                }

                if (visibleButton("Cancel Task")) {
                    throw new Error(
                        "Member sees manager-only Cancel"
                    );
                }

                if (visibleButton("Approve Completion")) {
                    throw new Error(
                        "Member sees completion approval"
                    );
                }

                console.log("test successful");
            })();
            """,
            ready=(
                "!!document.querySelector('.o_form_view')"
                " && document.body.innerText.includes("
                + json.dumps(self.task_title)
                + ")"
            ),
            login=self.member.login,
            timeout=120,
        )

    def test_03_member_menu_and_kanban(self):
        self.browser_js(
            "/odoo",
            """
            (async () => {

                async function waitFor(selector) {
                    const end = Date.now() + 30000;

                    while (Date.now() < end) {
                        const element =
                            document.querySelector(selector);

                        if (
                            element &&
                            element.getClientRects().length
                        ) {
                            return element;
                        }

                        await new Promise(
                            resolve => setTimeout(resolve, 100)
                        );
                    }

                    throw new Error(
                        "Missing element: " + selector
                    );
                }

                const appMenu = await waitFor(
                    ".o_navbar_apps_menu button"
                );

                appMenu.click();

                const app = await waitFor(
                    '[data-menu-xmlid="project_collaboration.menu_project_collaboration_root"].o_app'
                );

                app.click();

                const workspaceMenu = await waitFor(
                    '[data-menu-xmlid="project_collaboration.menu_my_workspace"]'
                );

                workspaceMenu.click();

                const myTasks = await waitFor(
                    '[data-menu-xmlid="project_collaboration.menu_my_tasks"]'
                );

                const manageMenu = document.querySelector(
                    '[data-menu-xmlid="project_collaboration.menu_projects_i_manage"]'
                );

                if (
                    manageMenu &&
                    manageMenu.getClientRects().length
                ) {
                    throw new Error(
                        "Ordinary member sees manager menu"
                    );
                }

                myTasks.click();

                await waitFor(".o_kanban_view");

                const end = Date.now() + 30000;

                while (
                    !document.body.innerText.includes(
                        "PC7-BROWSER-TASK-94821"
                    )
                    && Date.now() < end
                ) {
                    await new Promise(
                        resolve => setTimeout(resolve, 100)
                    );
                }

                if (
                    !document.body.innerText.includes(
                        "PC7-BROWSER-TASK-94821"
                    )
                ) {
                    throw new Error(
                        "Assigned task missing from My Tasks"
                    );
                }

                console.log("test successful");

            })();
            """,
            ready=(
                "!!document.querySelector("
                "'.o_main_navbar')"
            ),
            login=self.member.login,
            timeout=120,
        )

    def test_04_outsider_browser_access(self):
        code = """
            (async () => {
                const response = await fetch(
                    "/web/dataset/call_kw",
                    {
                        method: "POST",
                        credentials: "same-origin",
                        headers: {
                            "Content-Type":
                                "application/json"
                        },
                        body: JSON.stringify({
                            jsonrpc: "2.0",
                            method: "call",
                            id: 1,
                            params: {
                                model: "project.task.item",
                                method: "read",
                                args: [
                                    [TASK_ID],
                                    ["name", "description"]
                                ],
                                kwargs: {}
                            }
                        })
                    }
                );

                if (!response.ok) {
                    throw new Error(
                        "Unexpected HTTP response"
                    );
                }

                const data = await response.json();

                const errorName =
                    data.error?.data?.name;

                if (![
                    "odoo.exceptions.AccessError",
                    "odoo.exceptions.AccessDenied"
                ].includes(errorName)) {
                    throw new Error(
                        "Direct task read was not denied"
                    );
                }

                if (
                    document.body.innerText.includes(
                        "PC7-BROWSER-TASK-94821"
                    )
                    || document.body.innerText.includes(
                        "PC7-BROWSER-SECRET-72913"
                    )
                ) {
                    throw new Error(
                        "Protected task leaked into board"
                    );
                }

                console.log("test successful");
            })();
        """.replace(
            "TASK_ID",
            str(self.task.id),
        )

        self.browser_js(
            self._board_url(),
            code,
            ready=(
                "!!document.querySelector("
                "'.o_kanban_view')"
            ),
            login=self.outsider.login,
            timeout=120,
        )
