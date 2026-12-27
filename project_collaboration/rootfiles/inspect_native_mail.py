
import inspect


MODEL_FIELDS = {
    "mail.thread": [
        "message_ids",
        "message_follower_ids",
        "message_partner_ids",
    ],
    "mail.activity.mixin": [
        "activity_ids",
        "activity_state",
    ],
    "discuss.channel": [
        "name",
        "channel_type",
        "channel_member_ids",
        "channel_partner_ids",
        "group_public_id",
        "group_ids",
        "parent_channel_id",
        "uuid",
        "is_member",
        "message_ids",
    ],
    "discuss.channel.member": [
        "channel_id",
        "partner_id",
        "guest_id",
        "is_self",
        "seen_message_id",
        "fetched_message_id",
    ],
    "mail.message": [
        "model",
        "res_id",
        "author_id",
        "body",
        "date",
        "parent_id",
        "partner_ids",
        "attachment_ids",
        "notification_ids",
    ],
    "mail.followers": [
        "res_model",
        "res_id",
        "partner_id",
    ],
    "mail.notification": [
        "mail_message_id",
        "res_partner_id",
        "notification_type",
        "notification_status",
        "is_read",
    ],
    "ir.attachment": [
        "res_model",
        "res_id",
        "company_id",
        "public",
        "access_token",
        "mimetype",
    ],
    "mail.mail": [],
    "mail.guest": [],
    "bus.bus": [],
    "bus.listener.mixin": [],
    "ir.websocket": [],
}


MODEL_METHODS = {
    "discuss.channel": [
        "create",
        "write",
        "unlink",
        "add_members",
        "_add_members",
        "_action_unfollow",
        "_find_or_create_member_for_self",
        "_create_group",
        "_create_sub_channel",
        "_allow_invite_by_email",
        "_notify_thread",
        "_bus_send",
        "message_post",
    ],
    "discuss.channel.member": [
        "create",
        "write",
        "unlink",
        "_check_access",
        "_search",
    ],
    "mail.message": [
        "_search",
        "_check_access",
        "_get_forbidden_access",
        "_get_with_access",
        "create",
        "write",
        "unlink",
    ],
    "mail.thread": [
        "message_post",
        "message_notify",
        "message_subscribe",
        "message_unsubscribe",
        "_notify_thread",
        "_notify_get_recipients",
        "_notify_thread_by_email",
    ],
    "ir.attachment": [
        "_check_access",
        "_search",
        "_has_attachments_ownership",
        "create",
        "write",
        "unlink",
        "generate_access_token",
    ],
    "bus.bus": [
        "_sendone",
        "_sendmany",
        "_poll",
        "_poll_batch",
    ],
    "ir.websocket": [
        "_prepare_subscribe_data",
        "_build_bus_channel_list",
    ],
}


def heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


heading("INSTALLED MODULES")

modules = env["ir.module.module"].search([
    ("name", "in", [
        "base",
        "base_setup",
        "bus",
        "mail",
        "web",
        "web_tour",
        "html_editor",
        "project",
        "project_collaboration",
    ])
])

for module in modules.sorted("name"):
    print(
        module.name,
        module.state,
        module.latest_version,
    )


heading("REGISTERED MODELS AND FIELDS")

for model_name, field_names in MODEL_FIELDS.items():
    if model_name not in env.registry.models:
        print(model_name, "NOT REGISTERED")
        continue

    print("\nMODEL:", model_name)

    Model = env[model_name]

    for field_name in field_names:
        field = Model._fields.get(field_name)

        if field is None:
            print(field_name, "NOT FOUND")
            continue

        print(
            field_name,
            "| type:", field.type,
            "| relation:", getattr(
                field, "comodel_name", None
            ),
            "| store:", field.store,
            "| readonly:", field.readonly,
        )


heading("NATIVE METHOD SIGNATURES")

for model_name, methods in MODEL_METHODS.items():
    if model_name not in env.registry.models:
        print(model_name, "NOT REGISTERED")
        continue

    Model = env[model_name]

    print("\nMODEL:", model_name)

    for method_name in methods:
        method = getattr(Model, method_name, None)

        if method is None:
            print(method_name, "NOT FOUND")
            continue

        try:
            print(
                method_name,
                inspect.signature(method),
            )
        except (TypeError, ValueError):
            print(
                method_name,
                "SIGNATURE UNAVAILABLE",
            )


heading("NATIVE RECORD RULES")

protected_models = [
    "discuss.channel",
    "discuss.channel.member",
    "mail.message",
    "mail.followers",
    "mail.notification",
    "mail.activity",
    "ir.attachment",
    "bus.bus",
]

rules = env["ir.rule"].search([
    ("model_id.model", "in", protected_models)
])

for rule in rules:
    print("\nMODEL:", rule.model_id.model)
    print("RULE:", rule.name)
    print("GLOBAL:", rule["global"])
    print("ACTIVE:", rule.active)
    print("DOMAIN:", rule.domain_force)

    print(
        "CRUD:",
        rule.perm_read,
        rule.perm_write,
        rule.perm_create,
        rule.perm_unlink,
    )


heading("NATIVE ACCESS CONTROL LISTS")

access_records = env["ir.model.access"].search([
    ("model_id.model", "in", protected_models)
])

for access in access_records:
    print(
        access.model_id.model,
        "| group:", access.group_id.display_name,
        "| CRUD:",
        access.perm_read,
        access.perm_write,
        access.perm_create,
        access.perm_unlink,
    )


heading("USER TO PARTNER IDENTITY CHECK")

partner_users = {}

Users = env["res.users"].with_context(
    active_test=False
)

for user in Users.search([]):
    if user.partner_id:
        partner_users.setdefault(
            user.partner_id.id,
            [],
        ).append(user.id)

shared_partners = {
    partner_id: user_ids
    for partner_id, user_ids in partner_users.items()
    if len(user_ids) > 1
}

print("Shared partner identities:", shared_partners)


heading("INVESTIGATION COMPLETED")

env.cr.rollback()
