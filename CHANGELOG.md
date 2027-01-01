# Changelog

## v1.0.0 — 2026-01-02

首个公开发行版本。

### Added

- 自包含单文件 Windows 修补器 `IdmConnectPatch.exe`（WinForms GUI + CLI，win-x64，无需安装 .NET 运行时）。
- 支持 Internet Download Manager 6.43b10（`IDMan.exe` 6.43.10.3）的自动识别、原版 SHA-256 校验、备份、修补与反向还原。
- 可配置连接档位：**32 / 64 / 128 / 256**，通过 `HKCU\Software\DownloadManager\MaxConnectionsNumber` 持久化。
- 图形界面显示当前安装状态、文件哈希、当前档位，并支持应用后自动重启 IDM。
- 命令行：`--status`、`--apply`、`--restore`、`--threads`、`--exe/--output` 离线修补、`--restart`、`--no-backup`。
- 附带独立 PowerShell 档位配置器与命令行脚本（`scripts/`）。

### Patched

- 放宽连接数计算函数的 32 硬上限与构造默认值。
- 将连接槽数组从栈上 32 槽替换为堆上 512 槽，保持 A/B 两种元素类型的构造与析构。
- 放宽连接初始化、句柄绑定与清理的四处固定 32 次循环。
- 增加线程局部处理器失效虚表守卫，解决 47 并发附近的访问冲突。
- 共 30 个差异段、358 字节修改；补丁数据以「原始字节 → 补丁字节」形式内嵌，发行物不包含 IDM 原文件。

### Verified

- 离线修补输出 SHA-256 精确等于 `20F5FB5AA6887672C6B70328C0006AF3C56B3848F5BDCAED3B68ECB4F31FB6FB`。
- 反向还原输出 SHA-256 精确等于 `FDF7E1E59FC6948549F89E9BA3FD3968716B4954B5560F0FBCEC5104836825B4`。
- 256 档位在本地限速 Range 服务器上完成 512 MiB 下载：稳定并发 256，进度到 100%，文件完整落盘，无崩溃事件。

### Known limitations

- 仅支持 IDM 6.43b10；其它版本的文件布局与哈希不同，工具会拒绝修改。
- IDM 原生“选项 → 连接”对话框仍显示原版 32 上限；请使用本修补器或附带的档位脚本配置。
- 512 档位未通过稳定性验证，不开放。
