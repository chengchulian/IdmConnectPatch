# IdmConnectPatch

IDM 6.43 build 10 的连接数修补器。修补后，直接在 **IDM → 选项 → 连接 → 默认最大连接数** 中选择 **64 / 128 / 256**；下载详情按任务当前连接数显示，编号按 1、2、3… 数值顺序排列。修补器只需点击“一键修补 / 升级”，不再要求选择档位。

仅支持文件版本 **6.43.10.3**。完整 SHA-256 不匹配的文件会被拒绝。只修改连接数、相关内存与详情显示，不修改授权逻辑。

## 使用

下载：[v1.1.0 发行页](https://github.com/chengchulian/IdmConnectPatch/releases/tag/v1.1.0)。直接运行 `IdmConnectPatch.exe`，或下载包含说明的 ZIP。

构建产物：`release/win-x64/IdmConnectPatch.exe`，版本 **1.1.0**，自包含，无需另装 .NET 运行时。

1. 运行修补器；修改 Program Files 中的 IDM 时需要管理员权限。
2. 点击 **一键修补 / 升级**，工具自动备份并应用补丁；也支持从标准 v1.0.0 补丁升级。
3. 启动 IDM，在 **选项 → 连接** 中选择所需连接数并保存。
4. 要恢复原版，点击 **还原原版**；连接数同时恢复为 32。

修补过程保留当前连接数设置。原有 1 / 2 / 4 / 8 / 16 / 24 / 32 选项保留，新增 64 / 128 / 256 可由 IDM 自己保存。

## 命令行

```text
IdmConnectPatch.exe --status
IdmConnectPatch.exe --apply
IdmConnectPatch.exe --exe <原版或标准旧版补丁文件> --output <输出文件>
IdmConnectPatch.exe --exe <补丁文件> --restore
IdmConnectPatch.exe --restore
```

`--restart` 可在修改后重新启动 IDM。兼容旧脚本的 `--threads 32/64/128/256` 参数仍可用，但一键修补不自动改档位。离线输出会先完成校验再写入；不修改输入文件、系统安装或注册表。无备份时，标准补丁文件也能反向还原。

## 验证与范围

v1.0.0 的本地限速测试曾完成 256 连接，但在真实 OSS 下载中发现过崩溃，因此旧版“稳定 256”的结论不再适用。

v1.1.0 修复了详情与进度图中的固定 32 项缓存、详情编号的文本排序、连接池过早释放和分配失败时的容量处理；同时扩展原本只有 128 项的网络连接表及全部读写引用，解决第 129～256 条连接一直等待的问题。内部保留 512 个槽位，只提供最高 256 的配置选项；预留槽位不会显示成 512 行。

连接数设置是任务的上限。详情随任务当前启用的连接数增减；服务器限制、初始化和下载收尾都可能使它暂时少于设置值。512 档位不受支持。单个链接的结果不代表所有服务器和运行环境。

本轮测试结果见 [下载测试记录](docs/VALIDATION.md)。

## 文件识别

| 文件 | SHA-256 |
| --- | --- |
| 受支持原版，6,326,784 字节 | `FDF7E1E59FC6948549F89E9BA3FD3968716B4954B5560F0FBCEC5104836825B4` |
| v1.0.0 标准补丁，可直接升级 | `20F5FB5AA6887672C6B70328C0006AF3C56B3848F5BDCAED3B68ECB4F31FB6FB` |
| v1.1.0 输出，6,343,168 字节 | `0692C4CACA70848458953188386DFEC2B0FCB3458FAB21A5711902AD579DABCD` |

补丁会改变 IDM 文件的数字签名。发行物只包含修补器和字节差异数据，不包含完整 IDM 程序。

## 构建与检查

Windows + .NET SDK 10：

```powershell
.\build.ps1
python tools/test_patch.py --exe release/win-x64/IdmConnectPatch.exe --original <本地原版IDMan.exe>
python tools/test_native_patch.py --patched <本地候选文件>
python tools/test_fdsets.py --original <本地原版IDMan.exe> --patched <本地候选文件>
```

重新生成原生补丁需要 Python 的 `pefile`、`capstone`、`keystone-engine`：

```text
python tools/build_native_patch.py --original <本地原版> --out <本地候选文件>
python tools/extract_patch.py --original <本地原版> --patched <本地候选文件> --out src/IdmConnectPatch/PatchData.g.cs
```

源码与实现说明见 [TECHNICAL.md](docs/TECHNICAL.md)。本地参考程序、下载和日志放在被忽略的 `_research/` 中。

本项目是非官方补丁，与 Tonec Inc. 无关。原始 IDM 的版权属于其权利人。
