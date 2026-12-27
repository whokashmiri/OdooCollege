# Run from C:\Codebase\Odoo19. Read-only; no database or source changes.
$root = ".\odoo\addons\mail"
Write-Host "=== Native mail.guest (full source) ==="
Get-ChildItem "$root\models" -Recurse -Filter mail_guest.py |
    ForEach-Object {
        Write-Host $_.FullName
        Get-Content $_.FullName
    }

Write-Host "=== Guest cookie and invitation route / helper source ==="
Get-ChildItem "$root\controllers", "$root\models", "$root\tools" -Recurse -Filter *.py |
    Select-String -Pattern 'invitation_token|invitation_url|/chat/|def add_guest_to_context|_get_guest_from_token|_format_cookie|_cookie_name' -Context 5,24

Write-Host "=== Native HTTP guest fixture and token handling ==="
Get-ChildItem "$root\tests" -Recurse -Filter *.py |
    Select-String -Pattern '_format_cookie|_cookie_name|def _authenticate|def authenticate|guest_token|invitation_url' -Context 3,14

Write-Host "=== Native reaction model ==="
Get-ChildItem "$root\models" -Recurse -Filter mail_message_reaction.py |
    ForEach-Object {
        Write-Host $_.FullName
        Get-Content $_.FullName
    }
