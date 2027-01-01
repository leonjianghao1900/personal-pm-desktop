> 🔗 **姊妹项目 / 双向互通说明**
> 本仓库是 **应龙桌面（Yinglong）**，应龙（Yinglong）的 Python 本地原生桌面版（Windows / macOS，完全离线）。
> 它与 Web 版 **[应龙·云](https://github.com/leonjianghao1900/personal-pm-web)** **功能一致**，
> 并共享**统一的数据库 Schema** 与**统一的 ZIP/JSON 导入导出契约**（见 [`docs/data-contract.md`](docs/data-contract.md)）：
> 应龙桌面导出的备份可直接导入应龙·云，应龙·云导出的备份也可直接导入应龙桌面。
> 数据契约的变更需两端同步，详见契约文档中的协作流程。

# 应龙桌面（Yinglong）

<p align="left">
  <img src="src/pmdesktop/assets/icons/yinglong-256.png" alt="应龙桌面" width="96" height="96" />
</p>

纯 Python 原生桌面版个人项目管理。数据保存在本机 SQLite，不启动本地 HTTP 服务，也不嵌入浏览器。仓库名仍为 `personal-pm-desktop`，命令行入口仍为 `pmdesktop`，默认数据目录保持不变，以便已有本地数据与备份契约完全兼容。

## 这是什么

面向单机离线使用的项目管理桌面应用。项目、任务、费用、收件箱和附件都按工作区隔离。账号在本地用邮箱和密码登录，密码以 PBKDF2-HMAC-SHA256 保存。

首次启动时，如果用户表为空，会打开初始管理员设置向导。之后由管理员创建工作区并分配普通用户。普通用户必须属于一个工作区。

业务界面与 Web 版对齐：总览、项目、任务、甘特图、费用、收件箱、设置，以及管理员专用的用户与工作区。M1 交付应用壳、离线认证、统一数据契约和备份/恢复面板。M2 补齐总览统计、项目与任务编辑、子任务、依赖、收件箱和本地附件。M3 补齐原生甘特图、费用与费用分类、四表 Excel 导出、用户与工作区管理、改密、空闲锁屏，以及仅在手动点击时才会联网的更新检查。M4 交付 Windows / macOS 安装包、GitHub Release 流水线，以及端到端验收测试。

## 技术栈

- Python 3.12+
- PySide6 原生 Qt Widgets（`QtWidgets` / `QtGui` / `QtCore`）
- 本地 SQLite（WAL，外键开启）
- 附件保存在本机 `blobs/` 目录
- 备份格式：单工作区 JSON / ZIP（契约 v1–v3），以及桌面端之间迁移用的 full-instance 备份

## 安装（Windows）

从 [GitHub Releases](https://github.com/leonjianghao1900/personal-pm-desktop/releases) 下载对应版本：

1. **安装包**：运行 `Yinglong-Setup-<version>.exe`。安装程序按当前用户安装（无需管理员权限），默认目录为 `%LOCALAPPDATA%\Yinglong`，开始菜单和桌面快捷方式显示「应龙桌面」。可选勾选桌面快捷方式。卸载程序会移除已安装文件。
2. **便携版**：下载 `Yinglong-<version>-windows-x64.zip`，解压后运行 `Yinglong.exe`。

应用数据默认写在 `%APPDATA%\PersonalPMDesktop`，与安装目录分开，因此从 v1.0.0（`PersonalPMDesktop`）升级后仍会读到原有数据。卸载安装包不会自动删除该数据目录。

从 v1.0.0 覆盖升级：新安装包沿用原来的 Inno Setup `AppId`。安装时会卸掉旧的 `PersonalPMDesktop` 程序文件、快捷方式和 `%LOCALAPPDATA%\PersonalPMDesktop` 安装目录，然后安装到 `%LOCALAPPDATA%\Yinglong`。用户数据目录 `%APPDATA%\PersonalPMDesktop` 不会被删除。

当前 Windows 构建未做代码签名。若 SmartScreen 提示，请确认文件来自本仓库的 Release 页面后再继续。

## 安装（macOS）

从 Releases 下载与芯片匹配的磁盘映像：

- Apple Silicon：`Yinglong-<version>-macos-arm64.dmg`
- Intel：`Yinglong-<version>-macos-x86_64.dmg`

打开 `.dmg` 后，把 `Yinglong.app` 拖到 `Applications`（应用程序）文件夹。窗口标题显示「应龙桌面」。

若你以前安装过 v1.0.0，可以把应用程序文件夹里的 `PersonalPMDesktop.app` 删掉，再放入 `Yinglong.app`。数据仍在 `~/Library/Application Support/PersonalPMDesktop`，删除旧应用不会影响本地项目数据。

当前 macOS 构建未做 Apple 公证 / 签名。首次打开时 Gatekeeper 可能拦截，可用下面任一方式启动：

1. 在 Finder 中对 `Yinglong.app` **右键点「打开」**，再在对话框中确认打开。
2. 打开 **系统设置 → 隐私与安全性**，在安全性提示中选择 **仍要打开**。
3. 若提示“已损坏，无法打开”，可在终端执行：

```bash
xattr -dr com.apple.quarantine /Applications/Yinglong.app
```

然后再从启动台或应用程序文件夹打开。应用数据默认写在 `~/Library/Application Support/PersonalPMDesktop`。

## 本地开发

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pmdesktop
```

Windows 可将上述命令中的 `.venv/bin/` 换成 `.venv\Scripts\`。

无界面冒烟检查（源码或冻结后的二进制均可）：

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pmdesktop --smoke-test --data-dir /tmp/pmdesktop-smoke
```

数据目录默认是：

- Windows：`%APPDATA%\PersonalPMDesktop`
- macOS：`~/Library/Application Support/PersonalPMDesktop`
- Linux：`~/.local/share/PersonalPMDesktop`

可用环境变量 `PM_DATA_DIR`、命令行 `--data-dir`，或数据目录中的 `config.json` 覆盖。目录内包含 `pm.sqlite`、`blobs/`、`backups/` 和 `config.json`。

测试：

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/pytest
```

依赖审计：

```bash
.venv/bin/pip-audit
```

请勿把真实邮箱、密码、令牌、本机绝对路径或云账号 ID 写入仓库。测试夹具只使用虚构数据，例如 `admin@example.com` 与 `Demo Project`。

## 本地打包

需要 Python 3.12+。先安装打包依赖，再调用辅助脚本：

```bash
.venv/bin/pip install -e ".[packaging]"
.venv/bin/python packaging/build.py
```

- Windows：生成 `dist/Yinglong/Yinglong.exe`。安装 [Inno Setup 6](https://jrsoftware.org/isinfo.php) 后执行  
  `ISCC /DMyAppVersion=<version> packaging\installer.iss`  
  得到 `dist/Yinglong-Setup-<version>.exe`。
- macOS：生成 `dist/Yinglong.app`，再执行  
  `PM_VERSION=<version> bash packaging/build_dmg.sh`  
  得到 `dist/Yinglong-<version>-macos-<arch>.dmg`。

打包完成后可用冻结二进制做同样的冒烟检查：

```bash
# Windows
set QT_QPA_PLATFORM=offscreen
dist\Yinglong\Yinglong.exe --smoke-test --data-dir %TEMP%\pmdesktop-smoke

# macOS
QT_QPA_PLATFORM=offscreen dist/Yinglong.app/Contents/MacOS/Yinglong --smoke-test --data-dir /tmp/pmdesktop-smoke
```

## GitHub Release 流程

`.github/workflows/build-release.yml` 会在 Pull Request、推送到 `main`、推送 `v*` 标签以及手动触发时运行：

1. `security-and-test`：pytest、gitleaks、pip-audit
2. `windows-build`：PyInstaller、`--smoke-test`、便携 zip、Inno Setup 安装包
3. `macos-arm64-build`：Apple Silicon `.app`、冒烟检查、`.dmg`
4. `macos-x86_64-build`：Intel `.app`、冒烟检查、`.dmg`
5. `release`：仅在 `v*` 标签上运行；下载全部产物，生成 `SHA256SUMS.txt`，并发布 GitHub Release

发布新版本：

```bash
git tag v1.1.1
git push origin v1.1.1
```

请保证标签版本与 `pyproject.toml` / `src/pmdesktop/__init__.py` 中的版本一致。现有 `.github/workflows/ci.yml` 仍会在 PR 与 `main` 上运行测试和安全检查。

## 路线图

- **M1** 基础工程、统一数据契约、离线认证、PySide6 应用壳、备份/恢复
- **M2** 总览、项目、任务/子任务、依赖、收件箱、本地附件
- **M3** 原生甘特图、费用与费用分类、四表 Excel 导出、用户/工作区管理、改密、空闲锁屏、可选更新检查
- **M4** Windows / macOS 安装包、GitHub Release 流水线、端到端验收测试

数据契约见 [`docs/data-contract.md`](docs/data-contract.md)。

界面改版说明见 [`docs/ui-v1.1-design.md`](docs/ui-v1.1-design.md)。导航图标使用 Lucide（ISC），见 [`NOTICE`](NOTICE)。
