> 🔗 **姊妹项目 / 双向互通说明**
> 本仓库是 **personal-pm 的 Python 本地原生桌面版**（Windows / macOS，完全离线）。
> 它与 Web 版 [personal-pm-web](https://github.com/leonjianghao1900/personal-pm-web) **功能一致**，
> 并共享**统一的数据库 Schema** 与**统一的 ZIP/JSON 导入导出契约**（见 [`docs/data-contract.md`](docs/data-contract.md)）：
> 桌面版导出的备份可直接导入 Web 版，Web 版导出的备份也可直接导入桌面版。
> 数据契约的变更需两端同步，详见契约文档中的协作流程。

# personal-pm-desktop

纯 Python 原生桌面版个人项目管理。数据保存在本机 SQLite，不启动本地 HTTP 服务，也不嵌入浏览器。

## 这是什么

面向单机离线使用的项目管理桌面应用。项目、任务、费用、收件箱和附件都按工作区隔离。账号在本地用邮箱和密码登录，密码以 PBKDF2-HMAC-SHA256 保存。

首次启动时，如果用户表为空，会打开初始管理员设置向导。之后由管理员创建工作区并分配普通用户。普通用户必须属于一个工作区。

业务界面与 Web 版对齐：总览、项目、任务、甘特图、费用、收件箱、设置，以及管理员专用的用户与工作区。M1 交付应用壳、离线认证、统一数据契约和备份/恢复面板。M2 补齐总览统计、项目与任务编辑、子任务、依赖、收件箱和本地附件。M3 补齐原生甘特图、费用与费用分类、四表 Excel 导出、用户与工作区管理、改密、空闲锁屏，以及仅在手动点击时才会联网的更新检查。

## 技术栈

- Python 3.12+
- PySide6 原生 Qt Widgets（`QtWidgets` / `QtGui` / `QtCore`）
- 本地 SQLite（WAL，外键开启）
- 附件保存在本机 `blobs/` 目录
- 备份格式：单工作区 JSON / ZIP（契约 v1–v3），以及桌面端之间迁移用的 full-instance 备份

## 本地开发

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pmdesktop
```

Windows 可将上述命令中的 `.venv/bin/` 换成 `.venv\Scripts\`。

数据目录默认是：

- Windows：`%APPDATA%\PersonalPMDesktop`
- macOS：`~/Library/Application Support/PersonalPMDesktop`
- Linux：`~/.local/share/PersonalPMDesktop`

可用环境变量 `PM_DATA_DIR` 或数据目录中的 `config.json` 覆盖。目录内包含 `pm.sqlite`、`blobs/`、`backups/` 和 `config.json`。

测试：

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/pytest
```

依赖审计：

```bash
.venv/bin/pip-audit
```

请勿把真实邮箱、密码、令牌、本机绝对路径或云账号 ID 写入仓库。测试夹具只使用虚构数据，例如 `admin@example.com` 与 `Demo Project`。

## 路线图

- **M1** 基础工程、统一数据契约、离线认证、PySide6 应用壳、备份/恢复
- **M2** 总览、项目、任务/子任务、依赖、收件箱、本地附件
- **M3** 原生甘特图、费用与费用分类、四表 Excel 导出、用户/工作区管理、改密、空闲锁屏、可选更新检查
- **M4** 安装包、体验打磨、与 Web 版的契约回归

数据契约见 [`docs/data-contract.md`](docs/data-contract.md)。
