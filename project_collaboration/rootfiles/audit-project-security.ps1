Set-Location $PSScriptRoot

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

$OutputDirectory = Join-Path `
    $PSScriptRoot `
    "logs\phase11\security-audit-$Timestamp"

New-Item `
    -ItemType Directory `
    -Path $OutputDirectory `
    -Force | Out-Null

$env:PC_SECURITY_AUDIT_DIR = $OutputDirectory

$ScriptPath = ".\scripts\phase11_security_audit.py"

if (-not (Test-Path $ScriptPath -PathType Leaf)) {

    Write-Host `
        "Security audit Python file is missing." `
        -ForegroundColor Red

    exit 1
}

try {

    Get-Content `
        -Path $ScriptPath `
        -Raw `
        -Encoding UTF8 |
        & .\venv\Scripts\python.exe .\odoo\odoo-bin shell `
            -c .\config\odoo.conf `
            -d odoo_pc_test `
            --no-http `
            --logfile=

    $Result = $LASTEXITCODE

}
finally {

    Remove-Item `
        Env:PC_SECURITY_AUDIT_DIR `
        -ErrorAction SilentlyContinue
}

if ($Result -ne 0) {

    exit $Result
}

$Inventory = Join-Path `
    $OutputDirectory `
    "security-inventory.json"

$SourceReview = Join-Path `
    $OutputDirectory `
    "source-review.txt"

if (
    -not (Test-Path $Inventory) -or
    -not (Test-Path $SourceReview)
) {

    Write-Host `
        "Expected audit files were not created." `
        -ForegroundColor Red

    exit 1
}

Write-Host ""
Write-Host "Security inventory successfully generated."
Write-Host "Location: $OutputDirectory"

Get-ChildItem $OutputDirectory |
    Select-Object Name, Length

exit 0