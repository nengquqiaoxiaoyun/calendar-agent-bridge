param([ValidateSet('delivered','error','changed')][string]$Result)
$messages = @{
    delivered = 'Your briefing is ready. Check the event or answers folder.'
    changed = 'The entry changed. The old answer was not posted.'
    error = 'Check bridge.log and task status before retrying.'
}
Add-Type -AssemblyName System.Windows.Forms
$tray = New-Object System.Windows.Forms.NotifyIcon
try {
    $tray.Icon = [System.Drawing.SystemIcons]::Information
    $tray.Visible = $true
    $tray.ShowBalloonTip(4000, 'Calendar Agent Bridge', $messages[$Result], 'Info')
    Start-Sleep -Seconds 5
} finally {
    $tray.Dispose()
}
