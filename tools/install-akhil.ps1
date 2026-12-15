$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$entries = @($userPath -split ';' | Where-Object { $_ -and $_.TrimEnd('\') -ine $projectRoot.TrimEnd('\') })
$updatedPath = (@($projectRoot) + $entries) -join ';'

if ($userPath -ne $updatedPath) {
    [Environment]::SetEnvironmentVariable('Path', $updatedPath, 'User')
    Write-Host "Added $projectRoot at the front of your user PATH. Restart VS Code, then type akhil."
} else {
    Write-Host "AKHIL is already first on your user PATH."
}
