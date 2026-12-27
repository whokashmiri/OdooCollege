Set-Location $PSScriptRoot

$Root = Get-Location

$MailRoot = Join-Path $Root "odoo\addons\mail"

$CustomRoot = Join-Path `
    $Root `
    "custom-addons\project_collaboration"

$Report = Join-Path `
    $Root `
    "logs\phase08-task-activity-source.txt"

New-Item `
    -ItemType Directory `
    -Path (Split-Path $Report) `
    -Force | Out-Null

Set-Content `
    -Path $Report `
    -Value "PHASE 08 - NATIVE TASK ACTIVITY SOURCE AUDIT" `
    -Encoding UTF8

function Add-Section {
    param([string]$Title)

    Add-Content -Path $Report -Value @"

============================================================
$Title
============================================================

"@
}

function Add-Source {
    param([string]$Path)

    Add-Section "FILE: $Path"

    if (Test-Path $Path -PathType Leaf) {

        Get-Content $Path |
            Out-File `
                -FilePath $Report `
                -Append `
                -Encoding UTF8

    } else {

        Add-Content `
            -Path $Report `
            -Value "FILE NOT FOUND"
    }
}

# -----------------------------------------------------
# 1. Native activity models.
# -----------------------------------------------------

Add-Source "$MailRoot\models\mail_activity.py"

Add-Source "$MailRoot\models\mail_activity_mixin.py"

Add-Source "$MailRoot\models\mail_activity_type.py"

# -----------------------------------------------------
# 2. Native activity scheduling wizards.
# -----------------------------------------------------

Add-Section "NATIVE ACTIVITY WIZARDS"

Get-ChildItem `
    "$MailRoot\wizard" `
    -Recurse `
    -File `
    -Filter "*activity*.py" |
    ForEach-Object {

        Add-Source $_.FullName
    }

# -----------------------------------------------------
# 3. Native security rules.
# -----------------------------------------------------

Add-Source "$MailRoot\security\mail_security.xml"

Add-Section "NATIVE ACTIVITY ACCESS RIGHTS"

Select-String `
    -Path "$MailRoot\security\ir.model.access.csv" `
    -Pattern "activity" |
    Out-File `
        -FilePath $Report `
        -Append `
        -Encoding UTF8

# -----------------------------------------------------
# 4. Native controller references.
# -----------------------------------------------------

Add-Section "ACTIVITY CONTROLLER REFERENCES"

Get-ChildItem `
    "$MailRoot\controllers" `
    -Recurse `
    -File `
    -Filter "*.py" |
    Select-String `
        -Pattern "mail\.activity|activity_schedule|activity_feedback|activity_ids|/mail/activity" `
        -Context 5,12 |
    Out-File `
        -FilePath $Report `
        -Append `
        -Encoding UTF8

# -----------------------------------------------------
# 5. Native activity UI files.
# -----------------------------------------------------

Add-Section "NATIVE ACTIVITY FRONTEND FILES"

Get-ChildItem `
    "$MailRoot\static\src" `
    -Recurse `
    -File |
    Where-Object {
        $_.FullName -match "activity"
    } |
    Select-Object -ExpandProperty FullName |
    Out-File `
        -FilePath $Report `
        -Append `
        -Encoding UTF8

# -----------------------------------------------------
# 6. Existing custom activity restrictions.
# -----------------------------------------------------

Add-Section "CUSTOM MODEL ACTIVITY REFERENCES"

Get-ChildItem `
    "$CustomRoot\models" `
    -Recurse `
    -File `
    -Filter "*.py" |
    Select-String `
        -Pattern "mail\.activity|activity_ids|activity_schedule|activity_feedback|_pc_is_task_activity_target|_pc_require_task_communication_access|_revoke_invalid_memberships" `
        -Context 4,12 |
    Out-File `
        -FilePath $Report `
        -Append `
        -Encoding UTF8

Add-Source "$CustomRoot\models\__init__.py"

# -----------------------------------------------------
# 7. Existing custom activity tests.
# -----------------------------------------------------

Add-Section "EXISTING ACTIVITY SECURITY TESTS"

Get-ChildItem `
    "$CustomRoot\tests" `
    -Recurse `
    -File `
    -Filter "*.py" |
    Select-String `
        -Pattern "def test_.*activity|mail\.activity" `
        -Context 3,12 |
    Out-File `
        -FilePath $Report `
        -Append `
        -Encoding UTF8

Add-Section "SOURCE AUDIT COMPLETED"

Write-Host ""
Write-Host "============================================================"
Write-Host "TASK ACTIVITY SOURCE AUDIT COMPLETED"
Write-Host "============================================================"
Write-Host "Report: $Report"
Write-Host ""

exit 0