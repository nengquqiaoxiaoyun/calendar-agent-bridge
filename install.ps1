[CmdletBinding()]
param(
    [string]$Database,
    [string]$Folder,
    [string]$GoogleProfile,
    [string]$PythonPath = 'python.exe',
    [string]$CodexPath,
    [guid]$WorkThread = [guid]::Empty,
    [switch]$Demo,
    [switch]$Enable
)
$ErrorActionPreference = 'Stop'
if (@(@($Database,$Folder,$GoogleProfile,$Demo) | Where-Object { $_ }).Count -ne 1) {
    throw 'Choose one of -Folder, -GoogleProfile, -Database or -Demo'
}
if ($WorkThread -ne [guid]::Empty -and $Folder) {
    throw 'WorkThread requires GoogleProfile, Database or Demo'
}
$option = '--db'
$name = 'Dayfolio-Agent-Bridge' # Preserve existing SQLite installations
$target = $Database
if ($Folder) {
    $option = '--folder'
    $target = $Folder
    $name = 'Calendar-Agent-Bridge-Folder'
} elseif ($GoogleProfile) {
    $option = '--google'
    $target = $GoogleProfile
    $name = 'Calendar-Agent-Bridge-Google'
} elseif ($Demo) {
    $name = 'Calendar-Agent-Bridge-Demo'
}
$root = Join-Path $env:LOCALAPPDATA $name
$python = Get-Command $PythonPath -CommandType Application | Select-Object -First 1
$pythonw = Join-Path (Split-Path $python.Source) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw) -or $python.Source -like '*\WindowsApps\python.exe') {
    throw 'A desktop Python installation with pythonw.exe is required'
}
# Some virtual environments use a console shim even for pythonw.exe.
$reader = [IO.BinaryReader]::new([IO.File]::OpenRead($pythonw))
try {
    $reader.BaseStream.Position = 60
    $header = $reader.ReadInt32()
    $reader.BaseStream.Position = $header + 92
    if ($reader.ReadUInt16() -ne 2) {
        throw 'Console launcher detected. Create the environment with python -m venv.'
    }
} finally {
    $reader.Dispose()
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
    $target = Join-Path $dir 'calendar.sqlite3'
}
$target = (Resolve-Path -LiteralPath $target).ProviderPath
& $python.Source -I "$PSScriptRoot\bridge.py" $option $target
if ($LASTEXITCODE) {throw 'Calendar check failed'}
if (!$Enable) {
    Write-Output 'Preview only. Use -Enable to install the minute task.'
    return
}
$scriptFile = Join-Path $root 'bridge.py'
$prefix = '-I "' + $scriptFile + '" ' + $option + ' "'
$flags = $prefix + $target + '" --run --background --codex "' + $CodexPath + '"'
if ($WorkThread -ne [guid]::Empty) {
    $flags += ' --work ' + $WorkThread.ToString()
}
$existing = Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.Actions.Count -ne 1 -or !$existing.Actions[0].Arguments.StartsWith($prefix) -or
        $existing.Actions[0].Execute -ne $pythonw) {throw 'Task name in use'}
    if ($existing.State -eq 'Running') {throw 'Task busy, retry after completion'}
}
[void][IO.Directory]::CreateDirectory($root)
foreach ($file in 'bridge.py','calendar_store.py','runner.py','providers.py','google_calendar.py','desktop.py','notify.ps1') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $root -Force
}
if (!$GoogleProfile -and !$Demo -and (!$existing -or !$existing.Actions[0].Arguments.StartsWith($prefix + $target + '"'))) {
    & $python.Source -I $scriptFile $option $target --baseline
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
Write-Output $target
