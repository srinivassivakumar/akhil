param(
    [ValidateSet('primary', 'secondary')]
    [string]$Profile = 'primary'
)

$previousConfigDir = $env:CLAUDE_CONFIG_DIR
$workspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

try {
    if ($Profile -eq 'secondary') {
        # Account credentials and session history stay outside the repository.
        $configuredProfile = $env:AKHIL_CLAUDE_B_CONFIG_DIR
        if (-not $configuredProfile) {
            $configuredProfile = [Environment]::GetEnvironmentVariable('AKHIL_CLAUDE_B_CONFIG_DIR', 'User')
        }
        if ($configuredProfile) {
            $env:CLAUDE_CONFIG_DIR = $configuredProfile
        } else {
            $env:CLAUDE_CONFIG_DIR = Join-Path $env:USERPROFILE '.claude-akhil-secondary'
        }
    } else {
        # Use the existing Claude Code profile for the primary account.
        Remove-Item Env:CLAUDE_CONFIG_DIR -ErrorAction SilentlyContinue
    }

    Push-Location $workspaceRoot
    try {
        & claude
    } finally {
        Pop-Location
    }
} finally {
    if ($null -eq $previousConfigDir) {
        Remove-Item Env:CLAUDE_CONFIG_DIR -ErrorAction SilentlyContinue
    } else {
        $env:CLAUDE_CONFIG_DIR = $previousConfigDir
    }
}
