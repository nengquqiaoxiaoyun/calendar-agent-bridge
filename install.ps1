[CmdletBinding()]
param(
    [string]$Database = "$env:APPDATA\app.dayfolio.desktop\calendar.sqlite3",
    [string]$CodexPath,
    [switch]$Demo,
    [switch]$Enable
)
$ErrorActionPreference = 'Stop'
$name = 'Dayfolio-Agent-Bridge'
$root = Join-Path $env:LOCALAPPDATA $name
if ($Demo) {
    $name += '-Demo'
    $root += '-Demo'
}
$python = Get-Command python.exe -CommandType Application | Select-Object -First 1
$pythonw = Join-Path (Split-Path $python.Source) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw) -or $python.Source -like '*\WindowsApps\python.exe') {
    throw 'A desktop Python installation with pythonw.exe is required'
}
if (!$CodexPath) {
    $CodexPath = (Get-Command codex.exe -CommandType Application | Select-Object -First 1).Source
}
$CodexPath = (Resolve-Path -LiteralPath $CodexPath).ProviderPath
if ($Demo) {
    if (!$Enable) {throw 'Use -Demo -Enable for an isolated scheduled run'}
    $dir = Join-Path $root ([guid]::NewGuid().ToString())
    & $python.Source -I "$PSScriptRoot\bridge.py" --demo $dir
    if ($LASTEXITCODE) {throw 'Cannot initialize demo'}
    $Database = Join-Path $dir 'calendar.sqlite3'
}
$Database = (Resolve-Path -LiteralPath $Database).ProviderPath
& $python.Source -I "$PSScriptRoot\bridge.py" --db $Database
if ($LASTEXITCODE) {throw 'Calendar check failed'}
if (!$Enable) {
    Write-Output 'Preview only. Use -Enable to install the minute task.'
    return
}
$scriptFile = Join-Path $root 'bridge.py'
$prefix = '-I "' + $scriptFile + '" --db "'
$flags = $prefix + $Database + '" --run --background --codex "' + $CodexPath + '"'
$existing = Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.Actions.Count -ne 1 -or !$existing.Actions[0].Arguments.StartsWith($prefix) -or
        $existing.Actions[0].Execute -ne $pythonw) {throw 'Task name in use'}
    if ($existing.State -eq 'Running') {throw 'Task busy, retry after completion'}
}
[void][IO.Directory]::CreateDirectory($root)
foreach ($file in 'bridge.py','calendar_store.py','runner.py','notify.ps1') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $root -Force
}
if (!$Demo -and (!$existing -or !$existing.Actions[0].Arguments.StartsWith($prefix + $Database + '"'))) {
    & $python.Source -I $scriptFile --db $Database --baseline
    if ($LASTEXITCODE) {throw 'Could not exclude pre-existing tasks'}
}
$account = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $flags -WorkingDirectory $root
$timer = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(20)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
if ($Demo) {
    $triggers = @($timer)
} else {
    $timer = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(20) -RepetitionInterval (New-TimeSpan -Minutes 1)
    $triggers = @($timer, (New-ScheduledTaskTrigger -AtLogOn -User $account))
}
Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Settings $settings -Trigger $triggers -Force | Select-Object TaskName, State
Write-Output $Database
