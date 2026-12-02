# Phase 08 — Project Collaboration and Chat

## Objective

Provide a project-specific discussion area and task-level collaboration while reusing Odoo's native messaging infrastructure where practical.

## Investigation first

Inspect Odoo 19 Community source and installed addon manifests/models for:
- `mail.thread`
- `mail.activity.mixin`
- `discuss.channel`
- `mail.message`
- notification and bus behavior

Confirm which capabilities are available in the current installation before selecting the design.

## Requirements

- Each project has a dedicated discussion space.
- Only active project members can participate.
- Message history is protected by project authorization.
- Support sender, timestamp, replies/threading where native support allows, attachments and mentions where available.
- Task chatter is linked to the task and protected by its project.
- Membership removal must revoke future access to the project discussion according to the approved retention policy.
- Read-only clients participate only if explicitly enabled.
- Do not create a custom WebSocket/chat backend if native Discuss provides the required behavior.

## Security focus

Test access to:
- Channel records
- Messages
- Attachments
- Notifications
- Mention/autocomplete user lists
- Message search and history
- Any custom controller or RPC endpoint

A hidden chat menu is not sufficient. The underlying channel and message access must be protected.

## Expected deliverables

- Approved messaging architecture note.
- Project-to-channel relationship if using Discuss.
- Secure project discussion entry point.
- Task chatter integration.
- Security tests for members, non-members and removed members.

## Acceptance checks

- Active project members can communicate.
- Non-members cannot read messages or attachments.
- Users cannot join a channel by guessing its identifier.
- Task discussions cannot leak data from inaccessible projects.
- Native notifications and real-time behavior work as expected.
