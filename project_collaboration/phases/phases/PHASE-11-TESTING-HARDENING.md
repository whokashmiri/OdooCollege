# Phase 11 — Testing, Security Hardening and Release Readiness

## Objective

Prove that the module is correct, secure and maintainable before treating it as a usable business application.

## Automated tests

Create Odoo tests for:

### Multi-company
- Platform Owner can administer multiple companies.
- Company A user cannot access Company B's records without assignment.
- A user allowed in multiple companies sees only projects they are assigned to.
- Company consistency is enforced on projects, tasks and memberships.

### Membership
- Active member can access the project.
- Same-company non-member cannot access the project.
- Suspended/removed member loses access.
- Duplicate membership is prevented.
- Company Administrator without membership cannot read project contents.
- Manager permissions apply only to assigned projects.

### Tasks
- Assignees must be active project members.
- Invalid start/end dates are rejected.
- Cross-project and cross-company relationships are rejected.
- Completion timestamp and reopening behavior are correct.
- Subtask cycles are rejected.
- Parent progress follows the approved formula.

### Communication
- Members can read and post to project discussions.
- Non-members cannot read messages or attachments.
- Removed members cannot continue accessing private discussions.
- Task chatter follows project security.

### Access paths
Test beyond the UI:
- ORM `search`, `read`, `create`, `write`, `unlink`
- `search_read` and relational field access
- `name_search` and dropdown/autocomplete
- Direct record IDs
- RPC-accessible methods
- Exports and attachments
- Notifications and message search
- Custom controllers, if any

## Security review

- Review all ACLs and record rules.
- Verify global versus group rule composition.
- Search for unnecessary `sudo()`.
- Validate public methods and sensitive state transitions.
- Check company consistency and membership validation on create/write.
- Check whether archived or removed records leak through related models.

## Release checklist

- Module installs and upgrades cleanly.
- No errors in Odoo logs during normal workflows.
- Automated tests pass.
- Security tests pass with non-superuser accounts.
- No changes were made to `college_erp`.
- README and module documentation describe setup, roles, permissions and known limitations.
- A test dataset and repeatable test scenarios are available.

## Acceptance criteria

Do not call the project complete until all critical security scenarios pass. A working interface with failed record-rule tests is not release-ready.
