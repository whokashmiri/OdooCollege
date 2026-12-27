# Run at C:\Codebase\Odoo19. Read-only diagnostic; do not edit native files.
@'
import sys
module_name = "odoo.addons.project_collaboration.controllers.discussion_security"
module = sys.modules.get(module_name)
print("CONTROLLER_MODULE_LOADED:", bool(module))
if module:
    print("CONTROLLER_FILE:", module.__file__)
    print("THREAD_CONTROLLER:", hasattr(module, "ProjectThreadController"))
    print("CHANNEL_CONTROLLER:", hasattr(module, "ProjectChannelController"))
targets = {
    "/mail/thread/messages",
    "/mail/thread/recipients",
    "/mail/thread/recipients/get_suggested_recipients",
    "/mail/partner/from_email",
    "/discuss/channel/mark_as_read",
    "/discuss/channel/set_new_message_separator",
    "/discuss/channel/notify_typing",
}
try:
    route_map = env["ir.http"].routing_map()
    for rule in route_map.iter_rules():
        if rule.rule in targets:
            endpoint = rule.endpoint
            print("ROUTE:", rule.rule)
            print("  ENDPOINT:", repr(endpoint))
            print("  MODULE:", getattr(endpoint, "__module__", None))
            print("  QUALNAME:", getattr(endpoint, "__qualname__", None))
except Exception as exc:
    print("ROUTING_MAP_PROBE:", type(exc).__name__, str(exc))
    print("Inspect installed ir.http routing_map implementation if this probe is unavailable.")
'@ | .\venv\Scripts\python.exe .\odoo\odoo-bin shell -c .\config\odoo.conf -d odoo_pc_test --no-http --logfile=

Write-Host "=== Native helper implementations ==="
Get-ChildItem .\odoo\addons\mail\models -Recurse -Filter *.py |
    Select-String -Pattern 'def _mark_as_read\(|def _set_new_message_separator\(|def _notify_typing\(|def _message_get_suggested_recipients\(|def _partner_find_from_emails_single\(' -Context 3,45
Write-Host "=== Public invitation-route source ==="
Get-ChildItem .\odoo\addons\mail\controllers -Recurse -Filter *.py |
    Select-String -Pattern 'invitation_token|invitation_url|/chat/|_get_or_create_guest' -Context 5,30
