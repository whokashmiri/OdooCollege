param(
    [int]$BaselineTests = 0
)

Set-Location $PSScriptRoot

$Python = ".\venv\Scripts\python.exe"

$Odoo = ".\odoo\odoo-bin"

$Config = ".\config\odoo.conf"

$Database = "odoo_pc_test"

$NewTests = 19

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

$LogDirectory = Join-Path `
    $PSScriptRoot `
    "logs\phase11\$Timestamp"

New-Item `
    -ItemType Directory `
    -Path $LogDirectory `
    -Force | Out-Null


function Invoke-Verification {

    param(
        [string]$Name,
        [string]$Tags,
        [int]$ExpectedCount = 0
    )

    $LogFile = Join-Path `
        $LogDirectory `
        "$Name.log"

    Write-Host ""
    Write-Host "======================================="
    Write-Host "Running: $Name"
    Write-Host "======================================="

    $OdooArguments = @(
        $Odoo
        "-c"
        $Config
        "-d"
        $Database
        "-u"
        "project_collaboration"
        "--test-enable"
        "--test-tags"
        $Tags
        "--http-port=8071"
        "--screenshots=$LogDirectory"
        "--logfile=$LogFile"
        "--log-level=test"
        "--stop-after-init"
    )

    & $Python @OdooArguments

    $ExitCode = $LASTEXITCODE

    if ($ExitCode -ne 0) {

        Write-Host `
            "FAIL: Odoo returned $ExitCode" `
            -ForegroundColor Red

        Write-Host "Log: $LogFile"

        return $false
    }

    $Summary = Select-String `
        -Path $LogFile `
        -Pattern '(\d+) failed, (\d+) error\(s\) of (\d+) tests' |
        Select-Object -Last 1

    if (-not $Summary) {

        Write-Host `
            "FAIL: No test result summary found." `
            -ForegroundColor Red

        return $false
    }

    $Match = $Summary.Matches[0]

    $Failed = [int]$Match.Groups[1].Value

    $Errors = [int]$Match.Groups[2].Value

    $Count = [int]$Match.Groups[3].Value

    Write-Host "Executed tests: $Count"

    Write-Host "Failures: $Failed"

    Write-Host "Errors: $Errors"

    if (
        $Failed -ne 0 -or
        $Errors -ne 0 -or
        $Count -eq 0
    ) {

        Write-Host `
            "FAIL: Test acceptance criteria not met." `
            -ForegroundColor Red

        return $false
    }

    if (
        $ExpectedCount -gt 0 -and
        $Count -ne $ExpectedCount
    ) {

        Write-Host `
            "FAIL: Expected $ExpectedCount tests, got $Count." `
            -ForegroundColor Red

        return $false
    }

    Write-Host "PASS: $Name" -ForegroundColor Green

    return $true
}


$TargetedPassed = Invoke-Verification `
    -Name "release-security" `
    -Tags "/project_collaboration:TestReleaseSecurity,/project_collaboration:TestReleaseRPC" `
    -ExpectedCount $NewTests

if (-not $TargetedPassed) {

    exit 1
}


$ExpectedFullCount = 0

if ($BaselineTests -gt 0) {

    $ExpectedFullCount = $BaselineTests + $NewTests
}


$RegressionPassed = Invoke-Verification `
    -Name "full-regression" `
    -Tags "/project_collaboration" `
    -ExpectedCount $ExpectedFullCount

if (-not $RegressionPassed) {

    exit 1
}


Write-Host ""
Write-Host "======================================="
Write-Host "PHASE 11 REGRESSION VERIFICATION PASSED"
Write-Host "======================================="

Write-Host "Logs: $LogDirectory"

exit 0