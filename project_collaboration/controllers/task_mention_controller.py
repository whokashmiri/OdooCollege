from werkzeug.exceptions import NotFound

from odoo import http
from odoo.exceptions import AccessError

from .discussion_security import (
    _authorized_task_thread,
)


class ProjectTaskMentionController(http.Controller):

    @http.route(
        "/project_collaboration/task/mention/suggestions",
        type="jsonrpc",
        auth="user",
        methods=["POST"],
        readonly=False,
    )
    def task_mention_suggestions(
        self,
        task_id,
        search="",
        limit=8,
        context=None,
    ):

        task = _authorized_task_thread(
            task_id,
            posting=True,
            context=context,
        )

        try:

            return task._pc_search_task_mentions(
                search=search,
                limit=limit,
            )

        except AccessError:

            raise NotFound() from None