$ErrorActionPreference = "Stop"

Set-Location C:\Codebase\Odoo19

@'
import ast
from pathlib import Path


root = Path("custom-addons/project_collaboration")

odoo_addons = Path("odoo/addons")

native_base = Path("odoo/odoo/addons/base")

target = Path("logs/phase08-task-chatter-source.txt")

target.parent.mkdir(
    parents=True,
    exist_ok=True,
)


def full(path):

    if not path.is_file():

        print(
            f"\nMISSING: {path}",
            file=out,
        )

        return

    print(
        f"\n{'=' * 75}\nFILE: {path}\n{'=' * 75}",
        file=out,
    )

    print(
        path.read_text(
            encoding="utf-8-sig",
        ),
        file=out,
    )


def selected(path, names):

    if not path.is_file():

        print(
            f"\nMISSING: {path}",
            file=out,
        )

        return

    source = path.read_text(
        encoding="utf-8-sig",
    )

    lines = source.splitlines()

    tree = ast.parse(source)

    print(
        f"\n{'=' * 75}\nFILE: {path}\n{'=' * 75}",
        file=out,
    )

    found = set()

    for node in ast.walk(tree):

        if not isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        ):

            continue

        if node.name not in names:

            continue

        start = min(
            [node.lineno]
            + [
                decorator.lineno
                for decorator
                in node.decorator_list
            ]
        )

        print(
            f"\nMETHOD: {node.name}",
            file=out,
        )

        print(
            "\n".join(
                lines[start - 1:node.end_lineno]
            ),
            file=out,
        )

        found.add(node.name)

    print(
        "\nMISSING METHOD NAMES:",
        ", ".join(sorted(names - found)),
        file=out,
    )


with target.open(
    "w",
    encoding="utf-8",
) as out:

    print(
        "PHASE 08 TASK CHATTER SOURCE INSPECTION",
        file=out,
    )

    # Custom module configuration

    full(root / "__manifest__.py")
    full(root / "models/__init__.py")
    full(root / "controllers/__init__.py")
    full(root / "tests/__init__.py")

    full(root / "tests/membership_common.py")
    full(root / "views/task_views.xml")

    # Existing custom messaging security

    for path in sorted(
        (root / "models").glob("*.py")
    ):

        name = path.stem

        if (
            name.startswith((
                "mail_",
                "discuss_",
                "communication_",
                "identity_",
            ))
            or any(
                value in name
                for value in (
                    "attachment",
                    "binary",
                    "notification",
                    "bus",
                    "activity",
                    "follower",
                    "partner",
                    "communication",
                    "security_guard",
                )
            )
        ):

            full(path)

    # Custom access rules

    for path in sorted(
        (root / "security").glob("*.xml")
    ):

        full(path)

    full(
        root / "security/ir.model.access.csv"
    )

    # Custom controllers

    for path in sorted(
        (root / "controllers").glob("*.py")
    ):

        full(path)

    # Task lifecycle methods

    selected(
        root / "models/project_task_item.py",
        {
            "create",
            "write",
            "action_transition",
            "_revoke_assignment",
            "_check_open_ancestors",
            "_get_task_authority",
            "unlink",
        },
    )

    # Project lifecycle and revocation

    selected(
        root / "models/project_workspace.py",
        {
            "_check_task_project_open",
            "_check_project_manager_authority",
            "action_suspend_member",
            "action_remove_member",
            "_sync_discussion_members",
            "_sync_discussion_channel",
        },
    )

    # Membership implementation

    for path in sorted(
        (root / "models").glob("*.py")
    ):

        source = path.read_text(
            encoding="utf-8-sig",
        )

        if (
            "project.workspace.member" in source
            and "def _apply_membership_change(" in source
        ):

            full(path)

    # Native Odoo mail module

    mail = odoo_addons / "mail"

    full(mail / "__manifest__.py")

    selected(
        mail / "models/mail_thread.py",
        {
            "create",
            "write",
            "message_post",
            "message_notify",
            "message_new",
            "message_update",
            "_message_create",
            "_message_log",
            "_message_post_after_hook",
            "_get_thread_with_access",
            "message_subscribe",
            "message_unsubscribe",
            "_message_subscribe",
            "_message_auto_subscribe",
            "_notify_thread",
            "_notify_get_recipients",
            "_notify_thread_by_inbox",
            "_notify_thread_by_email",
            "_message_get_suggested_recipients",
            "_partner_find_from_emails_single",
            "_process_attachments_for_post",
            "_get_mail_thread_data",
        },
    )

    selected(
        mail / "models/mail_message.py",
        {
            "create",
            "write",
            "unlink",
            "_search",
            "_check_access",
            "read",
            "_message_fetch",
            "_to_store",
            "_message_reaction",
            "_get_message_with_access",
        },
    )

    # Native activity infrastructure

    selected(
        mail / "models/mail_activity.py",
        {
            "create",
            "write",
            "unlink",
            "_search",
            "_check_access",
            "action_feedback",
            "_action_done",
            "action_done",
            "_notify",
            "action_notify",
            "_to_store",
        },
    )

    selected(
        mail / "models/mail_activity_mixin.py",
        {
            "activity_schedule",
            "activity_feedback",
            "activity_unlink",
            "activity_reschedule",
            "activity_search",
            "_activity_schedule",
            "_compute_activity_state",
            "_search_activity_state",
        },
    )

    # Native followers and notifications

    for filename in (
        "mail_followers.py",
        "mail_notification.py",
        "mail_mail.py",
    ):

        selected(
            mail / "models" / filename,
            {
                "create",
                "write",
                "unlink",
                "_search",
                "_check_access",
                "_insert_followers",
                "_get_recipient_data",
                "_to_store",
                "send",
                "_send",
            },
        )

    # Native attachment security

    for path in (
        native_base / "models/ir_attachment.py",
        mail / "models/ir_attachment.py",
        native_base / "models/ir_binary.py",
    ):

        selected(
            path,
            {
                "create",
                "write",
                "unlink",
                "_search",
                "_check_access",
                "check",
                "validate_access",
                "_find_record",
                "_get_stream_from",
                "_record_to_stream",
                "_to_store",
            },
        )

    # Native HTTP controllers

    for name in (
        "thread.py",
        "attachment.py",
        "activity.py",
    ):

        full(mail / "controllers" / name)

    for path in sorted(
        (mail / "controllers").rglob("*.py")
    ):

        source = path.read_text(
            encoding="utf-8-sig",
        )

        if (
            any(
                value in source
                for value in (
                    "mention_suggestions",
                    "/mail/partner",
                    "/mail/activity",
                    "/mail/message/reaction",
                )
            )
            and path.name not in (
                "thread.py",
                "attachment.py",
                "activity.py",
            )
        ):

            full(path)

    full(
        odoo_addons / "web/controllers/binary.py"
    )

    full(
        mail / "security/mail_security.xml"
    )

    full(
        mail / "security/ir.model.access.csv"
    )


print(
    "Source audit saved:",
    target.resolve(),
)

'@ | .\venv\Scripts\python.exe -

exit $LASTEXITCODE