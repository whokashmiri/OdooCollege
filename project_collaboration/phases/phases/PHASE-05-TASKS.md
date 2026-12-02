# Phase 05 — Task Management

## Objective

Implement tasks linked to projects, with scheduling, assignment, priority and workflow.

## Suggested model

`project.task.item`

## Suggested fields

### Identity and relationship
- `name`
- `reference`
- `description`
- `company_id`
- `project_id`
- `parent_task_id` (introduced here or in Phase 06)
- `assigned_user_ids`
- `created_by`

### Scheduling
- `planned_start`
- `planned_end`
- `actual_start`
- `actual_end`
- `deadline`
- `estimated_hours`
- `actual_hours`

Use appropriate Odoo date/datetime fields. Define timezone expectations and avoid comparing naive timestamps incorrectly.

### Classification
- `priority`: low, normal, high, urgent, critical
- `state`: new, to_do, in_progress, in_review, blocked, completed, cancelled
- `tag_ids`
- `progress`

## Business rules

- Every task belongs to exactly one project.
- Task company must match project company.
- Every assignee must be an active member of the project.
- Planned end must not precede planned start.
- Completion records an actual completion timestamp.
- Reopening a task must follow an explicit rule for the completion timestamp.
- Overdue state should be derived from deadline and completion state; avoid storing a value that becomes stale without scheduled recomputation.
- Define which fields members can edit versus managers.
- Project access is required before any task can be read or modified.

## Workflow

Implement valid transitions and decide which roles can perform them. Do not let a UI selection alone enforce workflow permissions.

## Expected files

- `models/project_task_item.py`
- `models/project_task_stage.py` if configurable stages are approved
- `views/task_views.xml`
- task security rules and ACLs
- tests for validation and transitions

## Acceptance checks

- Member can see tasks only through an assigned project.
- Assignees are active project members.
- Invalid date ranges are rejected.
- Cross-company task/project combinations are rejected.
- Completion timestamps are set consistently.
- Unauthorized users cannot create, assign, edit or delete tasks.
