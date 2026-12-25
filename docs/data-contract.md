# 统一数据契约（personal-pm-desktop ↔ personal-pm-web）

本文档定义桌面版与 Web 版共享的 SQLite Schema、单工作区 ZIP/JSON 备份格式，以及契约变更的协作流程。两端必须保持可双向导入导出。

当前契约：

- Schema 版本：`1`
- 单工作区备份版本：导出为 `3`，导入兼容 `1`、`2`、`3`
- JSON Schema：[`docs/contract/backup-v3.schema.json`](contract/backup-v3.schema.json)
- 建表 SQL：[`migrations/0001_init.sql`](../migrations/0001_init.sql)

## 1. 十张表

| 表 | 作用 |
| --- | --- |
| `schema_migrations` | 已应用的 schema 版本 |
| `workspaces` | 工作区 |
| `users` | 本地账号（不进入单工作区备份） |
| `projects` | 项目 |
| `tasks` | 任务 / 子任务 / 里程碑 |
| `task_dependencies` | 任务依赖 |
| `cost_categories` | 费用类别 |
| `costs` | 费用 |
| `inbox_items` | 收件箱 |
| `attachments` | 附件元数据 |

七张业务表都包含：

```sql
workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE
```

外键约定：

- `users.workspace_id` → `workspaces(id)` `ON DELETE SET NULL`
- `tasks.project_id` → `projects(id)` `ON DELETE CASCADE`
- `tasks.parent_id` → `tasks(id)` `ON DELETE CASCADE`
- `task_dependencies.predecessor_id` / `successor_id` → `tasks(id)` `ON DELETE CASCADE`
- `costs.project_id` → `projects(id)` `ON DELETE CASCADE`
- `costs.task_id` → `tasks(id)` `ON DELETE SET NULL`
- `inbox_items.project_id` → `projects(id)` `ON DELETE SET NULL`
- `inbox_items.promoted_task_id` → `tasks(id)` `ON DELETE SET NULL`

所有业务查询必须带 `workspace_id` 过滤。其他工作区的记录一律视为不存在。

时间戳使用 UTC 文本，格式 `YYYY-MM-DDTHH:MM:SS`（19 个字符）。日期使用 `YYYY-MM-DD`。

## 2. 单工作区交换格式（Web 互通）

这是桌面版与 Web 版互导的唯一格式。一个备份只描述一个工作区。

### 2.1 JSON 顶层

导出 v3 时至少包含：

```json
{
  "version": 3,
  "schema_version": 1,
  "exported_at": "2026-01-01T00:00:00Z",
  "workspace_name": "Demo Workspace",
  "generator": "personal-pm-desktop/0.1.0",
  "projects": [],
  "tasks": [],
  "task_dependencies": [],
  "cost_categories": [],
  "costs": [],
  "inbox_items": [],
  "attachments": []
}
```

规则：

- 导出行必须省略 `workspace_id`
- 备份不得包含 `users` 或 `workspaces` 表数据
- Web 版导出可以没有 `schema_version` / `generator`；桌面版导入时忽略未知顶层字段
- `kind: "full-instance"` 不是单工作区备份，Web 互通导入必须拒绝

### 2.2 ZIP 布局

```
backup.json
attachments/<entity_type>/<entity_id>/<32-hex>.<ext>
```

只打包数据库中引用到的附件。`stored_path` 在库中保存为 `attachments/<entity_type>/<entity_id>/<32-hex>.<ext>`。Web 版本地/R2 对象键可能带 `ws/<workspace_id>/` 前缀，该前缀不属于交换路径。

### 2.3 导入规则

1. 接受 `version` 为 1、2、3。`version > 3` 时返回明确的升级错误，提示先升级应用。
2. v1 费用若缺少 `name`，依次回退到 `description`、`category`。
3. 导入时去掉 `stored_path` 开头的 `ws/<id>/`。在 ZIP 中依次尝试：原始/`清洗后` 的 `stored_path`、`attachments/<stripped>`、`<stripped>`。
4. 拒绝路径穿越：`..`、绝对路径、空路径段。
5. 校验：表内 id 不重复；外键有效；`tasks.parent_id` 与 `task_dependencies` 无环；`amount > 0`；`0 <= progress <= 100`。
6. 非法 `status` / `priority` 归一到默认值。日期时间字符串截断到 19 个字符。
7. 工作区级原子恢复：
   - 先自动导出目标工作区的回滚 ZIP
   - 在单个 SQLite 事务中只删除目标工作区的业务行
   - 插入导入行时，按整库每张表 `MAX(id) + 1` 重映射 id
   - 同步更新 `project_id`、`parent_id`、`predecessor_id`、`successor_id`、`task_id`、`promoted_task_id`、`entity_id`
   - `stored_path` 保持不变
8. 支持导入到新建工作区。
9. 桌面版接受最大 500MB 的 ZIP。单工作区导出若超过 100MB（Web 上限），返回非致命警告标志。

## 3. 可选 Full-Instance 备份

`kind: "full-instance"` 仅用于桌面到桌面迁移，与 Web 互通备份严格区分。

内容包括：

- 全部工作区及其七张业务表
- 无密码用户清单：`email`、`display_name`、`role`、`workspace_name`
- 附件文件

禁止包含 `password_hash`。恢复后用户需由管理员重新设置密码（`must_rotate_password = 1`）。

## 4. 协作流程

Schema 或备份契约变更必须两端同步：

1. 先在一端起草契约 PR，更新 `docs/data-contract.md`、JSON Schema，以及（如有）`migrations/000N_*.sql`。
2. 在 PR 说明中写明：schema 版本、备份 `version`、是否破坏旧备份、另一端需要的对应改动。
3. 另一仓库跟进对等 PR，使用同一组合成夹具做导入导出往返。
4. 两端测试都通过后，再合并。禁止只改一端就发布会写出对方无法读取的备份。
5. 新增字段应保持向后兼容：旧备份缺字段时使用默认值；新导出仍能被尚未升级的一端忽略未知字段。
6. 提升备份 `version` 或 schema 版本时，导入端必须继续读取旧版本，并对过高版本给出升级错误。

夹具只使用虚构数据，例如 `admin@example.com`、`Demo Project`。
