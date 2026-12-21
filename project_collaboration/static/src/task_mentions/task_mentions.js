/** @odoo-module **/

import { Component, onWillDestroy, useState } from "@odoo/owl";

import { ProtectedTaskChatter } from "../task_chatter/task_chatter";

import { SuggestionService } from "@mail/core/common/suggestion_service";

import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

const TASK_MODEL = "project.task.item";

const MAX_MENTIONS = 10;

export class ProjectTaskMentionComposer extends Component {
  static template = "project_collaboration.TaskMentionComposer";

  static props = {
    taskId: Number,
    onPosted: Function,
    onUnavailable: Function,
  };

  setup() {
    this.state = useState({
      open: false,
      search: "",
      candidates: [],
      selected: [],
      body: "",
      loading: false,
      sending: false,
      error: "",
      notice: "",
    });

    this.requestVersion = 0;

    this.searchTimer = null;

    this.active = true;

    onWillDestroy(() => {
      this.active = false;

      this.requestVersion++;

      clearTimeout(this.searchTimer);
    });
  }

  get taskId() {
    return this.props.taskId;
  }

  isSelected(partnerId) {
    return this.state.selected.some((partner) => partner.id === partnerId);
  }

  async toggle() {
    if (this.state.sending) {
      return;
    }

    if (this.state.open) {
      this.close();

      return;
    }

    this.state.open = true;

    this.state.notice = "";

    await this.loadCandidates();
  }

  close() {
    if (this.state.sending) {
      return;
    }

    this.requestVersion++;

    clearTimeout(this.searchTimer);

    Object.assign(this.state, {
      open: false,
      search: "",
      candidates: [],
      selected: [],
      body: "",
      error: "",
      notice: "",
      loading: false,
    });
  }

  onSearchInput(event) {
    if (this.state.sending) {
      return;
    }

    this.state.search = event.target.value;

    this.requestVersion++;

    clearTimeout(this.searchTimer);

    this.state.candidates = [];

    this.state.loading = true;

    this.searchTimer = setTimeout(() => this.loadCandidates(), 300);
  }

  async loadCandidates() {
    if (!this.active || !this.state.open) {
      return;
    }

    const version = ++this.requestVersion;

    const taskId = this.taskId;

    this.state.loading = true;

    this.state.error = "";

    try {
      const candidates = await rpc(
        "/project_collaboration/task/mention/suggestions",
        {
          task_id: taskId,
          search: this.state.search,
          limit: 8,
          context: user.context,
        },
      );

      if (
        !this.active ||
        version !== this.requestVersion ||
        taskId !== this.taskId ||
        !this.state.open
      ) {
        return;
      }

      if (
        !Array.isArray(candidates) ||
        candidates.some(
          (candidate) =>
            !Number.isInteger(candidate.id) ||
            candidate.id <= 0 ||
            typeof candidate.name !== "string",
        )
      ) {
        throw new Error("Invalid mention response");
      }

      this.state.candidates = candidates;
    } catch {
      if (this.active && version === this.requestVersion) {
        this.state.candidates = [];

        this.state.selected = [];

        this.props.onUnavailable();
      }
    } finally {
      if (this.active && version === this.requestVersion) {
        this.state.loading = false;
      }
    }
  }

  selectCandidate(candidate) {
    if (
      !this.active ||
      !this.state.open ||
      this.state.loading ||
      this.state.sending ||
      this.isSelected(candidate.id) ||
      this.state.selected.length >= MAX_MENTIONS
    ) {
      return;
    }

    const authorizedCandidate = this.state.candidates.find(
      (item) => item.id === candidate.id,
    );

    if (!authorizedCandidate) {
      return;
    }

    this.state.selected.push({
      id: authorizedCandidate.id,
      name: authorizedCandidate.name,
    });

    this.state.error = "";
  }

  removeCandidate(partnerId) {
    if (this.state.sending) {
      return;
    }

    this.state.selected = this.state.selected.filter(
      (partner) => partner.id !== partnerId,
    );
  }

  async send() {
    if (
      !this.active ||
      this.state.sending ||
      !this.state.body.trim() ||
      !this.state.selected.length
    ) {
      return;
    }

    this.state.sending = true;

    this.state.error = "";

    const taskId = this.taskId;

    try {
      const paragraph = document.createElement("p");

      paragraph.textContent = this.state.body.trim();

      const result = await rpc("/mail/message/post", {
        thread_model: TASK_MODEL,

        thread_id: taskId,

        post_data: {
          body: paragraph.outerHTML,

          message_type: "comment",

          subtype_xmlid: "mail.mt_comment",

          mention_partner_ids: this.state.selected.map((partner) => partner.id),
        },

        context: user.context,
      });

      if (!this.active || taskId !== this.taskId) {
        return;
      }

      if (!result || !Number.isInteger(result.message_id)) {
        throw new Error("Invalid message posting response");
      }
    } catch {
      if (this.active) {
        this.state.selected = [];

        this.state.candidates = [];

        this.props.onUnavailable();
      }

      return;
    } finally {
      if (this.active) {
        this.state.sending = false;
      }
    }

    if (!this.active) {
      return;
    }

    this.close();

    // Refresh the existing protected task history.
    // Never use a generic native conversation refresh.

    this.props.onPosted();
  }
}

// ------------------------------------------------------
// Register on ProtectedTaskChatter, not native Chatter.
// ------------------------------------------------------

patch(ProtectedTaskChatter, {
  components: {
    ...ProtectedTaskChatter.components,

    ProjectTaskMentionComposer,
  },
});

// ------------------------------------------------------
// Preserve generic native suggestion restrictions.
// ------------------------------------------------------

patch(SuggestionService.prototype, {
  getSupportedDelimiters(thread, env) {
    const delimiters = super.getSupportedDelimiters(thread, env);

    if (thread?.model !== TASK_MODEL) {
      return delimiters;
    }

    return delimiters.filter((delimiter) => delimiter[0] !== "@");
  },

  async fetchPartnersRoles(term, thread, options) {
    if (thread?.model === TASK_MODEL) {
      return;
    }

    return super.fetchPartnersRoles(term, thread, options);
  },

  searchSuggestions(query, options = {}) {
    if (options.thread?.model === TASK_MODEL && query.delimiter === "@") {
      return {
        type: "Partner",
        suggestions: [],
      };
    }

    return super.searchSuggestions(query, options);
  },
});
