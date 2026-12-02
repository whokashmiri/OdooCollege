# Phase 04 — Project Membership and Access Security

## Objective

Implement the central access-control mechanism: only active project members can access a project's contents.

## Suggested model

`project.workspace.member`

## Suggested fields

- `project_id`
- `user_id`
- `company_id` (related or validated against the project)
- `role`: manager, member, read_only_client
- `state`: invited, active, suspended, removed
- `invited_by`
- `invited_at`
- `joined_at`
- `removed_at`

## Core rules

1. A user can have multiple project memberships.
2. A project can have multiple members.
3. A user/project pair must not have duplicate active memberships.
4. Membership company must match project company.
5. Only authorized actors can create, activate, suspend or remove memberships.
6. Project Manager must be a member with the manager role.
7. A user loses ordinary project access when membership becomes inactive.
8. Removing membership must not delete historical business records or messages.
9. A user's company membership alone never grants project access.

## Record rules

Implement and test rules for:
- Project records: active project membership, plus Platform Owner exception.
- Membership records: membership visibility and management policy.
- Related records: access through their parent project.
- Company boundaries: ensure company consistency without replacing membership checks.

Be especially careful with Odoo record-rule composition: group rules can combine differently from global rules. Verify the behavior in Odoo 19 and test with real non-superuser accounts.

## Sensitive operations

Review `create`, `write`, `unlink`, `search`, `search_read`, relational field access and `name_search` behavior. Validate membership changes in Python methods/constraints where record rules alone are insufficient.

Avoid broad `sudo()` calls. If a controlled elevated operation is necessary, first validate the caller's authorization and restrict the records/fields affected.

## Expected files

- `models/project_workspace_member.py`
- `security/project_record_rules.xml`
- `security/ir.model.access.csv`
- relevant project/member views
- automated security tests

## Acceptance tests

- Assigned active member can access the project.
- Unassigned user in the same company cannot access it.
- User from another company cannot access it.
- Suspended/removed member loses access.
- Project Manager has only manager permissions on assigned projects.
- Company Administrator without project membership cannot read project content.
- Platform Owner can access all projects through the application role.
- Direct record IDs and ORM/RPC operations do not bypass the policy.
