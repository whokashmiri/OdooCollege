from uuid import uuid4

from odoo import api, Command, SUPERUSER_ID

from odoo.exceptions import (
    AccessError,
    ValidationError,
)

from psycopg2.errors import LockNotAvailable


# ==================================================
# SECTION 1 — Safety boundary
# ==================================================

DATABASE_NAME = "odoo_pc_concurrency_test"

if env.cr.dbname != DATABASE_NAME:
    raise RuntimeError(
        "Refusing to execute concurrency tests "
        "outside the disposable test database."
    )

registry = env.registry

run_id = uuid4().hex[:12]

MODULE = "project_collaboration"

WORKSPACE = "project.workspace"

MEMBERSHIP = "project.workspace.member"

TASK = "project.task.item"

DASHBOARD = "project.dashboard.service"

NOTIFICATION = "project.notification.service"


# ==================================================
# SECTION 2 — Independent database transactions
# ==================================================

def run(operation, *, commit=False):

    with registry.cursor() as cr:

        tx = api.Environment(
            cr,
            SUPERUSER_ID,
            {},
        )

        try:

            result = operation(tx)

            tx.flush_all()

            if commit:
                cr.commit()
            else:
                cr.rollback()

            return result

        except Exception:

            cr.rollback()

            raise


def as_user(e, uid, model, record_id=None):

    records = e[model].with_user(uid).with_context(
        allowed_company_ids=[fixture["company"]],
    )

    assert not records.env.su
    assert records.env.uid == uid

    if record_id is not None:
        return records.browse(record_id)

    return records


def expect_denied(operation, exception=AccessError):

    try:

        run(operation)

    except exception:

        return

    raise AssertionError(
        "The operation succeeded despite revocation."
    )


# ==================================================
# SECTION 3 — Create committed fixtures
# ==================================================

def create_fixtures(e):

    company = e["res.company"].create({
        "name": f"PC11 Concurrency {run_id}",
        "collaboration_enabled": True,
    })

    def create_user(label, role):

        return e["res.users"].with_context(
            no_reset_password=True,
        ).create({

            "name": f"PC11 {label} {run_id}",

            "login": f"pc11_{label}_{run_id}",

            "password": uuid4().hex,

            "company_id": company.id,

            "company_ids": [
                Command.set([company.id]),
            ],

            "group_ids": [
                Command.set([
                    e.ref("base.group_user").id,

                    e.ref(
                        f"{MODULE}.group_collaboration_{role}"
                    ).id,
                ]),
            ],

        })

    owner = create_user(
        "owner",
        "platform_owner",
    )

    manager = create_user(
        "manager",
        "project_manager",
    )

    member = create_user(
        "member",
        "project_member",
    )

    survivor = create_user(
        "survivor",
        "project_member",
    )

    client = create_user(
        "client",
        "client",
    )

    identity_probe_user = create_user(
        "identity_probe",
        "project_member",
    )

    context = {
        "allowed_company_ids": [company.id],
    }

    Registration = e[
        "project.workspace.registration"
    ].with_user(owner).with_context(context)

    def create_project(label, participant, role):

        registration = Registration.create({
            "name": f"PC11 {label} {run_id}",
            "company_id": company.id,
            "manager_id": manager.id,
        })

        workspace = e[WORKSPACE].search([
            (
                "registration_id",
                "=",
                registration.id,
            ),
        ])

        workspace.ensure_one()

        managed = workspace.with_user(
            manager
        ).with_context(context)

        managed.action_invite_member(
            participant.id,
            role,
            "Concurrency fixture invitation",
        )

        managed.action_activate_member(
            participant.id,
            "Concurrency fixture activation",
        )

        membership = e[MEMBERSHIP].search([
            ("workspace_id", "=", workspace.id),
            ("user_id", "=", participant.id),
        ])

        membership.ensure_one()

        task = e[TASK].with_user(
            manager
        ).with_context(context).create({
            "name": f"PC11 Task {label} {run_id}",
            "workspace_id": workspace.id,
        })

        channel = e["discuss.channel"].search([
            ("workspace_id", "=", workspace.id),
        ])

        channel.ensure_one()

        return {

            "workspace": workspace.id,

            "membership": membership.id,

            "task": task.id,

            "channel": channel.id,

        }

    projects = {

        "discussion": create_project(
            "Discussion",
            member,
            "member",
        ),

        "assignment": create_project(
            "Assignment",
            member,
            "member",
        ),

        "attachment": create_project(
            "Attachment",
            member,
            "member",
        ),

        "notification": create_project(
            "Notification",
            member,
            "member",
        ),

        "publication": create_project(
            "Publication",
            client,
            "client",
        ),

    }

    announcement_project = e[WORKSPACE].browse(
        projects["notification"]["workspace"]
    ).with_user(manager).with_context(context)

    announcement_project.action_invite_member(
        survivor.id,
        "member",
        "Notification positive-control member",
    )

    announcement_project.action_activate_member(
        survivor.id,
        "Notification positive-control activation",
    )

    return {

        "company": company.id,

        "owner": owner.id,

        "manager": manager.id,

        "member": member.id,

        "survivor": survivor.id,

        "client": client.id,

        "identity_probe_user": identity_probe_user.id,

        "projects": projects,

    }


fixture = run(
    create_fixtures,
    commit=True,
)

projects = fixture["projects"]

manager_id = fixture["manager"]

member_id = fixture["member"]

client_id = fixture["client"]

survivor_id = fixture["survivor"]

passed = []

print("FIXTURE CREATED:", run_id)


# ==================================================
# SECTION 4 — Membership lifecycle helper
# ==================================================

def revoke(e, project, user_id, *, suspend=False):

    workspace = as_user(
        e,
        manager_id,
        WORKSPACE,
        project["workspace"],
    )

    if suspend:

        return workspace.action_suspend_member(
            user_id,
            "Concurrent security suspension",
        )

    return workspace.action_remove_member(
        user_id,
        "Concurrent security removal",
    )


# ==================================================
# SECTION 5 — Concurrent transaction runner
# ==================================================

def check_race(
    label,
    revocation,
    operation,
    *,
    expected_exception=AccessError,
    verification=None,
):

    print()
    print("=" * 65)
    print(label)
    print("=" * 65)

    # Positive control:
    # Before revocation, the operation must work.
    # Roll it back so it has no lasting effects.
    run(operation)

    print("PASS: Operation allowed before revocation.")

    with registry.cursor() as first_cursor:

        first_env = api.Environment(
            first_cursor,
            SUPERUSER_ID,
            {},
        )

        # Transaction A changes membership but
        # deliberately does not commit yet.
        revocation(first_env)

        first_env.flush_all()

        print(
            "PASS: Revocation executed; "
            "transaction remains open."
        )

        with registry.cursor() as second_cursor:

            second_env = api.Environment(
                second_cursor,
                SUPERUSER_ID,
                {},
            )

            second_cursor.execute(
                "SET LOCAL lock_timeout = '750ms'"
            )

            try:

                operation(second_env)

                second_env.flush_all()

            except LockNotAvailable:

                print(
                    "PASS: Concurrent operation "
                    "blocked by a database lock."
                )

            else:

                raise AssertionError(
                    "Concurrent operation was not blocked."
                )

            finally:

                second_cursor.rollback()

        # Make membership revocation permanent.
        first_cursor.commit()

    print("PASS: Membership revocation committed.")

    # A new transaction must re-evaluate access.
    if expected_exception is not None:

        expect_denied(
            operation,
            expected_exception,
        )

        print(
            "PASS: Retried operation denied."
        )

    else:

        run(
            operation,
            commit=True,
        )

        print(
            "PASS: Authorized operation retried "
            "successfully."
        )

    if verification is not None:

        run(verification)

        print(
            "PASS: Persistent database state verified."
        )

    passed.append(label)


# ==================================================
# SECTION 6 — Remove member versus discussion post
# ==================================================

project = projects["discussion"]

discussion_marker = f"PC11-discussion-{run_id}"


def post_discussion(e):

    return as_user(
        e,
        member_id,
        "discuss.channel",
        project["channel"],
    ).message_post(
        body=discussion_marker,
        message_type="comment",
        subtype_xmlid="mail.mt_comment",
    )


def verify_discussion(e):

    membership = e[MEMBERSHIP].browse(
        project["membership"]
    )

    assert membership.state == "removed"

    count = e["mail.message"].search_count([
        ("model", "=", "discuss.channel"),
        ("res_id", "=", project["channel"]),
        ("body", "ilike", discussion_marker),
    ])

    assert count == 0, (
        "Forbidden message was persisted."
    )


check_race(
    "01 — Membership removal versus discussion posting",
    lambda e: revoke(e, project, member_id),
    post_discussion,
    verification=verify_discussion,
)


# ==================================================
# SECTION 7 — Suspend member versus task assignment
# ==================================================

project = projects["assignment"]


def assign_task(e):

    return as_user(
        e,
        manager_id,
        TASK,
        project["task"],
    ).write({
        "assigned_user_ids": [
            Command.set([member_id]),
        ],
    })


def verify_assignment(e):

    membership = e[MEMBERSHIP].browse(
        project["membership"]
    )

    assert membership.state == "suspended"

    task = e[TASK].browse(project["task"])

    assert member_id not in task.assigned_user_ids.ids


check_race(
    "02 — Membership suspension versus task assignment",
    lambda e: revoke(
        e,
        project,
        member_id,
        suspend=True,
    ),
    assign_task,
    expected_exception=ValidationError,
    verification=verify_assignment,
)


# ==================================================
# SECTION 8 — Remove member versus attachment upload
# ==================================================

project = projects["attachment"]

filename = f"pc11-{run_id}.txt"


def upload_attachment(e):

    return as_user(
        e,
        member_id,
        TASK,
        project["task"],
    )._pc_post_task_attachment(
        filename=filename,
        content=b"Concurrency security fixture",
        caption=filename,
    )


def verify_attachment(e):

    membership = e[MEMBERSHIP].browse(
        project["membership"]
    )

    assert membership.state == "removed"

    attachments = e["ir.attachment"].search_count([
        ("pc_task_id", "=", project["task"]),
        ("name", "=", filename),
    ])

    assert attachments == 0


check_race(
    "03 — Membership removal versus attachment upload",
    lambda e: revoke(e, project, member_id),
    upload_attachment,
    verification=verify_attachment,
)


# ==================================================
# SECTION 9 — Remove member versus notification
# ==================================================

project = projects["notification"]


def announcement(e):

    return as_user(
        e,
        manager_id,
        WORKSPACE,
        project["workspace"],
    ).action_pc_announce(
        f"PC11 announcement {run_id}"
    )


# Create an authorized notification before removal.
run(
    announcement,
    commit=True,
)


def previous_notification(e):

    notification = e["project.notification"].search([
        ("workspace_id", "=", project["workspace"]),
        ("recipient_id", "=", member_id),
        ("event_type", "=", "project_announcement"),
    ], limit=1)

    notification.ensure_one()

    return notification.token


old_token = run(previous_notification)


def verify_notifications(e):

    Notification = e["project.notification"]

    base_domain = [
        ("workspace_id", "=", project["workspace"]),
        ("event_type", "=", "project_announcement"),
    ]

    removed_count = Notification.search_count(
        base_domain + [
            ("recipient_id", "=", member_id),
        ]
    )

    survivor_count = Notification.search_count(
        base_domain + [
            ("recipient_id", "=", survivor_id),
        ]
    )

    # The removed member retains only the historical
    # stored notification, which must be inaccessible.
    assert removed_count == 1

    # The remaining active member receives both.
    assert survivor_count == 2

    service = as_user(
        e,
        member_id,
        NOTIFICATION,
    )

    result = service.pc_list_notifications(
        limit=100,
    )

    visible_tokens = {
        item["token"]
        for item in result["items"]
    }

    assert old_token not in visible_tokens

    with e.cr.savepoint():

        try:

            service.pc_open_notification(
                old_token,
            )

        except AccessError:

            pass

        else:

            raise AssertionError(
                "Removed member opened an old "
                "protected notification."
            )


check_race(
    "04 — Membership removal versus notification delivery",
    lambda e: revoke(e, project, member_id),
    announcement,
    expected_exception=None,
    verification=verify_notifications,
)


# ==================================================
# SECTION 10 — Remove client versus publication
# ==================================================

project = projects["publication"]


def publish(e):

    return as_user(
        e,
        manager_id,
        DASHBOARD,
    ).pc_publish_client_progress(
        project["workspace"],
        project["membership"],
    )


# Establish an existing authorized publication.
run(
    publish,
    commit=True,
)


def verify_client_before_removal(e):

    dashboard = as_user(
        e,
        client_id,
        DASHBOARD,
    ).pc_get_dashboard("client")

    assert dashboard["available"] is True


run(verify_client_before_removal)


def verify_publication(e):

    snapshot = e[
        "project.client.progress.snapshot"
    ].search([
        (
            "membership_id",
            "=",
            project["membership"],
        ),
    ])

    snapshot.ensure_one()

    assert snapshot.revoked_at

    dashboard = as_user(
        e,
        client_id,
        DASHBOARD,
    ).pc_get_dashboard("client")

    assert dashboard["available"] is False


check_race(
    "05 — Client removal versus progress publication",
    lambda e: revoke(e, project, client_id),
    publish,
    verification=verify_publication,
)


# ==================================================
# SECTION 11 — Final report
# ==================================================

print()
print("=" * 65)
print("BUSINESS CONCURRENCY RESULTS")
print("=" * 65)

for label in passed:

    print("PASS:", label)

print()

print("Passed:", len(passed), "/ 5")

print(
    "BUSINESS_CONCURRENCY_OK:",
    len(passed) == 5,
)

print("Fixture run identifier:", run_id)

print("=" * 65)

env.cr.rollback()

if len(passed) != 5:
    raise SystemExit(1)