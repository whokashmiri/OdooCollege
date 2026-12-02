# Phase 10 — Dashboard and Reporting

## Objective

Provide useful summaries at platform, company, project and individual levels without leaking records.

## Dashboard content

### Platform Owner
- Company count
- Project totals by company
- Global project status summary
- Aggregate task statistics

### Company Administrator
- Company-level project administration metrics permitted by policy
- Project metadata summaries
- No access to private project contents unless assigned

### Project Manager
- Assigned project progress
- Tasks by state and priority
- Overdue tasks
- Team workload
- Upcoming deadlines

### Project Member
- My assigned tasks
- My overdue tasks
- Upcoming deadlines
- My assigned projects

### Read-only Client
- Only explicitly shared project progress and permitted summary data

## Technical requirements

- Every report must respect the same record rules as the underlying records.
- Avoid broad `sudo()` queries that expose cross-project information.
- Use efficient ORM queries and stored computed fields only when justified.
- Define the progress calculation clearly and consistently.
- Validate aggregate results with users who have different memberships.

## Acceptance checks

- Dashboard totals match accessible records.
- Non-members cannot infer confidential project/task details from counts or charts.
- Company-level reporting does not silently expose project contents.
- Performance is acceptable with representative data volumes.
