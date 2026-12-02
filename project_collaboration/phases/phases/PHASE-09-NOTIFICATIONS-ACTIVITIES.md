# Phase 09 — Notifications and Activities

## Objective

Notify users about relevant project and task events without overwhelming them.

## Events

- Project membership invitation, activation, suspension or removal
- Task assignment and reassignment
- Task status changes
- Upcoming deadlines
- Overdue tasks
- Task completion
- Project announcements
- Mentions and replies
- New project discussion messages

## Activities

Use Odoo activities where appropriate for:
- Review task
- Follow up
- Attend project meeting
- Complete assigned work

## Design rules

- Notify only users who are authorized to know about the record.
- Do not notify every user in a company about a private project.
- Respect project membership and notification preferences.
- Avoid duplicate or excessive notifications.
- Scheduled deadline notifications must be idempotent.
- Re-check access when delivering or opening a notification.
- Do not expose private task names or message snippets in unauthorized notifications.

## Expected files

- Model methods/hooks for business events
- Activity configuration/data if required
- Scheduled action/cron only if justified
- Tests for notification recipients and duplicate prevention

## Acceptance checks

- Correct recipients receive notifications.
- Non-members receive no private project information.
- Deadline reminders do not duplicate unexpectedly.
- Activities link to records users are allowed to access.
