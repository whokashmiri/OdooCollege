/** @odoo-module **/

import {
  Component,
  onWillDestroy,
  useChildSubEnv,
  useEffect,
  useState,
} from "@odoo/owl";

import { Message } from "@mail/core/common/message";

import "@mail/chatter/web/form_renderer";

import { FormRenderer } from "@web/views/form/form_renderer";

import { rpc } from "@web/core/network/rpc";

import { user } from "@web/core/user";

import { useService } from "@web/core/utils/hooks";

import { patch } from "@web/core/utils/patch";

import { _t } from "@web/core/l10n/translation";

const TASK_MODEL = "project.task.item";

const PAGE_SIZE = 30;

const MAX_MESSAGE_LENGTH = 10000;

const MAX_SEARCH_LENGTH = 256;

function escapeMessageBody(value) {
  return value
    .replace(/\r\n?/g, "\n")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\n/g, "<br>");
}

class ProtectedTaskMessage extends Message {
  openMobileActions() {
    // Native mobile message actions are deliberately
    // unavailable for protected task chatter.
  }
}

export class ProtectedTaskChatter extends Component {
  static template = "project_collaboration.ProtectedTaskChatter";

  static components = {
    ProtectedTaskMessage,
  };

  static props = [
    "threadId?",
    "threadModel",
    "record",
    "saveRecord?",
    "highlightMessageId?",
    "has_activities?",
    "hasAttachmentPreview?",
    "hasParentReloadOnActivityChanged?",
    "hasParentReloadOnAttachmentsChanged?",
    "hasParentReloadOnFollowersUpdate?",
    "hasParentReloadOnMessagePosted?",
    "isAttachmentBoxVisibleInitially?",
    "isChatterAside?",
    "isInFormSheetBg?",
  ];

  // --------------------------------------------------
  // Component initialization
  // --------------------------------------------------

  setup() {
    this.store = useService("mail.store");

    this.generation = 0;

    this.state = useState({
      taskId: null,

      phase: "idle",

      messageIds: [],

      replyTo: {},

      canPost: false,

      busy: false,

      more: false,

      draft: "",

      parentId: null,

      searchInput: "",

      searchTerm: "",

      error: "",
    });

    useChildSubEnv({
      inChatter: {
        disabled: true,
      },
    });

    useEffect(
      () => {
        this.reset();

        if (this.current) {
          void this.load();
        }

        return () => {
          this.generation++;
        };
      },

      () => [
        this.props.threadId,

        this.props.record.data.pc_can_read_task_chatter,

        this.props.record.data.pc_can_post_task_chatter,
      ],
    );

    onWillDestroy(() => {
      this.generation++;
    });
  }

  // --------------------------------------------------
  // Derived properties
  // --------------------------------------------------

  get visible() {
    return Boolean(
      this.props.threadModel === TASK_MODEL &&
      Number.isInteger(this.props.threadId) &&
      this.props.threadId > 0 &&
      this.props.record.data.pc_can_read_task_chatter,
    );
  }

  get current() {
    return this.visible && this.state.taskId === this.props.threadId;
  }

  get thread() {
    if (!this.current) {
      return undefined;
    }

    return this.store.Thread.get({
      model: TASK_MODEL,

      id: this.state.taskId,
    });
  }

  get canPost() {
    return Boolean(
      this.current &&
      this.state.phase === "ready" &&
      this.state.canPost &&
      this.props.record.data.pc_can_post_task_chatter,
    );
  }

  get canSend() {
    const body = this.state.draft.trim();

    return Boolean(
      this.canPost &&
      !this.state.busy &&
      body.length > 0 &&
      body.length <= MAX_MESSAGE_LENGTH,
    );
  }

  // --------------------------------------------------
  // Component state and request isolation
  // --------------------------------------------------

  reset() {
    this.generation++;

    Object.assign(this.state, {
      taskId: this.props.threadId,

      phase: "idle",

      messageIds: [],

      replyTo: {},

      canPost: false,

      busy: false,

      more: false,

      draft: "",

      parentId: null,

      searchInput: "",

      searchTerm: "",

      error: "",
    });
  }

  isCurrent(generation, taskId) {
    return (
      this.current &&
      generation === this.generation &&
      taskId === this.state.taskId
    );
  }

  markUnavailable() {
    Object.assign(this.state, {
      phase: "unavailable",

      messageIds: [],

      replyTo: {},

      canPost: false,

      busy: false,

      more: false,

      draft: "",

      parentId: null,

      searchInput: "",

      searchTerm: "",

      error: _t(
        "The discussion is unavailable. " + "Refresh to check your access.",
      ),
    });
  }

  // --------------------------------------------------
  // Fresh server-side permission discovery
  // --------------------------------------------------

  async fetchCapabilities(generation, taskId) {
    const result = await rpc(
      "/mail/data",

      {
        fetch_params: [
          [
            "mail.thread",

            {
              thread_model: TASK_MODEL,

              thread_id: taskId,

              request_list: [
                "hasReadAccess",

                "hasWriteAccess",

                "canPostOnReadonly",

                "display_name",
              ],
            },
          ],
        ],

        context: user.context,
      },
    );

    if (!this.isCurrent(generation, taskId)) {
      return false;
    }

    const rows = result["mail.thread"] || [];

    const metadata = rows.find(
      (row) => row.model === TASK_MODEL && row.id === taskId,
    );

    if (!metadata || metadata.hasReadAccess !== true) {
      this.markUnavailable();

      return false;
    }

    this.store.insert(result);

    this.state.canPost = metadata.canPostOnReadonly === true;

    return true;
  }

  // --------------------------------------------------
  // Authorized task history
  // --------------------------------------------------

  async load({
    append = false,

    searchTerm = this.state.searchTerm,
  } = {}) {
    if (!this.current || this.state.busy) {
      return;
    }

    const generation = this.generation;

    const taskId = this.state.taskId;

    this.state.busy = true;

    this.state.error = "";

    if (!append) {
      this.state.phase = "loading";

      this.state.messageIds = [];

      this.state.replyTo = {};
    }

    try {
      const authorized = await this.fetchCapabilities(
        generation,

        taskId,
      );

      if (!authorized || !this.isCurrent(generation, taskId)) {
        return;
      }

      const fetchParams = {
        limit: PAGE_SIZE,
      };

      if (searchTerm) {
        fetchParams.search_term = searchTerm;
      }

      if (append && this.state.messageIds.length) {
        fetchParams.before = Math.min(...this.state.messageIds);
      }

      const result = await rpc(
        "/mail/thread/messages",

        {
          thread_model: TASK_MODEL,

          thread_id: taskId,

          fetch_params: fetchParams,

          context: user.context,
        },
      );

      if (!this.isCurrent(generation, taskId)) {
        return;
      }

      if (!result || !Array.isArray(result.messages) || !result.data) {
        throw new Error("Invalid task history response");
      }

      this.store.insert(result.data);

      const validatedIds = result.messages.filter((messageId) => {
        const message = this.store["mail.message"].get(messageId);

        return Boolean(
          Number.isInteger(messageId) &&
          message &&
          message.thread &&
          message.thread.model === TASK_MODEL &&
          message.thread.id === taskId,
        );
      });

      const ids = append
        ? [...this.state.messageIds, ...validatedIds]
        : validatedIds;

      this.state.messageIds = [...new Set(ids)].sort((a, b) => a - b);

      this.state.replyTo = {
        ...(append ? this.state.replyTo : {}),

        ...(result.reply_to || {}),
      };

      this.state.searchTerm = searchTerm;

      this.state.more = result.messages.length === PAGE_SIZE;

      this.state.phase = "ready";

      if (
        this.state.parentId &&
        !this.state.messageIds.includes(this.state.parentId)
      ) {
        this.state.parentId = null;
      }
    } catch (error) {
      if (this.isCurrent(generation, taskId)) {
        this.markUnavailable();
      }
    } finally {
      if (this.isCurrent(generation, taskId)) {
        this.state.busy = false;
      }
    }
  }

  // --------------------------------------------------
  // Native message access
  // --------------------------------------------------

  getMessage(messageId) {
    if (!this.current || !this.state.messageIds.includes(messageId)) {
      return undefined;
    }

    const message = this.store["mail.message"].get(messageId);

    if (
      !message ||
      !message.thread ||
      message.thread.model !== TASK_MODEL ||
      message.thread.id !== this.state.taskId
    ) {
      return undefined;
    }

    return message;
  }

  // --------------------------------------------------
  // Refresh and search
  // --------------------------------------------------

  refresh() {
    if (!this.state.busy) {
      void this.load();
    }
  }

  search() {
    if (this.state.busy) {
      return;
    }

    const searchTerm = this.state.searchInput.trim();

    if (searchTerm.length > MAX_SEARCH_LENGTH) {
      this.state.error = _t("The search term is too long.");

      return;
    }

    this.state.parentId = null;

    void this.load({
      searchTerm,
    });
  }

  onSearchKeydown(event) {
    if (event.key === "Enter") {
      event.preventDefault();

      this.search();
    }
  }

  clearSearch() {
    if (this.state.busy) {
      return;
    }

    this.state.searchInput = "";

    this.state.parentId = null;

    void this.load({
      searchTerm: "",
    });
  }

  loadOlder() {
    if (this.state.more && !this.state.busy) {
      void this.load({
        append: true,
      });
    }
  }

  // --------------------------------------------------
  // Reply handling
  // --------------------------------------------------

  selectReply(messageId) {
    if (!this.canPost || this.state.busy || !this.getMessage(messageId)) {
      return;
    }

    this.state.parentId = messageId;
  }

  cancelReply() {
    this.state.parentId = null;
  }

  // --------------------------------------------------
  // Authorized native message posting
  // --------------------------------------------------

  async send() {
    if (!this.canSend) {
      return;
    }

    const generation = this.generation;

    const taskId = this.state.taskId;

    const draft = this.state.draft.trim();

    const parentId = this.state.parentId;

    const body = escapeMessageBody(draft);

    if (body.length > 50000) {
      this.state.error = _t("The message is too long.");

      return;
    }

    this.state.busy = true;

    this.state.error = "";

    try {
      const postData = {
        body,

        message_type: "comment",

        subtype_xmlid: "mail.mt_comment",
      };

      if (parentId) {
        postData.parent_id = parentId;
      }

      const result = await rpc(
        "/mail/message/post",

        {
          thread_model: TASK_MODEL,

          thread_id: taskId,

          post_data: postData,

          context: user.context,
        },
      );

      if (!this.isCurrent(generation, taskId)) {
        return;
      }

      if (!result || !Number.isInteger(result.message_id)) {
        throw new Error("Invalid message posting response");
      }

      this.state.draft = "";

      this.state.parentId = null;

      this.state.searchInput = "";

      this.state.searchTerm = "";

      // Release the posting lock before refreshing.

      this.state.busy = false;

      // Recheck authorization and retrieve history
      // from the secured native history endpoint.

      await this.load({
        searchTerm: "",
      });
    } catch (error) {
      if (this.isCurrent(generation, taskId)) {
        this.markUnavailable();
      }
    } finally {
      if (this.isCurrent(generation, taskId)) {
        this.state.busy = false;
      }
    }
  }
}

// ------------------------------------------------------
// Scope native chatter replacement to project tasks only.
// ------------------------------------------------------

patch(FormRenderer.prototype, {
  setup() {
    super.setup(...arguments);

    if (this.props.record.resModel === TASK_MODEL) {
      this.mailComponents = {
        ...this.mailComponents,

        Chatter: ProtectedTaskChatter,
      };
    }
  },

  mailLayout(hasAttachmentContainer) {
    const record = this.props.record;

    if (record.resModel === TASK_MODEL) {
      if (!record.resId || !record.data.pc_can_read_task_chatter) {
        return "NONE";
      }
    }

    return super.mailLayout(hasAttachmentContainer);
  },
});
