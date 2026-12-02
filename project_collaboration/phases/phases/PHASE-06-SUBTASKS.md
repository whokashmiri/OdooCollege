# Phase 06 — Subtasks and Task Hierarchy

## Objective

Add nested task support using a self-referential relationship on the task model.

## Data design

Use a parent-child relation on `project.task.item`, typically:
- `parent_task_id`: Many2one to the same task model
- `child_task_ids`: inverse One2many

Do not create a different model for each nesting level.

## Rules to define and implement

- Parent and child must belong to the same project and company.
- A task cannot be its own parent.
- Prevent indirect circular relationships (A → B → C → A).
- Define a maximum hierarchy depth or explicitly support unrestricted depth with safe traversal.
- Decide whether parent tasks can be completed while children remain open.
- Do not automatically complete children when a parent is completed.
- Define whether parent progress is computed from direct children, all descendants, or a weighted task/subtask combination.
- Handle tasks with no subtasks consistently.
- Define whether a child can have a different assignee and deadline from its parent.

## Interface

Provide a way to view child tasks from the parent task form and navigate back to the parent. Avoid deeply nested forms that become difficult to use.

## Acceptance checks

- Multiple levels of subtasks work.
- Circular relationships are rejected.
- Cross-project and cross-company parent links are rejected.
- Parent progress follows the approved formula.
- Parent/child completion behavior follows the approved policy.
- Security is inherited from the same project membership rule.
