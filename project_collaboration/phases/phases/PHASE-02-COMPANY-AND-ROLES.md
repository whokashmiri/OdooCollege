# Phase 02 — Company and Application Roles

## Objective

Connect the application to Odoo's existing company and user models, then define application-specific security groups.

## Scope

- Reuse `res.company` and `res.users`.
- Add company-level fields only when the business requirements genuinely need them.
- Define Platform Owner, Company Administrator, Project Manager, Project Member and Read-only Client groups.
- Define group implications carefully.
- Establish company administrator assignment without granting automatic project-content access.

## Design requirements

- Do not create a replacement company model.
- Do not assume that `res.users.company_ids` means project membership.
- A user's allowed companies only determine which companies they may operate in; they do not grant access to projects.
- Platform Owner is an application role, not a synonym for Odoo's technical superuser.
- Decide how Platform Owner membership is assigned and protected.
- A company administrator may manage company configuration and create projects, but must be separately added as a project member to read project contents.

## Expected files

- `models/res_company.py` only if company extension is required.
- `models/__init__.py`
- `security/project_security.xml`
- `security/ir.model.access.csv` when custom models exist.
- Any minimal views needed to administer role assignments.

## Security requirements

- Groups must not accidentally imply broad Odoo administrator rights.
- Do not grant global read access to project models to Company Administrators.
- Keep global Platform Owner access separate from ordinary company/project access.
- Verify group membership and company assignment behavior in Odoo 19.

## Acceptance checks

- Application groups appear in Odoo.
- Users can be assigned to the intended groups.
- Company administrators can manage only their permitted company-level records.
- Being a company user or administrator does not expose project records.
- No user receives Platform Owner access accidentally.
