# IdmConnectPatch

Internet Download Manager (IDM) 连接数修补器：把原生 **最大 32 连接** 的硬限制扩展到可配置的 **32 / 64 / 128 / 256** 档位，并提供一个自包含单文件 Windows 修补程序。

> 仅支持 **Internet Download Manager 6.43 build 10**（`IDMan.exe` 文件版本 `6.43.10.3`，大小 6,326,784 字节）。修补前会校验完整 SHA-256，不匹配则拒绝修改。

> [!WARNING]
> **v1.0.0 仅为实验版本，请勿用于重要下载。** 后续在真实阿里云 OSS 大文件（约 10 GB、HTTPS、高吞吐）下载中复现到：连接数升到数十条后，IDM 仍可能在其它线程清理路径（如 `0x211ab1`、`0x217599`）解引用失效的 `+0x4c` 指针而崩溃。本地限速测试的 256 条完成结果不能代表真实高速网络稳定。遇到崩溃请使用 [原始 IDMan.exe 备份/还原] 并保持原版 `MaxConnectionsNumber=32`。v1.0.0 的“稳定 256”结论已撤回。

## 下载

前往 [Releases](https://github.com/chengchulian/IdmConnectPatch/releases/latest) 下载 `IdmConnectPatch-v1.0.0-win-x64.zip` 或独立的 `IdmConnectPatch.exe`（.NET 自包含，无需安装运行时）。

## 功能

- **一键修补**：自动识别已安装的 IDM，写入连接池扩展补丁并设置线程档位。
- **四档可配置**：`32 / 64 / 128 / 256`，写入 `HKCU\Software\DownloadManager\MaxConnectionsNumber`。
- **可逆**：补丁前自动生成 `IDMan.exe.IdmConnectPatch.bak`；没有备份时也能按字节反推回原版。
- **严格校验**：原版与补丁版的 SHA-256、每个修改段的原始字节均做校验；输出文件哈希不符时不会写入。
- **图形界面 + 命令行**：双击启动 WinForms 界面；脚本/自动化使用 `--apply`、`--restore`、`--threads`、`--status`。
- **离线模式**：`--exe <原版文件> --output <输出文件>` 不改系统安装，直接生成补丁版。

## 使用（图形界面）

1. 右击 `IdmConnectPatch.exe` → **以管理员身份运行**（写入 `Program Files` 需要管理员权限）。
2. 顶部状态会显示：原版可修补 / 已打补丁 / 不支持。
3. 在“线程档位配置”选择 `32 / 64 / 128 / 256`。
4. 点击 **应用修补并设置档位**。工具会备份原版、写入补丁、设置注册表并按选项重启 IDM。
5. 以后只改档位时无需重新修补，直接选择档位并应用即可。

还原：点击 **还原原版**，或运行 `IdmConnectPatch.exe --restore`。

## 命令行用法

```text
IdmConnectPatch.exe                          启动图形界面
IdmConnectPatch.exe --status                 查看当前安装、补丁与档位状态
IdmConnectPatch.exe --apply --threads 256    修补已安装 IDM 并设为 256
IdmConnectPatch.exe --threads 128 --restart  只改档位并重启 IDM
IdmConnectPatch.exe --restore                还原原版并恢复 32 档
IdmConnectPatch.exe --exe <file> --output <out>   离线修补指定原版文件
IdmConnectPatch.exe --exe <out> --restore    离线反向还原（不改注册表）
```

可选参数：`--exe PATH`、`--threads N`、`--restart`、`--no-backup`。

## 档位说明与 UI 显示限制

- 档位通过注册表 `HKCU\Software\DownloadManager\MaxConnectionsNumber` 配置，**IDM 重启后生效**。
- IDM 原生“选项 → 连接”窗口仍只按原版逻辑显示 32 上限，本工具没有重写原生对话框。若在该窗口修改连接数并保存，可能把值写回 32；此时用本工具重新设置即可。
- 随发行包附带的 `scripts/IDM-Threads-GUI.ps1` / `.cmd` 可以独立切换档位并显示当前真实值。
- 应用补丁后 IDM 的数字签名会失效（文件已被修改），属于预期行为。

## 稳定性和上限

- **256 档位已验证**：本机限速 Range 测试服务器（512 MiB 虚拟文件）上，连接池稳定保持 **256 条**，完整下载到 100%，文件字节数正确，临时目录正常清理，事件日志无崩溃。
- 服务器短时统计峰值略高于 256（如 284）来自重试连接与尚未释放的旧连接，稳定工作集仍是 256。
- 内部连接池按 512 槽位分配，但 **512 档位未通过稳定性验证**，因此修补器和配置脚本只开放到 `256`，不要手工写入更大的值。
- 仅针对 IDM 6.43b10 验证；其它版本请勿使用。

## 文件哈希

| 文件 | SHA-256 |
| --- | --- |
| 原版 `IDMan.exe`（6.43.10.3 / 6.43b10） | `FDF7E1E59FC6948549F89E9BA3FD3968716B4954B5560F0FBCEC5104836825B4` |
| 标准补丁版（本工具输出） | `20F5FB5AA6887672C6B70328C0006AF3C56B3848F5BDCAED3B68ECB4F31FB6FB` |
| `IdmConnectPatch.exe` v1.0.0 自包含 | `1C37EB6A05FAD7CBA8772400367C4081DD049CC0495247EB729DDF722D192318` |

## 从源码构建

要求 .NET SDK 10 或更高（Windows）：

```powershell
dotnet publish .\src\IdmConnectPatch\IdmConnectPatch.csproj -c Release -r win-x64 `
  --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true `
  -p:EnableCompressionInSingleFile=true -p:PublishTrimmed=false -o .\release\win-x64
```

项目结构：

```text
src/IdmConnectPatch/     C# WinForms 修补器（PatchData.g.cs 为内嵌字节补丁）
scripts/                 独立 PowerShell 档位脚本与配置界面
tools/extract_patch.py   从原版/补丁版生成 PatchData.g.cs
docs/TECHNICAL.md        补丁技术说明
```

`tools/extract_patch.py` 只用于研发；本地参考二进制放在被忽略的 `_research/` 目录，不会提交到仓库，发行包也不包含任何 IDM 原文件。

## 免责声明

本项目为非官方社区补丁，与 Tonec Inc. 无关。仅供在你自己拥有并合法安装的 IDM 上使用；请遵守当地法律及软件许可协议。原始 IDM 版权归其权利人所有。
