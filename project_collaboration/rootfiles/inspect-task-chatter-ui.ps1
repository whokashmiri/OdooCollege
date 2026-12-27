$ErrorActionPreference = "Stop"

$OutputFile = ".\logs\phase08-task-chatter-ui-source.txt"

New-Item `
    -ItemType Directory `
    -Path ".\logs" `
    -Force | Out-Null

"PHASE 08 - NATIVE TASK CHATTER UI AUDIT" |
    Set-Content $OutputFile -Encoding UTF8

function Add-SourceFile {

    param(
        [string]$FilePath
    )

    if (Test-Path $FilePath -PathType Leaf) {

        Add-Content $OutputFile `
            "`n============================================================"

        Add-Content $OutputFile "FILE: $FilePath"

        Add-Content $OutputFile `
            "============================================================"

        Get-Content $FilePath -Encoding UTF8 |
            Add-Content $OutputFile

    }
}

$CustomRoot = ".\custom-addons\project_collaboration"

$CustomFiles = @(
    "$CustomRoot\__manifest__.py",
    "$CustomRoot\models\__init__.py",
    "$CustomRoot\models\communication_security.py",
    "$CustomRoot\models\task_communication_security.py",
    "$CustomRoot\models\task_chatter_foundation.py",
    "$CustomRoot\models\task_message_delivery_gate.py",
    "$CustomRoot\controllers\discussion_security.py",
    "$CustomRoot\views\task_views.xml",
    "$CustomRoot\tests\test_task_chatter_http.py",
    "$CustomRoot\tests\test_task_message_posting.py"
)

foreach ($File in $CustomFiles) {

    Add-SourceFile $File

}

$MailRoot = ".\odoo\addons\mail"

$ControllerPattern = (
    'mail/data|' +
    'mail/thread|' +
    'mail/message|' +
    'mention|' +
    'suggestion|' +
    'autocomplete|' +
    '_get_thread_with_access'
)

Get-ChildItem `
    "$MailRoot\controllers" `
    -Recurse `
    -File `
    -Filter "*.py" |
    ForEach-Object {

        if (
            Select-String `
                -Path $_.FullName `
                -Pattern $ControllerPattern `
                -Quiet
        ) {

            Add-SourceFile $_.FullName

        }
    }

$NativeModels = @(
    "$MailRoot\models\mail_thread.py",
    "$MailRoot\models\mail_message.py",
    "$MailRoot\models\res_partner.py",
    "$MailRoot\tools\discuss.py"
)

foreach ($File in $NativeModels) {

    Add-SourceFile $File

}

$FrontendNames = @(
    "chatter.js",
    "chatter.xml",
    "composer.js",
    "composer.xml",
    "thread.js",
    "thread_model.js",
    "message.js",
    "message.xml",
    "suggestion_service.js",
    "store_service.js",
    "mail_core_web_service.js",
    "form_renderer.js",
    "form_compiler.js"
)

Get-ChildItem `
    "$MailRoot\static\src" `
    -Recurse `
    -File |
    Where-Object {

        $_.Name -in $FrontendNames

    } |
    ForEach-Object {

        Add-SourceFile $_.FullName

    }

Write-Host `
    "Source audit saved: $OutputFile" `
    -ForegroundColor Green

exit 0