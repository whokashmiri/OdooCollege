import os

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError


# ==========================================================
# SECTION 1
# Execution safety
# ==========================================================

DATABASE = "odoo_pc_release_demo"

PREFIX = "pc11_demo_"

GROUP_PREFIX = (
    "project_collaboration.group_collaboration_"
)

MARKER = (
    "project_collaboration.release_demo_seed_v1"
)


if env.cr.dbname != DATABASE:
    raise RuntimeError(
        "This script may only run in "
        f"database {DATABASE}."
    )

if not env.su:
    raise RuntimeError(
        "Run this script using the Odoo shell."
    )


# ==========================================================
# SECTION 2
# Model references
# ==========================================================

Company = env["res.company"]

Users = env["res.users"]

Registration = env[
    "project.workspace.registration"
]

Workspace = env[
    "project.workspace"
]

Membership = env[
    "project.workspace.member"
]

Task = env[
    "project.task.item"
]

Channel = env[
    "discuss.channel"
]

Message = env[
    "mail.message"
]

CompanyAdmin = env[
    "project.workspace.company.admin"
]

Dashboard = env[
    "project.dashboard.service"
]

Parameters = env[
    "ir.config_parameter"
].sudo()


USER_SUFFIXES = (
    "owner",
    "admin",
    "manager_a",
    "manager_private",
    "manager_b",
    "member",
    "outsider",
    "former",
    "client",
)


# ==========================================================
# SECTION 3
# Helper functions
# ==========================================================

def require(condition, description):

    if not condition:
        raise RuntimeError(
            f"Verification failed: {description}"
        )

    print(f"PASS: {description}")


def as_user(records, user, companies=None):

    if companies is None:
        companies = user.company_ids

    scoped = records.with_user(user).with_context(
        allowed_company_ids=companies.ids,
    )

    if scoped.env.su:
        raise RuntimeError(
            "Business operations must not run "
            "in superuser mode."
        )

    return scoped


def make_user(
    suffix,
    role,
    companies,
    password,
):

    return Users.with_context(
        no_reset_password=True,
    ).create({

        "name": (
            "PC11 Demo " +
            suffix.replace("_", " ").title()
        ),

        "login": PREFIX + suffix,

        "password": password,

        "company_id": companies[0].id,

        "company_ids": [
            Command.set(companies.ids),
        ],

        "group_ids": [
            Command.set([
                env.ref("base.group_user").id,

                env.ref(
                    GROUP_PREFIX + role
                ).id,
            ]),
        ],

    })


def create_project(
    name,
    company,
    manager,
    registering_user,
):

    registration = as_user(
        Registration,
        registering_user,
        company,
    ).create({

        "name": name,

        "company_id": company.id,

        "manager_id": manager.id,

    })

    workspace = Workspace.search([
        (
            "registration_id",
            "=",
            registration.id,
        ),
    ])

    workspace.ensure_one()

    manager_workspace = as_user(
        workspace,
        manager,
        company,
    )

    manager_workspace.action_plan()

    manager_workspace.action_start()

    return workspace


def activate_member(
    workspace,
    manager,
    user,
    role,
):

    managed = as_user(
        workspace,
        manager,
    )

    managed.action_invite_member(
        user.id,
        role,
        "Release demonstration invitation",
    )

    managed.action_activate_member(
        user.id,
        "Release demonstration activation",
    )

    membership = Membership.search([
        ("workspace_id", "=", workspace.id),
        ("user_id", "=", user.id),
    ])

    membership.ensure_one()

    return membership


def create_task(
    workspace,
    manager,
    name,
    assignee,
    priority="normal",
    deadline=False,
):

    values = {

        "name": name,

        "workspace_id": workspace.id,

        "priority": priority,

        "assigned_user_ids": [
            Command.set([assignee.id]),
        ],

    }

    if deadline:
        values["deadline"] = deadline

    return as_user(
        Task,
        manager,
    ).create(values)


def visible(records, user, companies=None):

    try:

        return bool(
            as_user(
                env[records._name],
                user,
                companies,
            ).search_count([
                ("id", "in", records.ids),
            ])
        )

    except AccessError:

        return False


# ==========================================================
# SECTION 4
# Dataset creation
# ==========================================================

def seed():

    existing_users = Users.with_context(
        active_test=False,
    ).search([
        ("login", "=like", PREFIX + "%"),
    ])

    if Parameters.get_param(MARKER) == "1":

        require(
            set(existing_users.mapped("login")) == {
                PREFIX + suffix
                for suffix in USER_SUFFIXES
            },
            "Existing demonstration accounts verified",
        )

        print(
            "Dataset already initialized. "
            "No records were recreated."
        )

        return

    if existing_users:

        raise RuntimeError(
            "Partial demonstration data exists. "
            "Refusing to create duplicate records."
        )

    password = os.environ.get(
        "PC11_DEMO_PASSWORD",
        "",
    )

    if len(password) < 12:

        raise RuntimeError(
            "Provide a demonstration password "
            "of at least 12 characters."
        )


    # ------------------------------------------------------
    # Companies
    # ------------------------------------------------------

    company_a = Company.create({

        "name": "PC11 Demo Company A",

        "collaboration_enabled": True,

    })

    company_b = Company.create({

        "name": "PC11 Demo Company B",

        "collaboration_enabled": True,

    })

    both_companies = company_a | company_b


    # ------------------------------------------------------
    # Users
    # ------------------------------------------------------

    owner = make_user(
        "owner",
        "platform_owner",
        both_companies,
        password,
    )

    admin = make_user(
        "admin",
        "company_admin",
        both_companies,
        password,
    )

    manager_a = make_user(
        "manager_a",
        "project_manager",
        company_a,
        password,
    )

    manager_private = make_user(
        "manager_private",
        "project_manager",
        company_a,
        password,
    )

    manager_b = make_user(
        "manager_b",
        "project_manager",
        company_b,
        password,
    )

    member = make_user(
        "member",
        "project_member",
        both_companies,
        password,
    )

    outsider = make_user(
        "outsider",
        "project_member",
        company_a,
        password,
    )

    former = make_user(
        "former",
        "project_member",
        company_a,
        password,
    )

    client = make_user(
        "client",
        "client",
        company_a,
        password,
    )


    # ------------------------------------------------------
    # Company administrator assignment
    # ------------------------------------------------------

    as_user(
        CompanyAdmin,
        owner,
    ).create({

        "company_id": company_a.id,

        "user_id": admin.id,

    })


    # ------------------------------------------------------
    # Project registration
    # ------------------------------------------------------

    project_a = create_project(
        "PC11 Operations Project",
        company_a,
        manager_a,
        admin,
    )

    private_project = create_project(
        "PC11 Confidential Project",
        company_a,
        manager_private,
        admin,
    )

    project_b = create_project(
        "PC11 Delivery Project",
        company_b,
        manager_b,
        owner,
    )


    # ------------------------------------------------------
    # Memberships
    # ------------------------------------------------------

    activate_member(
        project_a,
        manager_a,
        member,
        "member",
    )

    former_membership = activate_member(
        project_a,
        manager_a,
        former,
        "member",
    )

    client_membership = activate_member(
        project_a,
        manager_a,
        client,
        "client",
    )


    # ------------------------------------------------------
    # Tasks and progress
    # ------------------------------------------------------

    now = fields.Datetime.now()

    upcoming_task = create_task(
        project_a,
        manager_a,
        "Prepare Operations Report",
        member,
        priority="high",
        deadline=now + timedelta(days=3),
    )

    overdue_task = create_task(
        project_a,
        manager_a,
        "Review Operations Budget",
        manager_a,
        priority="urgent",
        deadline=now - timedelta(days=3),
    )

    upcoming_task.write({
        "manual_progress": 20.0,
    })

    overdue_task.write({
        "manual_progress": 60.0,
    })

    upcoming_task.action_transition("to_do")

    upcoming_task.action_transition("in_progress")

    overdue_task.action_transition("to_do")

    private_task = create_task(
        private_project,
        manager_private,
        "PC11 CONFIDENTIAL TASK",
        manager_private,
        priority="high",
    )

    company_b_task = create_task(
        project_b,
        manager_b,
        "Prepare Delivery Schedule",
        manager_b,
    )


    # ------------------------------------------------------
    # Project discussion and task chatter
    # ------------------------------------------------------

    channel = Channel.search([
        ("workspace_id", "=", project_a.id),
    ])

    channel.ensure_one()

    as_user(
        channel,
        manager_a,
    ).message_post(
        body="Welcome to the Operations Project.",
        message_type="comment",
    )

    previous_message = as_user(
        channel,
        former,
    ).message_post(
        body="Message created before membership removal.",
        message_type="comment",
    )

    task_message = as_user(
        upcoming_task,
        member,
    ).message_post(
        body="I have started preparing the operations report.",
        message_type="comment",
    )


    # ------------------------------------------------------
    # Membership removal
    # ------------------------------------------------------

    as_user(
        project_a,
        manager_a,
    ).action_remove_member(
        former.id,
        "Release demonstration removal",
    )


    # ------------------------------------------------------
    # Publish approved client progress
    # ------------------------------------------------------

    publication = as_user(
        Dashboard,
        manager_a,
    ).pc_publish_client_progress(
        project_a.id,
        client_membership.id,
    )


    # ======================================================
    # SECTION 5
    # Dataset security verification
    # ======================================================

    require(
        visible(project_a, member),
        "Active member can access assigned project",
    )

    require(
        visible(upcoming_task, member),
        "Active member can access assigned task",
    )

    require(
        not visible(private_project, member),
        "Same-company private project is protected",
    )

    require(
        not visible(private_task, member),
        "Same-company private task is protected",
    )

    require(
        not visible(
            company_b_task,
            member,
            company_b,
        ),
        "Company switching does not grant task access",
    )

    require(
        not visible(project_a, outsider),
        "Same-company outsider cannot access project",
    )

    require(
        former_membership.state == "removed",
        "Former membership is removed",
    )

    require(
        not visible(project_a, former),
        "Removed member cannot access project",
    )

    require(
        not visible(channel, former),
        "Removed member cannot access channel",
    )

    require(
        not visible(previous_message, former),
        "Removed author cannot access old message",
    )

    require(
        not visible(task_message, outsider),
        "Outsider cannot access task message",
    )

    require(
        not visible(upcoming_task, client),
        "Read-only client cannot access private task",
    )

    require(
        not visible(upcoming_task, admin),
        "Company administrator cannot access private task",
    )

    require(
        abs(project_a.progress - 40.0) < 0.01,
        "Operations Project progress equals 40 percent",
    )

    require(
        abs(publication["progress"] - 40.0) < 0.01,
        "Published client snapshot equals 40 percent",
    )


    # ======================================================
    # SECTION 6
    # Record completion
    # ======================================================

    Parameters.set_param(
        MARKER,
        "1",
    )

    print()
    print("=" * 60)
    print("DEMONSTRATION DATASET CREATED")
    print("=" * 60)

    print("Database:", env.cr.dbname)

    print("Operations Project:", project_a.id)

    print("Confidential Project:", private_project.id)

    print("Delivery Project:", project_b.id)

    print("Operations Progress:", project_a.progress)

    print()
    print("Demonstration logins:")

    for suffix in USER_SUFFIXES:
        print(PREFIX + suffix)


# ==========================================================
# SECTION 7
# Transaction handling
# ==========================================================

try:

    seed()

    env.cr.commit()

    print()
    print("RELEASE_DEMO_SEED_OK: True")

except Exception:

    env.cr.rollback()

    print()
    print("RELEASE_DEMO_SEED_OK: False")

    raise