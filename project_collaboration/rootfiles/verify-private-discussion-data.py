Channel = env["discuss.channel"].sudo()
Message = env["mail.message"].sudo()
Attachment = env["ir.attachment"].sudo()
Followers = env["mail.followers"].sudo()

channels = Channel.search([
    ("workspace_id", "!=", False),
])

messages = Message.search([
    ("model", "=", "discuss.channel"),
    ("res_id", "in", channels.ids),
])

unmarked_messages = messages.filtered(
    lambda message: not message.pc_workspace_id
)

incorrect_ownership = messages.filtered(
    lambda message: (
        message.pc_workspace_id
        != Channel.browse(
            message.res_id
        ).workspace_id
    )
)

channel_attachments = Attachment.search_count([
    ("res_model", "=", "discuss.channel"),
    ("res_id", "in", channels.ids),
])

message_attachments = Attachment.search_count([
    ("res_model", "=", "mail.message"),
    ("res_id", "in", messages.ids),
])

linked_attachments = sum(
    len(message.attachment_ids)
    for message in messages
)

followers = Followers.search_count([
    ("res_model", "=", "discuss.channel"),
    ("res_id", "in", channels.ids),
])

results = {

    "Unmarked discussion messages":
        len(unmarked_messages),

    "Incorrect message ownership":
        len(incorrect_ownership),

    "Direct discussion attachments":
        channel_attachments,

    "Discussion message attachments":
        message_attachments,

    "Linked discussion attachments":
        linked_attachments,

    "Native discussion followers":
        followers,

}

for model_name in (
    "mail.notification",
    "mail.mail",
    "mail.message.schedule",
):

    results[model_name] = (
        env[model_name].sudo().search_count([
            (
                "mail_message_id",
                "in",
                messages.ids,
            ),
        ])
    )

print()
print("=" * 65)
print("PROTECTED DISCUSSION DATA AUDIT")
print("=" * 65)

print("Protected channels:", len(channels))
print("Protected messages:", len(messages))
print()

for label, count in results.items():

    print(f"{label}: {count}")

success = all(
    count == 0
    for count in results.values()
)

print("=" * 65)
print("PROTECTED_DISCUSSION_DATA_OK:", success)
print("=" * 65)

env.cr.rollback()

if not success:
    raise SystemExit(1)