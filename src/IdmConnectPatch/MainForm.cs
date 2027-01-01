using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;

namespace IdmConnectPatch;

internal sealed class MainForm : Form
{
    private readonly string _idmPath;
    private Label _lblBadge = null!, _lblDetail = null!, _lblPath = null!, _lblCurrent = null!, _lblMessage = null!;
    private CheckBox _chkRestart = null!;
    private Button _btnApply = null!, _btnRestore = null!, _btnLaunch = null!, _btnRefresh = null!, _btnRepo = null!;

    public MainForm()
    {
        _idmPath = PatchEngine.DefaultIdmPath;
        BuildUi();
        RefreshState();
    }

    private static Color C(int r, int g, int b) => Color.FromArgb(r, g, b);

    private void BuildUi()
    {
        Text = "IDM 连接数修补器";
        ClientSize = new Size(684, 506);
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        BackColor = C(245, 247, 250);
        Font = new Font("Microsoft YaHei UI", 9.5f);
        AutoScaleMode = AutoScaleMode.Dpi;

        var header = new Panel { Dock = DockStyle.Top, Height = 86, BackColor = C(17, 24, 39) };
        Controls.Add(header);
        header.Controls.Add(new Label
        {
            Text = "IDM 连接数修补器", ForeColor = Color.White,
            Font = new Font("Microsoft YaHei UI", 18f, FontStyle.Bold), AutoSize = true, Location = new Point(24, 16)
        });
        header.Controls.Add(new Label
        {
            Text = "Internet Download Manager 6.43b10  ·  32 / 64 / 128 / 256 档位", ForeColor = C(203, 213, 225),
            Font = new Font("Microsoft YaHei UI", 9.5f), AutoSize = true, Location = new Point(26, 54)
        });

        _lblBadge = new Label { Location = new Point(24, 102), AutoSize = true, Font = new Font("Microsoft YaHei UI", 14f, FontStyle.Bold) };
        Controls.Add(_lblBadge);
        _lblDetail = new Label { Location = new Point(24, 136), AutoSize = true, ForeColor = C(71, 85, 105) };
        Controls.Add(_lblDetail);
        _lblPath = new Label { Location = new Point(24, 160), Size = new Size(630, 22), AutoEllipsis = true, ForeColor = C(100, 116, 139), Font = new Font("Consolas", 9f) };
        Controls.Add(_lblPath);

        var group = new GroupBox { Text = " 在 IDM 中选择连接数 ", Location = new Point(24, 194), Size = new Size(632, 112), ForeColor = C(51, 65, 85) };
        Controls.Add(group);
        _lblCurrent = new Label { Location = new Point(16, 26), AutoSize = true, ForeColor = C(30, 64, 175), Font = new Font("Microsoft YaHei UI", 10f, FontStyle.Bold) };
        group.Controls.Add(_lblCurrent);
        group.Controls.Add(new Label
        {
            Text = "一键修补后，打开 IDM 的“选项 → 连接 → 默认最大连接数”，\n即可选择 64、128、256。下载详情同步支持超过 32 条连接。",
            Location = new Point(16, 58), Size = new Size(600, 44), ForeColor = C(100, 116, 139), Font = new Font("Microsoft YaHei UI", 9f)
        });

        _chkRestart = new CheckBox { Text = "应用后自动重启 IDM", Checked = true, Location = new Point(24, 314), AutoSize = true };
        Controls.Add(_chkRestart);

        _btnApply = MakeButton("一键修补 / 升级", 24, 350, 186, 42, C(37, 99, 235), Color.White, true);
        _btnRestore = MakeButton("还原原版", 222, 350, 128, 42, C(226, 232, 240), C(30, 41, 59), false);
        _btnLaunch = MakeButton("启动 IDM", 362, 350, 116, 42, C(226, 232, 240), C(30, 41, 59), false);
        _btnRefresh = MakeButton("刷新", 490, 350, 72, 42, C(226, 232, 240), C(30, 41, 59), false);
        _btnRepo = MakeButton("GitHub 仓库", 574, 350, 82, 42, C(226, 232, 240), C(30, 41, 59), false);
        _btnApply.Click += (_, _) => DoApply();
        _btnRestore.Click += (_, _) => DoRestore();
        _btnLaunch.Click += (_, _) => LaunchIdm();
        _btnRefresh.Click += (_, _) => RefreshState();
        _btnRepo.Click += (_, _) => OpenRepo();

        _lblMessage = new Label { Location = new Point(24, 410), Size = new Size(632, 26), AutoEllipsis = true, Font = new Font("Microsoft YaHei UI", 9.5f, FontStyle.Bold) };
        Controls.Add(_lblMessage);
        Controls.Add(new Label
        {
            Text = $"支持原版哈希 {PatchData.OriginalSha256[..16]}…  ·  修改 Program Files 需要管理员权限  ·  v{PatchEngine.Version}",
            Location = new Point(24, 464), Size = new Size(640, 22), ForeColor = C(100, 116, 139), Font = new Font("Microsoft YaHei UI", 8.5f)
        });
    }

    private Button MakeButton(string text, int x, int y, int w, int h, Color back, Color fore, bool bold)
    {
        var b = new Button
        {
            Text = text, Location = new Point(x, y), Size = new Size(w, h), BackColor = back, ForeColor = fore,
            FlatStyle = FlatStyle.Flat, Font = new Font("Microsoft YaHei UI", 8.5f, bold ? FontStyle.Bold : FontStyle.Regular), Cursor = Cursors.Hand
        };
        b.FlatAppearance.BorderColor = C(203, 213, 225);
        Controls.Add(b);
        return b;
    }

    private void SetMessage(string text, bool ok = true)
    {
        _lblMessage.ForeColor = ok ? C(4, 120, 87) : C(185, 28, 28);
        _lblMessage.Text = text;
    }

    private void RefreshState()
    {
        var i = PatchEngine.Inspect(_idmPath);
        _lblPath.Text = "IDM: " + _idmPath;
        switch (i.State)
        {
            case IdmState.Original:
                _lblBadge.Text = "● 原版 — 可应用修补";
                _lblBadge.ForeColor = C(180, 83, 9);
                _lblDetail.Text = $"已识别 IDM {PatchData.SupportedVersion}：修补后最高支持 256 条连接。";
                break;
            case IdmState.Patched:
                _lblBadge.Text = "● 已打补丁 — 支持 32 / 64 / 128 / 256";
                _lblBadge.ForeColor = C(4, 120, 87);
                _lblDetail.Text = "原生连接数选项和下载详情已修补，请在 IDM 中选择连接数。";
                break;
            case IdmState.LegacyPatched:
                _lblBadge.Text = "● 旧版补丁 — 可升级";
                _lblBadge.ForeColor = C(180, 83, 9);
                _lblDetail.Text = "点击一键修补，升级连接数选项与下载详情修复。";
                break;
            case IdmState.Missing:
                _lblBadge.Text = "● 未找到 IDMan.exe";
                _lblBadge.ForeColor = C(185, 28, 28);
                _lblDetail.Text = "请先安装 Internet Download Manager 6.43b10，或以管理员身份运行本工具。";
                break;
            default:
                _lblBadge.Text = "● 不支持的程序版本";
                _lblBadge.ForeColor = C(185, 28, 28);
                _lblDetail.Text = "文件哈希不在支持列表，工具不会修改该文件。";
                break;
        }

        int cur = PatchEngine.GetConfiguredThreads();
        _lblCurrent.Text = cur >= 0 ? $"当前连接数：{cur}" : "当前连接数：使用 IDM 默认设置";
        _btnApply.Enabled = i.State is IdmState.Original or IdmState.Patched or IdmState.LegacyPatched;
        _btnRestore.Enabled = i.State is IdmState.Patched or IdmState.LegacyPatched;
        _btnLaunch.Enabled = i.State != IdmState.Missing;
    }

    private static bool IdmRunning() => Process.GetProcessesByName("IDMan").Length > 0;

    private static void StopIdm()
    {
        foreach (var p in Process.GetProcessesByName("IDMan"))
        {
            try { p.Kill(); } catch { }
        }
        foreach (var p in Process.GetProcessesByName("IDMan"))
        {
            try { p.WaitForExit(3000); } catch { }
        }
        Thread.Sleep(500);
    }

    private void DoApply()
    {
        try
        {
            var state = PatchEngine.Inspect(_idmPath);
            if (state.State is not (IdmState.Original or IdmState.Patched or IdmState.LegacyPatched))
                throw new InvalidOperationException(state.Message);

            if (state.State != IdmState.Patched)
            {
                if (IdmRunning())
                {
                    var r = MessageBox.Show("应用修补需要先关闭正在运行的 IDM，是否继续？", "确认", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                    if (r != DialogResult.Yes) return;
                    StopIdm();
                }
                PatchEngine.Apply(_idmPath);
            }

            if (_chkRestart.Checked)
            {
                PatchEngine.RestartIdm(_idmPath);
                SetMessage("修补完成，IDM 已重启；请在“选项 → 连接”选择连接数。");
            }
            else if (IdmRunning())
            {
                SetMessage("修补完成；请完全退出 IDM 后重新启动。");
            }
            else
            {
                SetMessage("修补完成；启动 IDM 后在“选项 → 连接”选择连接数。");
            }
            RefreshState();
        }
        catch (UnauthorizedAccessException)
        {
            SetMessage("权限不足：请右键以管理员身份运行本工具。", false);
        }
        catch (Exception ex)
        {
            SetMessage(ex.Message, false);
            MessageBox.Show(ex.Message, "操作失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private void DoRestore()
    {
        try
        {
            if (IdmRunning())
            {
                var r = MessageBox.Show("还原原始 IDMan.exe 需要先关闭 IDM，是否继续？", "确认", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r != DialogResult.Yes) return;
                StopIdm();
            }
            bool changed = PatchEngine.Restore(_idmPath);
            try { PatchEngine.SetConfiguredThreads(32); } catch { }
            if (_chkRestart.Checked)
            {
                PatchEngine.RestartIdm(_idmPath);
                SetMessage(changed ? "已还原原版程序与 32 默认档位，IDM 已重启。" : "程序已是原版，档位已设为 32。");
            }
            else
            {
                SetMessage(changed ? "已还原原始 IDMan.exe，档位恢复为 32。" : "程序已是原版，档位恢复为 32。");
            }
            RefreshState();
        }
        catch (UnauthorizedAccessException)
        {
            SetMessage("权限不足：请右键以管理员身份运行本工具。", false);
        }
        catch (Exception ex)
        {
            SetMessage(ex.Message, false);
            MessageBox.Show(ex.Message, "还原失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private void LaunchIdm()
    {
        try
        {
            if (!File.Exists(_idmPath)) throw new FileNotFoundException("找不到 IDMan.exe", _idmPath);
            Process.Start(new ProcessStartInfo(_idmPath) { UseShellExecute = true, WorkingDirectory = Path.GetDirectoryName(_idmPath)! });
        }
        catch (Exception ex) { SetMessage(ex.Message, false); }
    }

    private static void OpenRepo()
    {
        try { Process.Start(new ProcessStartInfo("https://github.com/chengchulian/IdmConnectPatch") { UseShellExecute = true }); }
        catch { }
    }
}
