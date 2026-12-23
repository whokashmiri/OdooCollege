/** @odoo-module **/

import {
  Component,
  onWillStart,
  onMounted,
  onWillDestroy,
  useState,
} from "@odoo/owl";

import { registry } from "@web/core/registry";

import { useService, useBus } from "@web/core/utils/hooks";

import { _t } from "@web/core/l10n/translation";

const MODEL = "project.notification.service";

const PAGE_SIZE = 50;

const NOTIFICATION_CHANGED = "PC_NOTIFICATION_CHANGED";

export class ProjectNotificationCenter extends Component {
  static template = "project_collaboration.NotificationCenter";

  static props = ["*"];

  setup() {
    this.orm = useService("orm");

    this.action = useService("action");

    this.notification = useService("notification");

    this.state = useState({
      mode: "inbox",

      items: [],

      cursor: null,

      nextCursor: null,

      unreadCount: 0,

      unreadOnly: false,

      preferences: null,

      busy: false,

      error: "",

      saved: false,
    });

    this.timer = null;

    this.focusHandler = () => {
      if (this.state.mode === "inbox" && !this.state.busy) {
        this.refresh();
      }
    };

    onWillStart(() => this.refresh());

    onMounted(() => {
      this.timer = setInterval(() => {
        if (
          !document.hidden &&
          this.state.mode === "inbox" &&
          !this.state.busy
        ) {
          this.run(() => this.loadInbox(this.state.cursor));
        }
      }, 30000);

      window.addEventListener("focus", this.focusHandler);
    });

    onWillDestroy(() => {
      clearInterval(this.timer);

      window.removeEventListener("focus", this.focusHandler);
    });
  }

  call(method, args = [], kwargs = {}) {
    return this.orm.call(MODEL, method, args, kwargs);
  }

  clearInbox() {
    this.state.items = [];

    this.state.nextCursor = null;

    this.state.unreadCount = 0;
  }

  async run(operation) {
    if (this.state.busy) {
      return;
    }

    this.state.busy = true;

    this.state.error = "";

    try {
      await operation();
    } catch {
      this.clearInbox();

      this.state.preferences = null;

      this.state.saved = false;

      this.state.error = _t(
        "Notifications could not be loaded. " +
          "Your access may have changed. " +
          "Please refresh and try again.",
      );
    } finally {
      this.state.busy = false;
    }
  }

  async loadInbox(cursor = null) {
    this.clearInbox();

    this.state.cursor = cursor;

    const [page, count] = await Promise.all([
      this.call("pc_list_notifications", [], {
        limit: PAGE_SIZE,

        cursor: cursor,

        unread_only: this.state.unreadOnly,
      }),

      this.call("pc_get_unread_count"),
    ]);

    this.state.items = page.items;

    this.state.nextCursor = page.next_cursor || null;

    this.state.unreadCount = count;
  }

  refresh() {
    return this.run(() => this.loadInbox(null));
  }

  showInbox() {
    if (this.state.busy) {
      return;
    }

    this.state.mode = "inbox";

    this.state.preferences = null;

    this.state.saved = false;

    return this.refresh();
  }

  showAll() {
    if (this.state.busy) {
      return;
    }

    this.state.unreadOnly = false;

    return this.refresh();
  }

  showUnread() {
    if (this.state.busy) {
      return;
    }

    this.state.unreadOnly = true;

    return this.refresh();
  }

  loadOlder() {
    const cursor = this.state.nextCursor;

    if (!cursor || this.state.busy) {
      return;
    }

    return this.run(() => this.loadInbox(cursor));
  }

  targetLabel(item) {
    if (!item.target) {
      return "";
    }

    return item.task_name || item.project_name || "";
  }

  markRead(token) {
    return this.run(async () => {
      this.clearInbox();

      await this.call("pc_mark_read", [token]);

      await this.loadInbox(null);

      this.env.bus.trigger(NOTIFICATION_CHANGED);
    });
  }

  openNotification(token) {
    return this.run(async () => {
      this.clearInbox();

      const action = await this.call("pc_open_notification", [token]);

      this.env.bus.trigger(NOTIFICATION_CHANGED);

      if (action) {
        await this.action.doAction(action);
      } else {
        await this.loadInbox(null);
      }
    });
  }

  showPreferences() {
    if (this.state.busy) {
      return;
    }

    this.state.mode = "preferences";

    this.state.saved = false;

    this.clearInbox();

    return this.run(async () => {
      this.state.preferences = await this.call("pc_get_preferences");
    });
  }

  savePreferences() {
    if (!this.state.preferences) {
      return;
    }

    return this.run(async () => {
      const preferences = this.state.preferences;

      await this.call("pc_set_preferences", [
        {
          notify_task_updates: !!preferences.notify_task_updates,

          notify_deadlines: !!preferences.notify_deadlines,

          notify_mentions: !!preferences.notify_mentions,

          notify_announcements: !!preferences.notify_announcements,
        },
      ]);

      this.state.preferences = await this.call("pc_get_preferences");

      this.state.saved = true;

      this.notification.add(_t("Notification preferences saved."), {
        type: "success",
      });
    });
  }
}

registry.category("actions").add(
  "project_collaboration.notification_center",

  ProjectNotificationCenter,
);

// =====================================================
// NAVIGATION BAR NOTIFICATION BELL
// =====================================================

export class ProjectNotificationBell extends Component {
  static template = "project_collaboration.NotificationBell";

  static props = ["*"];

  setup() {
    this.orm = useService("orm");

    this.action = useService("action");

    this.state = useState({
      available: false,

      unreadCount: 0,
    });

    this.loading = false;

    this.timer = null;

    onWillStart(() => this.refresh());

    onMounted(() => {
      if (this.state.available) {
        this.timer = setInterval(() => {
          if (!document.hidden) {
            this.refresh();
          }
        }, 60000);
      }
    });

    useBus(
      this.env.bus,

      NOTIFICATION_CHANGED,

      () => this.refresh(),
    );

    onWillDestroy(() => {
      clearInterval(this.timer);
    });
  }

  async refresh() {
    if (this.loading) {
      return;
    }

    this.loading = true;

    try {
      const result = await this.orm.call(
        MODEL,

        "pc_get_navigation_state",

        [],
      );

      this.state.available = result.available;

      this.state.unreadCount = result.unread_count;
    } catch {
      this.state.available = false;

      this.state.unreadCount = 0;
    } finally {
      this.loading = false;
    }
  }

  openCenter() {
    return this.action.doAction(
      "project_collaboration." + "action_project_notification_center",
    );
  }
}

registry.category("systray").add(
  "project_collaboration.NotificationBell",

  {
    Component: ProjectNotificationBell,
  },

  {
    sequence: 45,
  },
);
