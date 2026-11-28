# Prints one JSON line every ~1.5 s describing what Windows media sessions are doing.
# Started by bot.py; reads the same info as the media flyout (Spotify, browsers, Movies & TV, ...).
param([int]$ParentPid = 0)
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) {
    $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $t.Wait(5000) | Out-Null
    $t.Result
}
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$MgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$PropsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]
$mgr = Await ($MgrType::RequestAsync()) $MgrType
while ($true) {
    if ($ParentPid -and -not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { exit }  # Bolt quit
    $out = @()
    foreach ($s in $mgr.GetSessions()) {
        $info = $s.GetPlaybackInfo()
        $item = @{ app = $s.SourceAppUserModelId; status = [int]$info.PlaybackStatus; type = 0; title = ''; artist = '' }
        if ($null -ne $info.PlaybackType) { $item.type = [int]$info.PlaybackType }
        if ($item.status -eq 4) {
            $p = Await ($s.TryGetMediaPropertiesAsync()) $PropsType
            if ($p) { $item.title = $p.Title; $item.artist = $p.Artist; if ($item.type -eq 0 -and $null -ne $p.PlaybackType) { $item.type = [int]$p.PlaybackType } }
        }
        $out += $item
    }
    [Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject @($out)))
    [Console]::Out.Flush()
    Start-Sleep -Milliseconds 1500
}
