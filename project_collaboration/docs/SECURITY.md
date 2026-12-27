# Project Collaboration Security Architecture

## Fundamental Authorization Rule

Ordinary project participants must have eligible active
project membership to access private project content.

Company membership alone is insufficient.

Explicit platform administration privileges are governed
by the applicable platform security policy.

## Access Control

Access control lists define model-level permissions.

Global record rules define mandatory authorization
boundaries that applicable group rules cannot bypass.

Business methods enforce sensitive lifecycle operations.

## Privileged Operations

Elevated ORM access must be limited to necessary internal
operations, including:

- System-managed project registration
- Membership eligibility evaluation
- Discussion membership synchronization
- Controlled notification generation
- Explicit client progress publication
- Audit record generation

Privileged operations must not return unauthorized
private information to an external caller.

## Messaging Security

Project discussions require active eligible membership.

Native guest access and unsupported invitation paths
must not bypass project authorization.

Message history, related notifications and protected
attachments must respect the communication boundary.

Membership removal revokes future server-side access.

## Reporting Security

Operational dashboards must respect the authorized
record scope of the requesting user.

Administrative aggregates must follow the approved
administration policy.

Client dashboards may expose only explicitly
published summaries.

## Concurrency

Sensitive membership and project operations use
the application's security guard where required.

Security verification must cover concurrent
membership revocation and protected operations.

## Security Testing

Every critical access boundary must be tested with
ordinary non-superuser accounts.

Tests must cover direct record identifiers, ORM,
RPC, HTTP, relational access and browser workflows.

## Release Policy

A release must not be approved while any critical
authorization test or mandatory security audit fails.
