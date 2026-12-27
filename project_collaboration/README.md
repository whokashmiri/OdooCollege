# Project Collaboration

Secure multi-company project management and collaboration
for Odoo 19 Community Edition.

## Overview

Project Collaboration provides project administration,
membership-based authorization, hierarchical task management,
private project discussions, task chatter, activities,
notifications and role-based dashboards.

## Requirements

- Odoo 19 Community Edition
- PostgreSQL
- Python environment compatible with Odoo 19
- Odoo base, web and mail addons
- Supported web browser

## Installation

1. Place project_collaboration in a configured addons directory.
2. Start Odoo.
3. Update the Apps list.
4. Search for Project Collaboration.
5. Install the module.
6. Configure the application roles.
7. Enable collaboration for the required companies.
8. Assign authorized company administrators.

## Configuration

The application supports multiple companies.

Each company can independently enable or disable project
collaboration and configure the maximum task hierarchy depth.

Company access alone does not grant ordinary users access
to private projects.

## Application Roles

### Platform Owner

Provides authorized platform-level administration,
project registration and global reporting.

Platform Owner privileges do not automatically grant
participation in private project discussions.

### Company Administrator

Administers project registrations and membership management
where permitted by the application policy.

Company administrators do not receive unrestricted access
to private project contents.

### Project Manager

Manages projects within authorized project memberships,
including tasks, assignments, membership operations,
project progress and client progress publication.

### Project Member

Participates in authorized projects, communicates with
project participants and updates permitted assigned tasks.

### Read-only Client

Receives explicitly published project progress summaries.

Client membership does not automatically provide access
to private task records or project communication.

## Project Membership

Membership states:

- Invited
- Active
- Suspended
- Removed

Only eligible active project participants receive
ordinary project collaboration access.

Suspension or removal revokes future access.

Previously delivered information cannot necessarily
be erased from a recipient's memory or local copies.

## Task Management

The application supports:

- Task assignment
- Task priorities
- Workflow transitions
- Planned dates and deadlines
- Overdue task tracking
- Subtasks
- Task hierarchy validation
- Progress reporting
- Assignment history

Task workflow states:

- New
- To Do
- In Progress
- In Review
- Blocked
- Completed
- Cancelled

## Progress Calculation

Project progress is the arithmetic mean of eligible
non-cancelled leaf-task progress values.

Completed leaf tasks contribute 100 percent.

Other eligible leaf tasks contribute their manual progress.

Cancelled leaf tasks are excluded.

Parent tasks aggregate their eligible descendant leaf tasks
without counting the parent as an additional leaf.

A project without eligible leaf tasks reports zero progress.

## Collaboration

The application reuses Odoo's native mail and Discuss
infrastructure with additional project authorization.

Supported functionality includes:

- Private project discussion channels
- Task-specific chatter
- Authorized task replies
- Controlled task attachments
- Authorized task mentions
- Native task activities
- Membership-based access revocation

Unsupported native messaging operations are intentionally
restricted where they cannot satisfy project security policy.

## Notifications

Notifications are authorized against the applicable project,
task and recipient permissions.

The notification center supports unread notifications,
notification preferences and authorized record navigation.

Scheduled reminders are designed to prevent duplicate
notifications for the same reminder event.

## Dashboards

Dashboard scopes include:

- Platform administration
- Company administration
- Managed projects
- Personal projects and tasks
- Explicitly published client progress

Private reporting data is restricted by the approved
role and membership authorization boundaries.

## Security Architecture

Security is enforced through multiple layers:

- Model access control lists
- Global record rules
- Group-specific record rules
- Company authorization
- Project membership validation
- Protected business methods
- Native messaging authorization
- Attachment authorization
- HTTP and RPC security
- Notification recipient validation
- Reporting authorization
- Transaction-level security guards

Menu visibility is not treated as an authorization boundary.

## Testing

Run automated regression tests in a dedicated test database.

Do not run destructive test operations against production data.

The release acceptance process includes:

- Multi-company isolation
- Project membership security
- Task workflow validation
- Message authorization
- Attachment authorization
- Notification privacy
- Dashboard privacy
- Browser security
- Direct ORM and RPC authorization
- Concurrent membership and authorization operations
- Clean installation and module upgrades

## Deployment

Before deployment:

1. Complete all mandatory release acceptance checks.
2. Back up the target database and filestore.
3. Confirm the Odoo and addon versions.
4. Verify installation in a separate environment.
5. Review security configuration.
6. Validate production user assignments.
7. Confirm a recovery procedure.

## Known Limitations

- Client dashboards use explicitly published progress snapshots.
- Native messaging features are restricted by project policy.
- Previously downloaded information cannot be remotely erased.
- Security acceptance applies to the tested Odoo revision
  and application configuration.
- Internet-facing deployment requires additional infrastructure
  security configuration and HTTPS.

## License

LGPL-3
