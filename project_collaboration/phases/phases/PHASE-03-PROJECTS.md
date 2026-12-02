# Phase 03 — Project Model

## Objective

Implement the project entity and its basic lifecycle.

## Suggested model

`project.workspace`

## Suggested fields

- `name`: required project name
- `code`: unique project reference, generated through an Odoo sequence if approved
- `description`: project description
- `company_id`: required `res.company`
- `manager_id`: project manager, linked to `res.users`
- `member_ids`: membership relation (prefer the membership model rather than a bare many-to-many)
- `start_date`
- `planned_end_date`
- `actual_end_date`
- `state`: draft, planning, active, on hold, completed, cancelled, archived
- `priority`
- `tag_ids` if tags are included in the approved design
- `task_ids`
- `progress`
- `active`
- audit fields provided by Odoo where suitable

## Business rules

- Every project belongs to exactly one company.
- Project manager must be eligible for the project's company and must have active project membership before accessing project contents.
- Validate planned end date against start date.
- Project code must be unique within the agreed scope (global or per-company; decide in Phase 00).
- Project progress will be based on task data once tasks exist. Do not introduce a manually editable progress value that conflicts with computed progress.
- Company administrators can create/manage project metadata according to policy, but cannot read project contents unless assigned.

## Views

Start with the minimum required:
- Project list view
- Project form view
- Search view
- Action and menu

Use Odoo 19-supported view syntax. Verify list view root tags and action view modes against the current source/version.

## Expected files

- `models/project_workspace.py`
- `models/__init__.py`
- `views/project_views.xml`
- `views/project_menus.xml`
- security files as required

## Acceptance checks

- Authorized creator can create a project in an allowed company.
- Project has exactly one company.
- Cross-company inconsistencies are rejected.
- A non-member cannot read project contents.
- A project record is not exposed merely because the user belongs to its company.
- Project lifecycle transitions behave as designed.
