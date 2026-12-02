# Phase 01 — Module Foundation

## Objective

Create a clean, separate, installable Odoo 19 custom module named `project_collaboration`.

## Scope

- Create the module directory under the existing custom-addons directory.
- Create the manifest and Python package initializers.
- Add only verified, necessary dependencies.
- Add a minimal root menu or installation verification artifact only if needed.
- Do not implement business models yet.

## Expected structure

```text
project_collaboration/
├── __init__.py
├── __manifest__.py
├── models/
│   └── __init__.py
├── security/
├── views/
├── data/
└── tests/
```

Create additional directories only when the first relevant phase needs them.

## Requirements

- Technical module name: `project_collaboration`.
- Use a valid Odoo 19 manifest.
- Keep the module independent from `college_erp`.
- Do not add speculative dependencies. Check the existing Odoo 19 addon manifests for the modules/features that will actually be used.
- Ensure every XML/CSV file listed in the manifest exists.
- Do not add installation instructions for the development tools.

## Learning topics

- Odoo addon discovery
- Python package imports
- `__manifest__.py`
- Module dependencies
- Install versus upgrade

## Acceptance checks

1. Odoo detects the module in Apps.
2. The module installs without traceback.
3. The module can be upgraded without errors.
4. Existing `college_erp` remains unchanged and operational.
5. The module has no unnecessary dependency on Sales, Accounting or unrelated applications.

## Stop condition

Do not add project models until the empty module installs and upgrades successfully.
