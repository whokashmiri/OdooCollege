/** @odoo-module **/

import {
    Component,
    onMounted,
    onWillUnmount,
    useState,
} from "@odoo/owl";

import { registry } from "@web/core/registry";

import { useService } from "@web/core/utils/hooks";

import { _t } from "@web/core/l10n/translation";


const SERVICE = "project.dashboard.service";


const SCOPE_LABELS = {
    platform: _t("Platform Overview"),

    company: _t("Company Administration"),

    managed: _t("Managed Projects"),

    personal: _t("My Work"),

    client: _t("Shared Progress"),
};


export class ProjectCollaborationDashboard extends Component {

    static template =
        "project_collaboration.ProjectDashboard";

    setup() {

        this.orm = useService("orm");

        this.action = useService("action");

        this.notification = useService(
            "notification"
        );

        this.requestVersion = 0;

        this.panelVersion = 0;

        this.destroyed = false;

        this.state = useState({

            loading: true,

            navigating: false,

            error: null,

            view: null,

            scopes: [],

            panel: null,
        });

        this.onFocus = () => {

            if (
                document.visibilityState === "visible" &&
                !this.state.loading &&
                !this.state.navigating &&
                !this.state.panel
            ) {

                this.refresh();
            }
        };

        onMounted(() => {

            this.loadDashboard();

            window.addEventListener(
                "focus",
                this.onFocus
            );

            document.addEventListener(
                "visibilitychange",
                this.onFocus
            );

            this.refreshTimer = window.setInterval(
                () => this.onFocus(),
                45000
            );
        });

        onWillUnmount(() => {

            this.destroyed = true;

            this.requestVersion++;

            this.panelVersion++;

            window.clearInterval(
                this.refreshTimer
            );

            window.removeEventListener(
                "focus",
                this.onFocus
            );

            document.removeEventListener(
                "visibilitychange",
                this.onFocus
            );
        });
    }

    // ==================================================
    // SECTION 1
    // Presentation helpers
    // ==================================================

    scopeLabel(scope) {

        return SCOPE_LABELS[scope] || scope;
    }

    progressLabel(progress) {

        const value = Number(progress) || 0;

        return `${value.toFixed(2)}%`;
    }

    projectName(workspaceId) {

        const project = (
            this.state.view?.project_rows || []
        ).find(
            row => row.workspace_id === workspaceId
        );

        return project?.project_name || _t("Project");
    }

    formatSelection(value) {

        return String(value || "")
            .replaceAll("_", " ")
            .replace(
                /^./,
                character => character.toUpperCase()
            );
    }

    // ==================================================
    // SECTION 2
    // Load dashboard
    // ==================================================

    async loadDashboard(scope = null) {

        const version = ++this.requestVersion;

        this.panelVersion++;

        this.state.loading = true;

        this.state.navigating = false;

        this.state.error = null;

        // Do not retain the previous scope's data
        // while a new request is being processed.

        this.state.view = null;

        this.state.panel = null;

        try {

            const result = await this.orm.call(
                SERVICE,

                "pc_get_dashboard_ui",

                [scope]
            );

            if (
                this.destroyed ||
                version !== this.requestVersion
            ) {

                return;
            }

            this.state.scopes = (
                result.available_scopes || []
            );

            this.state.view = result;

        } catch {

            if (
                this.destroyed ||
                version !== this.requestVersion
            ) {

                return;
            }

            this.state.scopes = [];

            this.state.view = null;

            this.state.error = _t(
                "The dashboard is unavailable. "
                + "Please refresh to recheck your access."
            );

        } finally {

            if (
                !this.destroyed &&
                version === this.requestVersion
            ) {

                this.state.loading = false;
            }
        }
    }

    selectScope(scope) {

        if (
            this.state.navigating ||
            !this.state.scopes.includes(scope)
        ) {

            return;
        }

        if (
            this.state.panel?.busy
        ) {

            return;
        }

        return this.loadDashboard(scope);
    }

    refresh() {

        if (
            this.state.loading ||
            this.state.navigating ||
            this.state.panel?.busy
        ) {

            return;
        }

        return this.loadDashboard(
            this.state.view?.scope || null
        );
    }

    // ==================================================
    // SECTION 3
    // Secure navigation
    // ==================================================

    async openMetric(
        metric,
        filters = {}
    ) {

        if (
            !metric ||
            !this.state.view ||
            this.state.loading ||
            this.state.navigating
        ) {

            return;
        }

        const scope = this.state.view.scope;

        const version = this.requestVersion;

        this.state.navigating = true;

        try {

            const action = await this.orm.call(
                SERVICE,

                "pc_get_dashboard_action",

                [
                    scope,
                    metric,
                ],

                filters
            );

            if (
                this.destroyed ||
                version !== this.requestVersion
            ) {

                return;
            }

            await this.action.doAction(
                action
            );

        } catch {

            if (!this.destroyed) {

                this.notification.add(
                    _t(
                        "This report is not available. "
                        + "Your access may have changed."
                    ),
                    {
                        type: "warning",
                    }
                );

                await this.loadDashboard();
            }

        } finally {

            if (!this.destroyed) {

                this.state.navigating = false;
            }
        }
    }

    // ==================================================
    // SECTION 4
    // Client publication panel
    // ==================================================

    async openPublication(project) {

        if (
            this.state.view?.scope !== "managed" ||
            this.state.loading ||
            this.state.navigating
        ) {

            return;
        }

        const version = ++this.panelVersion;

        this.state.panel = {
            workspaceId: project.workspace_id,

            projectName: project.project_name,

            loading: true,

            busy: false,

            error: null,

            candidates: [],
        };

        try {

            const result = await this.orm.call(
                SERVICE,

                "pc_get_client_publication_candidates",

                [project.workspace_id]
            );

            if (
                this.destroyed ||
                version !== this.panelVersion
            ) {

                return;
            }

            this.state.panel.candidates = result;

        } catch {

            if (
                !this.destroyed &&
                version === this.panelVersion
            ) {

                this.state.panel.candidates = [];

                this.state.panel.error = _t(
                    "Client publication is not available."
                );
            }

        } finally {

            if (
                !this.destroyed &&
                version === this.panelVersion
            ) {

                this.state.panel.loading = false;
            }
        }
    }

    closePublication() {

        if (this.state.panel?.busy) {

            return;
        }

        this.panelVersion++;

        this.state.panel = null;
    }

    async changePublication(
        candidate,
        publish
    ) {

        const panel = this.state.panel;

        if (
            !panel ||
            panel.busy ||
            panel.loading ||
            this.state.view?.scope !== "managed"
        ) {

            return;
        }

        const version = this.panelVersion;

        panel.busy = true;

        const project = {

            workspace_id: panel.workspaceId,

            project_name: panel.projectName,
        };

        try {

            await this.orm.call(
                SERVICE,

                publish
                    ? "pc_publish_client_progress"
                    : "pc_revoke_client_progress",

                [
                    panel.workspaceId,

                    candidate.membership_id,
                ]
            );

            if (
                this.destroyed ||
                version !== this.panelVersion
            ) {

                return;
            }

            this.notification.add(
                publish
                    ? _t("Project progress published.")
                    : _t("Publication revoked."),

                {
                    type: "success",
                }
            );

            // Read the current server-confirmed
            // publication state.

            await this.openPublication(
                project
            );

        } catch {

            if (!this.destroyed) {

                this.notification.add(
                    _t(
                        "The publication operation "
                        + "could not be completed."
                    ),

                    {
                        type: "warning",
                    }
                );

                await this.loadDashboard();
            }

        } finally {

            if (
                !this.destroyed &&
                version === this.panelVersion &&
                this.state.panel
            ) {

                this.state.panel.busy = false;
            }
        }
    }
}


registry.category("actions").add(

    "project_collaboration.dashboard",

    ProjectCollaborationDashboard
);