/** @odoo-module **/

import { Component, onWillDestroy, useState } from "@odoo/owl";

import { ProtectedTaskChatter } from "../task_chatter/task_chatter";

import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

const TASK_MODEL = "project.task.item";

export class ProjectTaskActivities extends Component {
  static template = "project_collaboration.TaskActivityPanel";

  static props = {
    taskId: Number,
    canPost: Boolean,
    onChanged: Function,
    onUnavailable: Function,
  };

  setup() {
    this.orm = useService("orm");

    this.alive = true;

    this.state = useState({
      open: false,
      loading: false,
      busy: false,

      activities: [],
      assignees: [],

      canPost: false,

      summary: "",
      note: "",
      deadline: "",
      assignedUserId: "",

      editId: null,
      editMode: "",
      editDeadline: "",
      editAssigneeId: "",
      feedback: "",

      error: "",
    });

    onWillDestroy(() => {
      this.alive = false;
    });
  }

  get canPost() {
    return this.props.canPost && this.state.canPost;
  }

  get canSchedule() {
    return Boolean(
      this.canPost &&
      !this.state.loading &&
      !this.state.busy &&
      this.state.summary.trim() &&
      this.state.deadline &&
      this.state.assignedUserId,
    );
  }

  async call(method, args = []) {
    return this.orm.call(TASK_MODEL, method, [[this.props.taskId], ...args]);
  }

  async toggle() {
    if (this.state.loading || this.state.busy) {
      return;
    }

    this.state.open = !this.state.open;

    if (this.state.open) {
      await this.load();
    } else {
      this.state.activities = [];
      this.state.assignees = [];

      this.state.summary = "";
      this.state.note = "";

      this.state.canPost = false;

      this.resetEdit();
    }
  }

  async load() {
    if (!this.alive || this.state.loading) {
      return false;
    }

    this.state.loading = true;
    this.state.error = "";

    try {
      const data = await this.call("pc_activity_panel");

      if (!this.alive) {
        return false;
      }

      this.state.activities = data.activities;
      this.state.assignees = data.assignees;

      this.state.canPost = data.can_post;

      if (!this.state.deadline) {
        this.state.deadline = data.today;
      }

      const candidateIds = data.assignees.map((candidate) =>
        String(candidate.id),
      );

      if (!candidateIds.includes(this.state.assignedUserId)) {
        const current = String(data.current_user_id);

        this.state.assignedUserId = candidateIds.includes(current)
          ? current
          : candidateIds[0] || "";
      }

      return true;
    } catch {
      if (!this.alive) {
        return false;
      }

      this.state.activities = [];
      this.state.assignees = [];

      this.state.canPost = false;

      this.state.summary = "";
      this.state.note = "";

      this.resetEdit();

      this.props.onUnavailable();

      return false;
    } finally {
      if (this.alive) {
        this.state.loading = false;
      }
    }
  }

  refresh() {
    if (!this.state.busy) {
      this.resetEdit();

      return this.load();
    }
  }

  async schedule() {
    if (!this.canSchedule) {
      return;
    }

    const succeeded = await this.mutate("pc_schedule_activity", [
      Number(this.state.assignedUserId),
      this.state.summary.trim(),
      this.state.deadline,
      this.state.note,
    ]);

    if (succeeded && this.alive) {
      this.state.summary = "";
      this.state.note = "";
    }
  }

  begin(row, mode) {
    if (!this.canPost || this.state.loading || this.state.busy) {
      return;
    }

    if (mode === "complete" && !row.can_complete) {
      return;
    }

    if (["change", "cancel"].includes(mode) && !row.can_manage) {
      return;
    }

    this.state.editId = row.id;

    this.state.editMode = mode;

    this.state.editDeadline = row.date_deadline;

    this.state.editAssigneeId = String(row.assigned_user_id);

    this.state.feedback = "";
  }

  resetEdit() {
    this.state.editId = null;

    this.state.editMode = "";

    this.state.editDeadline = "";

    this.state.editAssigneeId = "";

    this.state.feedback = "";
  }

  async confirm() {
    if (!this.canPost || this.state.busy) {
      return;
    }

    const row = this.state.activities.find(
      (activity) => activity.id === this.state.editId,
    );

    if (!row) {
      return;
    }

    const mode = this.state.editMode;

    let succeeded = false;

    if (mode === "change" && row.can_manage && this.state.editDeadline) {
      succeeded = await this.mutate("pc_change_activity", [
        row.id,
        this.state.editDeadline,
        row.can_reassign ? Number(this.state.editAssigneeId) : null,
      ]);
    } else if (mode === "complete" && row.can_complete) {
      succeeded = await this.mutate("pc_complete_activity", [
        row.id,
        this.state.feedback,
      ]);
    } else if (mode === "cancel" && row.can_manage) {
      if (!this.state.feedback.trim()) {
        this.state.error = _t("A cancellation reason is required.");

        return;
      }

      succeeded = await this.mutate("pc_cancel_activity", [
        row.id,
        this.state.feedback.trim(),
      ]);
    }

    if (succeeded && this.alive) {
      this.resetEdit();

      if (mode === "complete") {
        // Completion creates a protected
        // task chatter message.
        this.props.onChanged();
      }
    }
  }

  async mutate(method, args) {
    if (this.state.busy || this.state.loading || !this.canPost) {
      return false;
    }

    this.state.busy = true;

    this.state.error = "";

    try {
      await this.call(method, args);

      if (!this.alive) {
        return false;
      }

      return await this.load();
    } catch {
      if (!this.alive) {
        return false;
      }

      this.resetEdit();

      const available = await this.load();

      if (available && this.alive) {
        this.state.error = _t("The activity operation was rejected.");
      }

      return false;
    } finally {
      if (this.alive) {
        this.state.busy = false;
      }
    }
  }
}

patch(ProtectedTaskChatter, {
  components: {
    ...ProtectedTaskChatter.components,
    ProjectTaskActivities,
  },
});
