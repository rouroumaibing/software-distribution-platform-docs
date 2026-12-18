> **来源**：[CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) · §9 视觉设计系统（双主题）
> **拆分说明**：原文 1686 行按章节拆分归档至 `console/features/`，**章节号与原文一致**，外部引用「CONSOLE-UI-DESIGN §N.x」仍有效（章节→文件映射见原文档 §0.4）。
> **铁律**：本文件**只追加**——新增修订轮次追加到文件尾，禁止改写历史段落；状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准，本文件只维护行为规格。

---

## 9. 视觉设计系统（双主题）

### 9.1 设计原则

| 原则 | 说明 |
| --- | --- |
| 单一调性 | 内容与导航**同一套令牌**；light 全浅、dark 全深，消除海军蓝割裂（P4） |
| 状态非纯色 | 状态 = 图标 + 文字 + 色，灰阶可辨（§8.1） |
| 结构先行 | 左栏 268 / 折叠 64 + 顶栏 56 + 全宽内容（三段式贯穿全站） |
| 密度可调 | 表格 13~14px；标题 24~28px；大数字 32px；脚注 12px |
| 克制动效 | 仅 hover / 选中 / 主题切换有 0.15s 过渡；不做装饰动画 |
| Apple 风格克制 | 仅必要处用阴影；列表/卡片用 1px hairline；背景留白克制 |

### 9.2 令牌（CSS 变量，`:root[data-theme]` 切换）

| Token | Light | Dark | 用途 |
| --- | --- | --- | --- |
| `--bg` | `#F5F5F7` | `#101216` | 画布底 |
| `--surface` | `#FFFFFF` | `#171A20` | 卡片/左栏 |
| `--surface-2` | `#FAFAFC` | `#1D2129` | 表头/hover |
| `--text` | `#1D1D1F` | `#E6E8EC` | 一级文字 |
| `--text-sub` | `#5F6368` | `#98A0AD` | 次级文字 |
| `--hairline` | `#E0E0E0` | `#262B34` | 描边 |
| `--accent` | `#0066CC` | `#4DA3FF` | 主操作/选中 |
| `--accent-soft` | `#E8F0FE` | `#12304D` | 选中底 |
| `--rail-bg` | `#FFFFFF` | `#141720` | 左栏底（**light 非海军蓝**） |

**色板命名（v2 沿用的语义名，保留以免引用断裂）**：Action Blue `#0066CC`（主操作/链接/选中/Running）、Ink `#1D1D1F`（一级文字/深色按钮）、Near-Black `#272729`（备选深色填充）、Parchment `#F5F5F7`（画布底色 → 即 `--bg`）、Hairline `#E0E0E0`、Sub Hairline `#F0F0F2`（表格行间分隔）。

### 9.3 字体

- 字体：Inter（数字/拉丁）+ Noto Sans SC（中文）。
- 字号阶（px）：12 caption / 13 small / 14 body / 17 subtitle / 24 / 28 title / 32 display。
- 标题字重 600（徽章 Inter Bold，标题 Noto Sans SC SemiBold）。

### 9.4 间距与圆角

- 间距：4 / 8 / 12 / 16 / 24 / 32。
- 圆角：药丸 9999 / 卡片 12 / 徽章 9999 / 图标按钮 8 / Tag chip 6。

### 9.5 组件形态

- 按钮：`Primary`（药丸/Action Blue/白字）/ `Dark`（药丸/Ink/白字）/ `Pearl`（矩形/白底 hairline/深字）；危险操作用 `Danger`（**白底描边**——surface 底 + `failed-fg` 红字 + 1px 红描边、圆角 10，非红底；依据 `tokens.css` `.btn-danger`。用于取消运行 / 审批拒绝 / 制品删除等破坏性确认）。
- 徽章：药丸 + 状态图标 + 文字（§8.1）。
- 顶部导航：56px 高 + 底部 hairline + 面包屑 + 右侧 搜索(⌘K) / 主题 / 灰阶 / 设计备注 / 头像。
- 左栏：268px（折叠 64px）+ `--rail-bg` 底 + 条目 36px 行高 + 选中项 `--accent-soft` 底 + `--accent` 字（**不用 3px 竖条**）。
- 分段控件（`seg`）：视图切换、状态筛选、四态演示共用同一形态。
- 树行（`tnode`）：服务/组件共用一套样式；展开箭头 + 状态点 + 标签 + 行内操作（hover 出现）；服务树与环境树共用。

### 9.6 主题机制

- `document.documentElement.dataset.theme = 'light' | 'dark'`；CSS 用 `:root` 与 `:root[data-theme='dark']` 覆盖。
- 默认：读 `localStorage` → 无则 `prefers-color-scheme`。
- 灰阶自检：原型内置"灰阶模式"开关（`filter: grayscale(1)`），一键验证 S4。

### 9.7 玻璃质感视觉层（桌面端）

**判端**：console 是桌面端应用——鼠标 / 触控板输入、宽视口多栏、左侧常驻导航；窄屏仅做响应式收缩，不作为移动端产品交付。因此采用桌面容器配方（连续侧栏 + 顶栏收口），不引入底部胶囊导航与拇指操作布局。

**四层材质分家（同 Z 轴组只保留一层透光玻璃）**

| 层 | 角色 | 落地位置 | 基线参数 |
| --- | --- | --- | --- |
| Z0 | 天光底 | `body` | 极淡冷光 / 暖光各一处（浓度 0.10–0.18）+ 1.8% 内联 SVG `feTurbulence` 纸纹；深色底近黑 + 极弱冷光 |
| Z1 | 安静阅读卡 | `.card` / `.btn-pearl` | 浅色 `rgba(255,255,255,.82)`、深色 `rgba(255,255,255,.05)`；单层 1px 微暗边 + 双层柔影；禁宽白 `inset` 塑料倒角 |
| Z2 | 毛玻璃托底 | 左栏 / 顶栏 / 通知与个人中心浮层 | 左栏 `blur(36px)` 一整片连续、顶栏 `blur(64px)` 视觉收口、浮层 `blur(32px)`；均带微噪点 |
| Z3 | 表镜玻璃控件 | `.lg-rim` / `.lg-btn`（搜索、主题、通知） | 静止近透明；1px 45° 亮棱靠 `mask-composite: exclude` 切出；仅 `pointermove` 写入 `--mx/--my` 后交互态追光 |

**禁玻璃叠玻璃**：顶栏本身已为 Z2，故 `.topbar .lg-btn` 关闭 `backdrop-filter`，只保留亮棱与追光；卡片内不叠第二层透光玻璃。全屏视觉主角控制在 1–3 处，其余卡片保持中性干净。

**桌面容器**：左栏 268px（折叠 64px）连续毛玻璃从顶到底，图标锁死 20×20 槽、所有文字左缘钉在同一垂线；顶栏 56px；主区 24px 内边距 + 1280px 限宽。选中项为胶囊高亮，不用 3px 竖条。

**排版与对齐**：四档字阶——主角数字 30px / 字重 400 / 行高 1.02 / `margin-left:-2px` 抵消字形留白、页标题 28px、正文 14px、辅助 11–12px；全局 `font-variant-numeric: tabular-nums`。4/8px 令牌 `--sp-1`…`--sp-8`（4 / 8 / 12 / 16 / 20 / 24 / 32）；组内紧（2–4px）< 行距（12px）< 卡外留白（16–24px）。控制台主角数字保持 30px 而非移动端大数字档，以维持 KPI 卡片四列并排的信息密度。

**安全底座**：`100dvh`、`viewport-fit=cover`、`overscroll-behavior: contain`、`-webkit-tap-highlight-color: transparent`、`:focus-visible` 2px 描边；`prefers-reduced-motion` 关闭装饰动效；`prefers-reduced-transparency` 关闭全部 `backdrop-filter` 并把 `--glass-*` 回退实底；图标统一内联 SVG 线宽 1.8，不用 Emoji；字体只用开源 Inter / Noto Sans SC，无外链字体；用户输入不拼 `innerHTML`。窄屏（≤768px）输入框字号提到 16px，避免触摸聚焦放大整页。

**事实源**：令牌与控件配方在 console 仓 `src/styles/tokens.css`，布局在 `src/layout/MainLayout.vue`；原型 `CONSOLE-UI-prototype.html` 为交互示意，与设计文档同为派生物，手改生成块（`// @sdp-contract BEGIN/END`）会被 `pnpm contract:check` 判 FAIL。

---

## 9.7-R1 玻璃质感视觉层修订（桌面端）

> 本节为 §9.7 的追加修订，按只追加铁律不改写原文；**与本节冲突之处以本节为准**。变更缘由与决策记录见 [CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) 变更历史。

**Z3 表镜控件的前景与底色**

| 令牌 | 亮色 | 暗色 | 说明 |
| --- | --- | --- | --- |
| `--glass-ctl-fg` | `--text-sub` | `--text` | 控件静止态前景；悬停统一升到 `--text`。暗底上次级灰与亮棱对比不足，故升到一级色 |
| `--glass-ctl-bg` | `rgba(255,255,255,.28)` | `rgba(255,255,255,.06)` | 控件底色为半透明；不透明实色会把 1px 亮棱衬成一圈描边，失去切割玻璃的通透感 |

**降低透明度的两条触发路径**（共用同一组回退值，任一成立即回退）

| 路径 | 判据 | 回退内容 |
| --- | --- | --- |
| 系统 | `@media (prefers-reduced-transparency: reduce)` | `--glass-*` 回实底、天光底与噪点移除、全部 `backdrop-filter` 关闭 |
| 用户 | `<html data-glass="off">`，存储键 `sdp.console.glass`，取值 `off` | 同上；入口在顶栏个人中心下拉的「玻璃透明效果」开关 |

首屏绘制前由 `index.html` 内联脚本按存储落 `data-glass`，与主题的防白闪同机制；运行时状态与切换动作在 `src/composables/useTheme.ts`，纯逻辑在 `src/utils/theme.ts`。

**间距令牌**：在 `--sp-1`…`--sp-8` 之外补充壳层组合令牌——`--shell-row` 36px（导航行高）、`--shell-pad-x` 12px、`--shell-pad-y` 8px、`--shell-gutter` 16px、`--shell-icon` 20px（图标槽）。壳层不再出现 9 / 11 / 14 / 22 / 28 这类非 4 倍数取值。

**主角数字**：32px / 字重 400 / 行高 1.02 / `margin-left:-2px` / 字距 `-0.03em`。字号取 §9.3 字号阶的 display 档（32），字重取轻量档——玻璃质感靠字号与留白建立层级，粗字重会把 KPI 卡压成黑块。本条取代 §9.7「30px」的表述。

**输入框防缩放判据**：按主输入方式判定而非视口宽度——`@media (pointer: coarse)` 下输入框字号提到 16px。触摸聚焦才触发页面缩放，窄桌面窗口不应被放大输入框，宽屏平板也不应被漏掉。本条取代 §9.7「窄屏 ≤768px」的表述。

**折叠按钮**：内联 SVG 双箭头，折叠态经 `scaleX(-1)` 镜像指向「展开」；图标槽与导航图标同为 20×20，共用一条垂线。

---
