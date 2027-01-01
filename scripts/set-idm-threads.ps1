param(
    [Parameter(Position = 0)]
    [ValidateSet(32, 64, 128, 256)]
    [int]$Threads = 256,
    [switch]$Restart
)

# IDM reads MaxConnectionsNumber at startup. The patched engine accepts 32..256.
$key = 'HKCU:\Software\DownloadManager'
if (-not (Test-Path $key)) { throw "IDM settings key not found: $key" }

Set-ItemProperty -Path $key -Name MaxConnectionsNumber -Value $Threads -Type DWord

$running = Get-Process IDMan -ErrorAction SilentlyContinue
if ($Restart -and $running) {
    $exe = (Get-Process IDMan | Select-Object -First 1).Path
    Stop-Process -Name IDMan -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 800
    Start-Process -FilePath $exe
}

Write-Host ("MaxConnectionsNumber = {0}" -f $Threads)
if ($running -and -not $Restart) {
    Write-Host "Tip: fully exit IDM from the tray and start it again for the new value to take effect."
}
