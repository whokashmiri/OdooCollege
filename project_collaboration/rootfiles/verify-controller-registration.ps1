Set-Location C:\Codebase\Odoo19
$ErrorActionPreference = "Stop"

$root = (Resolve-Path ".\custom-addons\project_collaboration").Path
Write-Host "=== Actual addon package and controller files ==="
Get-ChildItem -LiteralPath $root -Force | Select-Object Name, FullName
Get-ChildItem -LiteralPath "$root\controllers" -Force | Select-Object Name, FullName
Write-Host "=== Root initializer ==="
Get-Content -LiteralPath "$root\__init__.py"
Write-Host "=== Controller initializer ==="
Get-Content -LiteralPath "$root\controllers\__init__.py"

@'
import sys

prefix = "odoo.addons.project_collaboration"
expected = prefix + ".controllers.discussion_security"
print("=== Loaded modules (no manual import) ===")
for name in (prefix, prefix + ".controllers", expected):
    module = sys.modules.get(name)
    print("MODULE:", name, "LOADED:", module is not None,
          "FILE:", getattr(module, "__file__", None))

targets = {
    "/mail/thread/messages",
    "/mail/thread/recipients",
    "/mail/thread/recipients/get_suggested_recipients",
    "/mail/partner/from_email",
    "/mail/thread/subscribe",
    "/mail/thread/unsubscribe",
    "/discuss/channel/mark_as_read",
    "/discuss/channel/set_new_message_separator",
    "/discuss/channel/notify_typing",
    "/discuss/channel/<int:channel_id>",
    "/chat/<int:channel_id>/<string:invitation_token>",
    "/chat/<string:create_token>",
    "/chat/<string:create_token>/<string:channel_name>",
    "/meet/<string:create_token>",
    "/meet/<string:create_token>/<string:channel_name>",
}
matches = {path: [] for path in targets}
for rule in env["ir.http"].routing_map().iter_rules():
    if rule.rule in matches:
        matches[rule.rule].append(rule.endpoint)
print("=== Route dispatch ===")
ok = expected in sys.modules
for path in sorted(targets):
    endpoints = matches[path]
    passed = bool(endpoints) and all(
        getattr(endpoint, "__module__", None) == expected
        for endpoint in endpoints
    )
    print("PASS" if passed else "FAIL", path,
          [getattr(endpoint, "__module__", None) for endpoint in endpoints])
    ok = ok and passed
print("CONTROLLER_REGISTRATION_OK:", ok)
if not ok:
    raise SystemExit(1)
'@ | .\venv\Scripts\python.exe .\odoo\odoo-bin shell `
    -c .\config\odoo.conf `
    -d odoo_pc_test `
    --no-http `
    --logfile=

exit $LASTEXITCODE
