using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32;

namespace IdmConnectPatch;

internal enum IdmState
{
    Missing,
    Original,
    Patched,
    Unsupported
}

internal sealed record PatchSegment(int Offset, byte[] Original, byte[] Patched);

internal sealed record IdmInspection(IdmState State, string Path, string Sha256, long Length, string Message);

internal static class PatchEngine
{
    public const string ProductName = "IdmConnectPatch";
    public const string Version = "1.0.0";
    public const int HardMaxThreads = 256;
    public static readonly int[] Tiers = [32, 64, 128, 256];
    private const string SettingsSubKey = @"Software\DownloadManager";
    private const string ValueName = "MaxConnectionsNumber";
    private const string BackupSuffix = ".IdmConnectPatch.bak";

    public static string DefaultIdmPath
    {
        get
        {
            try
            {
                using var key = Registry.CurrentUser.OpenSubKey(SettingsSubKey);
                if (key?.GetValue("ExePath") is string fromRegistry && File.Exists(fromRegistry))
                    return fromRegistry;
            }
            catch { /* fall through */ }

            foreach (var p in Process.GetProcessesByName("IDMan"))
            {
                try
                {
                    if (!string.IsNullOrEmpty(p.MainModule?.FileName)) return p.MainModule.FileName;
                }
                catch { /* ignore */ }
            }

            var x86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
            return Path.Combine(x86, "Internet Download Manager", "IDMan.exe");
        }
    }

    public static string ComputeSha256(byte[] data) => Convert.ToHexString(SHA256.HashData(data));

    public static IdmInspection Inspect(string path)
    {
        if (!File.Exists(path))
            return new IdmInspection(IdmState.Missing, path, "", 0, "未找到 IDMan.exe");

        byte[] data = File.ReadAllBytes(path);
        string sha = ComputeSha256(data);
        if (data.Length == PatchData.ExpectedLength && sha == PatchData.OriginalSha256)
            return new IdmInspection(IdmState.Original, path, sha, data.Length, $"原版 IDM {PatchData.SupportedVersion}，可以应用修补。");
        if (data.Length == PatchData.ExpectedLength && sha == PatchData.PatchedSha256)
            return new IdmInspection(IdmState.Patched, path, sha, data.Length, "已打补丁：支持 32 / 64 / 128 / 256 档位。");
        return new IdmInspection(IdmState.Unsupported, path, sha, data.Length,
            $"不是受支持的 IDM {PatchData.SupportedVersion} 原版或标准补丁版，已拒绝修改。");
    }

    public static bool Apply(string path, bool createBackup = true)
    {
        var insp = Inspect(path);
        if (insp.State == IdmState.Patched) return false;
        if (insp.State != IdmState.Original)
            throw new InvalidOperationException(insp.Message);

        byte[] original = File.ReadAllBytes(path);
        ValidateSegments(original, usePatched: false);
        byte[] patched = (byte[])original.Clone();
        foreach (var seg in PatchData.Segments)
            Buffer.BlockCopy(seg.Patched, 0, patched, seg.Offset, seg.Patched.Length);

        string newSha = ComputeSha256(patched);
        if (patched.Length != PatchData.ExpectedLength || newSha != PatchData.PatchedSha256)
            throw new InvalidDataException("内部校验失败：生成的补丁文件哈希不匹配，未写入磁盘。");

        if (createBackup)
        {
            string backup = path + BackupSuffix;
            if (!File.Exists(backup))
                File.WriteAllBytes(backup, original);
        }

        WriteAtomic(path, patched);
        return true;
    }

    public static bool Restore(string path)
    {
        if (!File.Exists(path))
            throw new FileNotFoundException("找不到 IDMan.exe", path);

        string backup = path + BackupSuffix;
        byte[]? original = null;
        if (File.Exists(backup))
        {
            byte[] candidate = File.ReadAllBytes(backup);
            if (ComputeSha256(candidate) == PatchData.OriginalSha256 && candidate.Length == PatchData.ExpectedLength)
                original = candidate;
        }

        if (original is null)
        {
            var insp = Inspect(path);
            if (insp.State == IdmState.Original) return false;
            if (insp.State != IdmState.Patched)
                throw new InvalidOperationException("当前文件既不是标准补丁版，也没有可用的原版备份：" + backup);

            byte[] current = File.ReadAllBytes(path);
            ValidateSegments(current, usePatched: true);
            original = (byte[])current.Clone();
            foreach (var seg in PatchData.Segments)
                Buffer.BlockCopy(seg.Original, 0, original, seg.Offset, seg.Original.Length);
            if (ComputeSha256(original) != PatchData.OriginalSha256)
                throw new InvalidDataException("内部校验失败：还原后的文件哈希不匹配，未写入磁盘。");
        }

        WriteAtomic(path, original);
        return true;
    }

    public static bool HasBackup(string path) => File.Exists(path + BackupSuffix);

    private static void ValidateSegments(byte[] data, bool usePatched)
    {
        if (data.Length != PatchData.ExpectedLength)
            throw new InvalidDataException("文件长度不符合目标版本。");
        foreach (var seg in PatchData.Segments)
        {
            var expected = usePatched ? seg.Patched : seg.Original;
            if (seg.Offset < 0 || seg.Offset + expected.Length > data.Length ||
                !data.AsSpan(seg.Offset, expected.Length).SequenceEqual(expected))
                throw new InvalidDataException($"补丁校验失败：偏移 0x{seg.Offset:X} 处的原始字节与预期不符。");
        }
    }

    private static void WriteAtomic(string path, byte[] content)
    {
        string dir = Path.GetDirectoryName(Path.GetFullPath(path))!;
        string temp = Path.Combine(dir, "." + Path.GetFileName(path) + ".idmpatch.tmp");
        File.WriteAllBytes(temp, content);
        try
        {
            File.Move(temp, path, overwrite: true);
        }
        catch
        {
            try { if (File.Exists(temp)) File.Delete(temp); } catch { }
            throw;
        }
    }

    public static int GetConfiguredThreads()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(SettingsSubKey);
            if (key?.GetValue(ValueName) is int v) return v;
            if (key?.GetValue(ValueName) is long l) return (int)l;
        }
        catch { }
        return -1;
    }

    public static void SetConfiguredThreads(int threads)
    {
        if (!Tiers.Contains(threads))
            throw new ArgumentOutOfRangeException(nameof(threads), "仅支持 32、64、128、256 档位。");
        using var key = Registry.CurrentUser.OpenSubKey(SettingsSubKey, writable: true)
            ?? throw new InvalidOperationException(@"找不到 HKCU\Software\DownloadManager，请先安装并运行一次 IDM。");
        key.SetValue(ValueName, threads, RegistryValueKind.DWord);
    }

    public static void RestartIdm(string path)
    {
        foreach (var p in Process.GetProcessesByName("IDMan"))
        {
            try { p.Kill(entireProcessTree: false); } catch { }
        }
        foreach (var p in Process.GetProcessesByName("IDMan"))
        {
            try { p.WaitForExit(3000); } catch { }
        }
        Thread.Sleep(500);
        Process.Start(new ProcessStartInfo(path) { UseShellExecute = true, WorkingDirectory = Path.GetDirectoryName(path)! });
    }
}
