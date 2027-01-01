#requires -Version 5.1
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$ErrorActionPreference = 'Stop'
$regPath = 'HKCU:\Software\DownloadManager'
$tiers = @(32, 64, 128, 256)
$idmDefault = 'C:\Program Files (x86)\Internet Download Manager\IDMan.exe'

function Get-IdmThreadValue {
    try { return [int](Get-ItemProperty -Path $regPath -Name MaxConnectionsNumber -ErrorAction Stop).MaxConnectionsNumber }
    catch { return 0 }
}

function Get-IdmExePath {
    $p = Get-Process IDMan -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($p -and $p.Path -and (Test-Path -LiteralPath $p.Path)) { return $p.Path }
    if (Test-Path -LiteralPath $idmDefault) { return $idmDefault }
    return $null
}

$form = New-Object System.Windows.Forms.Form
$form.Text = 'IDM 下载线程档位配置器'
$form.Size = New-Object System.Drawing.Size(560, 330)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9.5)
$form.BackColor = [System.Drawing.Color]::FromArgb(248, 249, 251)

$title = New-Object System.Windows.Forms.Label
$title.Text = 'Internet Download Manager · 最大连接线程档位'
$title.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 12, [System.Drawing.FontStyle]::Bold)
$title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(24, 20)
$form.Controls.Add($title)

$current = New-Object System.Windows.Forms.Label
$current.AutoSize = $true
$current.Location = New-Object System.Drawing.Point(24, 62)
$current.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10)
$current.ForeColor = [System.Drawing.Color]::FromArgb(20, 90, 160)
$form.Controls.Add($current)

$lbl = New-Object System.Windows.Forms.Label
$lbl.Text = '选择档位：'
$lbl.AutoSize = $true
$lbl.Location = New-Object System.Drawing.Point(24, 106)
$form.Controls.Add($lbl)

$combo = New-Object System.Windows.Forms.ComboBox
$combo.DropDownStyle = 'DropDownList'
$combo.Location = New-Object System.Drawing.Point(112, 102)
$combo.Size = New-Object System.Drawing.Size(140, 30)
foreach ($t in $tiers) { [void]$combo.Items.Add($t) }
$form.Controls.Add($combo)

$chkRestart = New-Object System.Windows.Forms.CheckBox
$chkRestart.Text = '应用后自动重启 IDM（推荐）'
$chkRestart.AutoSize = $true
$chkRestart.Checked = $true
$chkRestart.Location = New-Object System.Drawing.Point(24, 146)
$form.Controls.Add($chkRestart)

$note = New-Object System.Windows.Forms.Label
$note.Text = "说明：`r`n• 档位通过注册表 MaxConnectionsNumber 生效，重启 IDM 后读取。`r`n• IDM 自带 [选项 → 连接] 窗口仍只显示 32 上限，这是原程序界面限制；`r`n  开启本补丁后若在该窗口修改连接数并点确定，可能被写回 32，请用本工具重设。`r`n• 仅支持已安装的 256 上限补丁版；32 为原版自带上限。"
$note.AutoSize = $false
$note.Location = New-Object System.Drawing.Point(24, 182)
$note.Size = New-Object System.Drawing.Size(510, 78)
$note.ForeColor = [System.Drawing.Color]::FromArgb(90, 96, 105)
$form.Controls.Add($note)

$status = New-Object System.Windows.Forms.Label
$status.AutoSize = $false
$status.Location = New-Object System.Drawing.Point(24, 264)
$status.Size = New-Object System.Drawing.Size(300, 24)
$status.ForeColor = [System.Drawing.Color]::FromArgb(40, 120, 60)
$form.Controls.Add($status)

$btnApply = New-Object System.Windows.Forms.Button
$btnApply.Text = '应用档位'
$btnApply.Location = New-Object System.Drawing.Point(330, 260)
$btnApply.Size = New-Object System.Drawing.Size(96, 32)
$btnApply.BackColor = [System.Drawing.Color]::FromArgb(0, 120, 215)
$btnApply.ForeColor = [System.Drawing.Color]::White
$btnApply.FlatStyle = 'Flat'
$form.Controls.Add($btnApply)

$btnClose = New-Object System.Windows.Forms.Button
$btnClose.Text = '关闭'
$btnClose.Location = New-Object System.Drawing.Point(436, 260)
$btnClose.Size = New-Object System.Drawing.Size(90, 32)
$form.Controls.Add($btnClose)

$refresh = {
    $v = Get-IdmThreadValue
    if ($v -gt 0) { $current.Text = "当前注册表设定：$v 线程" } else { $current.Text = '当前未读取到 MaxConnectionsNumber' }
    if ($tiers -contains $v) { $combo.SelectedItem = $v }
    elseif ($v -gt 0) { $combo.SelectedItem = 256 } else { $combo.SelectedItem = 32 }
}
& $refresh

$btnApply.Add_Click({
    try {
        $val = [int]$combo.SelectedItem
        if ($tiers -notcontains $val) { throw '非法档位' }
        if (-not (Test-Path $regPath)) { throw "找不到注册表键：$regPath" }
        Set-ItemProperty -Path $regPath -Name MaxConnectionsNumber -Value $val -Type DWord
        $current.Text = "当前注册表设定：$val 线程"
        if ($chkRestart.Checked) {
            $exe = Get-IdmExePath
            $running = Get-Process IDMan -ErrorAction SilentlyContinue
            if ($running) {
                Stop-Process -Name IDMan -Force -ErrorAction SilentlyContinue
                Start-Sleep -Milliseconds 900
            }
            if (-not $exe) { throw '找不到 IDMan.exe，请手动启动 IDM' }
            Start-Process -FilePath $exe | Out-Null
            $status.Text = "已应用 $val 线程，并已重启 IDM。"
        } else {
            $status.Text = "已写入 $val；请完全退出 IDM 托盘后重新启动。"
        }
    } catch {
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, '应用失败', 'OK', 'Error') | Out-Null
    }
})

$btnClose.Add_Click({ $form.Close() })
[void]$form.ShowDialog()
