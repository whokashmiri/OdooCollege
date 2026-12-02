# Phase 00 — Architecture and Design

## Objective

Finalize the system design before writing application models. Resolve the relationships, roles, security boundaries and reuse of native Odoo features.

## Non-negotiable access rule

An ordinary user sees a project only if they have an active membership in that project. Company membership does not imply project access.

- Platform Owner: global application access.
- Company Administrator: company-level administration; no automatic access to project contents.
- Project Manager: project access through active membership and manager role.
- Project Member: project access through active membership.
- Read-only Client: active project membership with a restricted role and explicitly limited information.

If a company administrator needs to inspect or work on a project, assign that administrator to the project. Any exceptional support access must be explicit, limited and audited.

## Design work required

1. Draw an ER diagram for companies, users, projects, memberships, tasks, stages and communication.
2. Define ownership and company consistency for every model.
3. Define project membership lifecycle: invited, active, suspended, removed.
4. Define what happens to a user's access and historical messages when membership ends.
5. Define task assignment rules: every assignee must be an active member of the task's project.
6. Define parent/subtask rules, including maximum depth and progress calculation.
7. Decide whether project chat uses native `discuss.channel` and native mail messages.
8. Decide which project fields are visible to a read-only client.
9. Define whether archived projects remain readable to former members. Default: no, unless a separate archive-access policy is explicitly approved.
10. Define audit requirements for membership changes and exceptional access.

## Proposed models

Reuse:
- `res.company`
- `res.users`
- `mail.thread` / `mail.activity.mixin` where suitable
- Native Discuss/channel/message models if verified suitable for Odoo 19

Custom models (final names can be refined before Phase 01):
- `project.workspace`
- `project.workspace.member`
- `project.task.item`
- `project.task.stage`

Do not create a custom company or user model.

## Role and permission matrix

| Capability | Platform Owner | Company Admin | Project Manager | Project Member | Read-only Client |
|---|---:|---:|---:|---:|---:|
| Manage companies | Yes | No | No | No | No |
| Manage company settings | Yes | Own company | No | No | No |
| Create projects | Yes | Own company | If authorized | No | No |
| Read project contents | All | Assigned projects only | Assigned projects | Assigned projects | Assigned projects, restricted |
| Manage project members | Yes | Company-level assignment authority | Assigned projects | No | No |
| Create/manage tasks | Yes | Assigned projects, if authorized | Assigned projects | Own/allowed tasks | No |
| Use project chat | All | Assigned projects | Assigned projects | Assigned projects | Only if enabled |
| Global configuration | Yes | No | No | No | No |

This matrix is a starting policy. Any changes must be recorded and reflected in automated tests.

## Security design decisions

- ACLs grant model-level operations to application groups.
- Record rules restrict project records to active project members, with a separate global rule for Platform Owner.
- Task rules derive access through the task's project membership.
- Related records (messages, attachments, activities, documents) must not leak project information.
- Company consistency is enforced independently of membership.
- Avoid relying only on `company_id in company_ids`; that would expose projects to every user in an allowed company.
- Verify rule composition and group implications in Odoo 19 before implementation.

## Deliverables

- ER diagram (Mermaid or equivalent).
- Final model/field table.
- Approved role-permission matrix.
- Membership lifecycle definition.
- Security rule design.
- Native Odoo feature reuse analysis.
- Final phase plan.

## Acceptance criteria

- No unresolved question about who can read a project.
- The company administrator rule matches the project-assignment-only policy.
- All project-related resources have an identified security strategy.
- The design is approved before Phase 01 begins.
