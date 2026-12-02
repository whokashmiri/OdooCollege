# Project Collaboration — Odoo 19

A multi-company project management and collaboration application for Odoo 19 Community Edition.

## Core access principle

**A user can access a project only when they are an active member of that project.** Company membership alone does not grant access to project content.

Exceptions:
- The application's Platform Owner role has global application access.
- A separately authorized and audited administrative operation may be used for support or governance. It must not silently grant ordinary project browsing access.

Company administrators can manage company-level configuration and create/manage project records, but they do not automatically gain access to project contents. To work inside a project, they must also be assigned to it.

## Product hierarchy

Platform Owner → Companies → Projects → Project Members → Tasks → Subtasks

Each project also has its own collaboration space, activities and documents.

## Development environment

The Odoo 19 development environment and required tools are already installed and configured. **Do not add installation steps** for Odoo, Python, PostgreSQL, Git, Docker, editors or other development tools.

Keep the existing `college_erp` module unchanged. Build this application as a separate module named `project_collaboration` under the existing custom-addons directory.

## How to use these phase guides

Complete the phase READMEs in order. Each phase guide defines:
- Objective and scope
- Odoo concepts to learn
- Expected files
- Implementation requirements
- Acceptance checks

Work incrementally. Do not start a later phase until the current phase passes its checks. Inspect the actual Odoo 19 source and installed modules before relying on an API or view syntax. Avoid copying examples from older Odoo versions without verification.

## Phase index

| Phase | Guide | Outcome |
|---|---|---|
| 00 | [Architecture and design](phases/PHASE-00-ARCHITECTURE.md) | Approved data model, roles, security and technical decisions |
| 01 | [Module foundation](phases/PHASE-01-MODULE-FOUNDATION.md) | Installable empty custom module |
| 02 | [Company and role foundation](phases/PHASE-02-COMPANY-AND-ROLES.md) | Company integration and application roles |
| 03 | [Projects](phases/PHASE-03-PROJECTS.md) | Project model and basic project screens |
| 04 | [Project membership and security](phases/PHASE-04-MEMBERSHIP-AND-SECURITY.md) | Membership-driven project access |
| 05 | [Tasks](phases/PHASE-05-TASKS.md) | Task model, assignment, scheduling and workflow |
| 06 | [Subtasks](phases/PHASE-06-SUBTASKS.md) | Hierarchical tasks and progress rules |
| 07 | [Views and navigation](phases/PHASE-07-VIEWS-AND-NAVIGATION.md) | Usable project/task interface |
| 08 | [Project collaboration and chat](phases/PHASE-08-COLLABORATION-CHAT.md) | Secure project discussions and task chatter |
| 09 | [Notifications and activities](phases/PHASE-09-NOTIFICATIONS-ACTIVITIES.md) | Assignment, deadline and activity notifications |
| 10 | [Dashboard and reporting](phases/PHASE-10-DASHBOARD-REPORTING.md) | Role-appropriate dashboards and analytics |
| 11 | [Testing and hardening](phases/PHASE-11-TESTING-HARDENING.md) | Security, regression and release readiness |

## Global development rules

1. Use Odoo 19-compatible APIs and XML view syntax.
2. Reuse native Odoo models and services where appropriate.
3. Do not recreate `res.company`, `res.users`, Discuss, mail messages or activities unnecessarily.
4. Enforce permissions on the server through ACLs, record rules and business logic. Hiding a menu or button is not security.
5. Project membership is required for ordinary project-content access.
6. Validate company consistency and project membership for relational fields and write operations.
7. Use `sudo()` only when necessary, with explicit authorization checks and narrowly scoped operations.
8. Do not manipulate Odoo business tables directly with SQL as a normal development technique.
9. Provide complete file contents when creating or modifying a file.
10. Explain each model, field, method, security rule and important design decision.
11. Give exact PowerShell validation/upgrade commands for the existing environment.
12. Stop after each phase and wait for the developer to test and share results.

## Definition of done

The product is not complete merely because screens render. It must also pass direct ORM/RPC access tests with ordinary users, including users from another company and users who are not project members.
