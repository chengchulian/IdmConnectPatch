using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace IdmConnectPatch;

internal static class Program
{
    [DllImport("kernel32.dll")]
    private static extern IntPtr GetConsoleWindow();

    [DllImport("user32.dll")]
    private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 0)
        {
            try
            {
                IntPtr h = GetConsoleWindow();
                if (h != IntPtr.Zero) ShowWindow(h, 0);
                ApplicationConfiguration.Initialize();
                Application.Run(new MainForm());
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.Message, "IdmConnectPatch", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }

        try { Console.OutputEncoding = Encoding.UTF8; } catch { }
        try { return Cli.Run(args); }
        catch (Exception ex)
        {
            Console.Error.WriteLine("[ERROR] " + ex.Message);
            return 1;
        }
    }
}

internal static class Cli
{
    private static void PrintHelp()
    {
        Console.WriteLine($"{PatchEngine.ProductName} {PatchEngine.Version} — IDM 连接数修补器");
        Console.WriteLine("支持原版: Internet Download Manager " + PatchData.SupportedVersion);
        Console.WriteLine();
        Console.WriteLine("用法:");
        Console.WriteLine("  IdmConnectPatch.exe                         启动图形界面");
        Console.WriteLine("  IdmConnectPatch.exe --status                查看当前安装、补丁和档位状态");
        Console.WriteLine("  IdmConnectPatch.exe --apply [--threads N]   修补已安装 IDM 并设置档位 (32/64/128/256)");
        Console.WriteLine("  IdmConnectPatch.exe --restore               还原原始 IDMan.exe（并恢复 32 档）");
        Console.WriteLine("  IdmConnectPatch.exe --threads N             只修改注册表档位，需要重启 IDM");
        Console.WriteLine("  IdmConnectPatch.exe --exe file --output out 离线修补指定原版文件到 out，不改系统");
        Console.WriteLine();
        Console.WriteLine("选项:");
        Console.WriteLine("  --exe PATH        指定 IDMan.exe 路径（默认读取已安装 IDM）");
        Console.WriteLine("  --threads N       32 / 64 / 128 / 256");
        Console.WriteLine("  --restart         修改后重启 IDM");
        Console.WriteLine("  --no-backup       应用补丁时不写 .IdmConnectPatch.bak 备份");
        Console.WriteLine("  --status / --version / --help");
        Console.WriteLine();
        Console.WriteLine("注意: 修改 Program Files 下的 IDMan.exe 需要管理员权限。");
    }

    public static int Run(string[] args)
    {
        bool status = false, apply = false, restore = false, restart = false, noBackup = false;
        int? threads = null;
        string? exe = null, output = null;

        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i];
            switch (a.ToLowerInvariant())
            {
                case "--status": status = true; break;
                case "--apply": apply = true; break;
                case "--restore": restore = true; break;
                case "--restart": restart = true; break;
                case "--no-backup": noBackup = true; break;
                case "--threads":
                    if (++i >= args.Length) throw new ArgumentException("--threads 需要一个档位值");
                    if (!int.TryParse(args[i], out int tv)) throw new ArgumentException("--threads 必须是整数");
                    threads = tv; break;
                case "--exe":
                    if (++i >= args.Length) throw new ArgumentException("--exe 需要路径");
                    exe = args[i]; break;
                case "--output":
                    if (++i >= args.Length) throw new ArgumentException("--output 需要输出路径");
                    output = args[i]; break;
                case "--version":
                    Console.WriteLine($"{PatchEngine.ProductName} {PatchEngine.Version}"); return 0;
                case "--help":
                case "-h":
                case "/?":
                    PrintHelp(); return 0;
                default:
                    throw new ArgumentException("未知参数: " + a);
            }
        }

        if (threads is int tCheck && !PatchEngine.Tiers.Contains(tCheck))
            throw new ArgumentException("仅支持档位: 32, 64, 128, 256");

        string path = exe ?? PatchEngine.DefaultIdmPath;

        if (output is not null)
        {
            if (!File.Exists(path)) throw new FileNotFoundException("找不到输入文件", path);
            string? outDir = Path.GetDirectoryName(Path.GetFullPath(output));
            if (!string.IsNullOrEmpty(outDir)) Directory.CreateDirectory(outDir);
            InspectAndPrint(path);
            File.Copy(path, output, overwrite: true);
            bool changed = PatchEngine.Apply(output, createBackup: false);
            Console.WriteLine(changed ? "已生成补丁文件: " + output : "输入已是标准补丁版，已复制到: " + output);
            InspectAndPrint(output);
            return 0;
        }

        if (status || (!apply && !restore && threads is null))
        {
            InspectAndPrint(path);
            int cur = PatchEngine.GetConfiguredThreads();
            Console.WriteLine($"当前档位 MaxConnectionsNumber = {(cur >= 0 ? cur.ToString() : "<未设置>")}");
            Console.WriteLine($"原版备份: {path}{".IdmConnectPatch.bak"} {(PatchEngine.HasBackup(path) ? "存在" : "不存在")}");
            if (!apply && !restore && threads is null && !status) PrintHelp();
            return 0;
        }

        if (restore)
        {
            bool changed = PatchEngine.Restore(path);
            Console.WriteLine(changed ? "已还原原始 IDMan.exe。" : "当前已经是原始文件，无需还原。");
            bool installedTarget = string.Equals(Path.GetFullPath(path), Path.GetFullPath(PatchEngine.DefaultIdmPath), StringComparison.OrdinalIgnoreCase);
            if (installedTarget)
            {
                try { PatchEngine.SetConfiguredThreads(32); Console.WriteLine("档位已恢复为 32。"); } catch (Exception ex) { Console.WriteLine("未修改档位: " + ex.Message); }
            }
            if (restart) { PatchEngine.RestartIdm(path); Console.WriteLine("已重启 IDM。"); }
            return 0;
        }

        if (apply)
        {
            bool changed = PatchEngine.Apply(path, createBackup: !noBackup);
            Console.WriteLine(changed ? "补丁应用成功。" : "检测到已打补丁，无需重复写入。");
        }

        if (threads is int tv2)
        {
            PatchEngine.SetConfiguredThreads(tv2);
            Console.WriteLine($"档位已设置为 {tv2}。");
        }

        if (restart && File.Exists(path))
        {
            PatchEngine.RestartIdm(path);
            Console.WriteLine("已重启 IDM。");
        }
        else if (threads is not null)
        {
            Console.WriteLine("请完全退出 IDM（含托盘）后重新启动，使档位生效。");
        }

        InspectAndPrint(path);
        return 0;
    }

    private static void InspectAndPrint(string path)
    {
        var i = PatchEngine.Inspect(path);
        string state = i.State switch
        {
            IdmState.Original => "原版（可修补）",
            IdmState.Patched => "已打补丁",
            IdmState.Missing => "文件不存在",
            _ => "不支持的文件"
        };
        Console.WriteLine($"目标: {i.Path}");
        if (i.Length > 0) Console.WriteLine($"状态: {state}  |  SHA256: {i.Sha256}");
        else Console.WriteLine($"状态: {state}");
        if (i.State == IdmState.Unsupported) Console.WriteLine(i.Message);
    }
}
