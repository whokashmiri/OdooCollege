# Phase 07 — Views and Navigation

## Objective

Deliver a consistent Odoo interface for projects, memberships, tasks and subtasks.

## Views

### Projects
- List
- Form
- Kanban
- Search and filters

### Tasks
- List
- Form
- Kanban
- Search and filters
- Calendar, if the selected Odoo 19 view support and field design make it appropriate
- Parent/subtask navigation

### Navigation
- My Projects
- My Tasks
- Projects I Manage
- Overdue Tasks
- Tasks Due Soon

These actions and filters must respect server-side security. A domain in an action is a usability filter, not an authorization mechanism.

## UI requirements

- Show only actions the current role may perform.
- Show project members and roles clearly.
- Show task priority, state and deadline.
- Make overdue items easy to identify.
- Avoid exposing confidential fields to read-only clients.
- Use Odoo 19-supported XML attributes and view types.
- Do not rely on deprecated `tree` syntax without verifying current Odoo 19 conventions.

## Expected files

- `views/project_views.xml`
- `views/project_member_views.xml`
- `views/task_views.xml`
- `views/project_menus.xml`
- optional search/action XML files

## Acceptance checks

- Each role sees the appropriate menus and actions.
- Unassigned users cannot discover projects through search or relational selectors.
- Form/list/kanban navigation works.
- Direct URLs remain protected by record rules.
- Views load without XML or registry errors.
