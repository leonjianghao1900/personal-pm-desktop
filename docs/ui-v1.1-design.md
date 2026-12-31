# 应龙桌面 v1.1 视觉方案

面向 macOS / Windows 的原生 Qt Widgets 界面。目标是接近系统应用的层级、留白和材质，同时保持离线与现有数据契约不变。

## 配色 token

| Token | 浅色 | 深色 |
| --- | --- | --- |
| 页面背景 `bg` | `#f5f5f7` | `#1c1c1e` |
| 卡片 `card` | `#ffffff` | `#2c2c2e` |
| 侧边栏 `sidebar` | `#ececf1` | `#242426` |
| 主文字 `text` | `#1d1d1f` | `#f5f5f7` |
| 次要文字 `text_secondary` | `#6e6e73` | `#98989d` |
| 强调色 `accent` | `#0071e3` | `#0a84ff` |
| 选中胶囊 `accent_soft` | `rgba(0,113,227,0.14)` | `rgba(10,132,255,0.22)` |
| 边框 `border` | `#d2d2d7` | `#3a3a3c` |
| 周末弱化 `weekend` | `#8e8e93` | `#8e8e93` |

实现见 `src/pmdesktop/ui/tokens.py` 与 `src/pmdesktop/ui/themes/*.qss`。

## 字体与字号

系统字体栈：`SF Pro Text` / `PingFang SC` / `Noto Sans CJK SC` / `Segoe UI`。

| 层级 | 字号 | 字重 |
| --- | --- | --- |
| 页面标题 | 28px | 700 |
| 分区标题 | 17px | 650 |
| 正文 | 13px | 400–600 |
| 辅助 / 卡片标签 | 12px | 500 |
| 统计数值 | 28px | 700 |

## 间距、圆角、阴影

- 间距刻度：4 / 8 / 12 / 16 / 24 / 32
- 页面内边距：28×24
- 圆角：按钮 10，导航胶囊 12，卡片 14
- 阴影：浅色 `0 8px 32px rgba(0,0,0,0.08)`；深色提高不透明度。Qt Widgets 以边框和半透明底模拟层次。

## 图标

导航使用 Lucide 线性 SVG（ISC）。颜色随主题切换：默认次要色，选中为强调色。许可证见 `third_party/lucide/LICENSE` 与根目录 `NOTICE`。

九项：总览 `layout-dashboard`、项目 `folder-kanban`、任务 `list-todo`、甘特图 `chart-gantt`、费用 `wallet`、收件箱 `inbox`、设置 `settings`、用户 `users`、工作区 `building-2`。

## 窗口与材质

- 去掉独立顶栏。账号入口改为侧边栏底部「圆形首字母头像 + 名称」菜单，内含切换工作区、主题、锁屏、退出。
- macOS：透明标题栏 + full-size content view，侧边栏尝试 `NSVisualEffectView` vibrancy。
- Windows 11：`DwmSetWindowAttribute` 请求 Mica，失败再试 Acrylic。
- 不支持或失败时回退为 token 纯色。离屏渲染无法呈现原生毛玻璃。

## 主要页面

- **总览**：四张干净统计卡片；自绘月历（无粗网格、今天为圆形高亮、任务色条）；项目进度卡片；费用趋势空状态「还没有费用记录」。
- **项目 / 任务 / 费用 / 收件箱 / 用户 / 工作区**：统一页标题、工具条按钮层级（主 / 次 / 文字）和表格圆角。
- **甘特图**：时间轴颜色跟随主题。
- **设置**：关于、密码、锁屏、更新、分类、备份分区，内容可滚动。
- **登录 / 初始化向导**：加大留白与圆角输入框。

## 按钮层级

1. 主按钮：强调色填充  
2. 次按钮：中性填充 `SecondaryButton`  
3. 文字按钮：`TextButton`  

均含 hover / pressed。
