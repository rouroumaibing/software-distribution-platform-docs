# FUNCTION-NAMING — 函数命名规则（跨仓编码约定）

> 横跨范围：hub / runner（Go）、console（TypeScript）、pytest + testkit（Python）。本文是函数命名的统一权威；各语言官方风格指南（PEP 8、Effective Go 等）与各仓既有约定为落地补充。

## 1. 核心原则

**名字要让人不看实现，就知道函数做什么。** 能用一句话说清函数的作用，再把这句话压缩成名字。

## 2. 命名内容

| 规则 | 要点 | 示例 |
|---|---|---|
| 动词开头 | 函数是"做事"的 | `sendEmail`、`calculateTax` |
| 准确具体 | 名字与行为一致，不多不少 | `removeDuplicateOrders`（不用 `processData`） |
| 揭示意图 | 说明"做什么"，不暴露"怎么做" | `sortUsersByAge`（不用 `sortUsersWithBubbleSort`） |
| 用业务语言 | 使用团队和需求方都懂的词 | `checkout`、`approveRefundRequest` |
| 体现副作用 | 额外行为要写进名字 | `getOrCreateUser` |
| 布尔函数像判断句 | 用 `is` / `has` / `can` 开头 | `isEmpty()`、`hasPermission()` |

## 3. 词汇与一致性

- **一个概念一个词**：全项目统一用 `get` 或 `fetch`，`delete` 或 `remove`，不要混用。
- **常用约定**：
  - `getX`：直接取值，开销小
  - `fetchX`：涉及网络/IO
  - `findX`：可能找不到
  - `toX`：类型转换
- **不要误导**：名字里写 `List`、`Map`，类型就要真的是。
- **概念先行**：命名歧义先查仓根 `TERMINOLOGY.md`（规范用词表 + 全限定名约定）——"用业务语言"以术语表为准，不凭直觉选词；术语表未收录的新概念，先在术语表登记再命名。

## 4. 长度与形式

- 长度与作用域匹配：局部小函数可短，全局函数应完整。
- 不乱缩写，只用通用缩写（`id`、`url`、`http`）。
- 要可读、可发音、可搜索。
- 避免否定式命名（`isNotValid`）。

## 5. 命名格式（按语言约定）

| 格式 | 示例 | 本仓映射 |
|---|---|---|
| camelCase | `getUserName` | console（TypeScript） |
| PascalCase | `GetUserName` | hub / runner（Go 导出函数；非导出用 camelCase） |
| snake_case | `get_user_name` | pytest / testkit（Python） |

原则：优先遵循语言官方风格指南（如 PEP 8），其次遵循项目已有约定，并用 linter / formatter 自动检查（本仓质量门已内置：Go `gofmt`、console ESLint、Python `ruff`）。

## 6. 数据字段命名（三槽位）

借鉴 ISO/IEC 11179-5 的数据元素命名法：字段名拆三个槽位 **`<对象>_<特性>_<表示>`**，表示术语用固定后缀词表。适用于 DB 列名、API/JSON 字段、配置键。

| 槽位 | 说明 | 示例 |
|---|---|---|
| 对象 | 字段描述的主体 | `pipeline`、`user`、`artifact` |
| 特性 | 主体的哪个属性 | `name`、`status`、`owner` |
| 表示 | 数据形态（固定词表） | `pipeline_run_count`（计数）、`env_created_at`（时间）、`repo_total_size`（总量） |

常用表示后缀：`_id`（标识符）、`_count`（数量）、`_at` / `_dt`（时间点）、`_name`（名称）、`_flag` / `_is_xxx`（布尔）、`_bytes` / `_size`（容量）、`_url`（地址）。表示术语让类型一眼可判，与 §3 "不要误导"同源。

## 7. 要避免的

- 含糊词：`doSomething`、`handle`、`manage`、`Data`、`Info`、`Util`
- 名字里带 `And`（如 `validateAndSave`），通常说明职责不单一，应拆分
- 靠注释来解释名字，说明名字没起好

## 8. 快速自检

1. 新同事不看实现，能猜对函数做什么吗？
2. 名字和实际行为完全一致吗？
3. 调用处读起来通顺吗？如 `user.hasPermission("admin")`
4. 名字里有含糊词或 `And` 吗？有就重新审视职责。

## 变更历史

| 日期 | 变更内容 | 原因 |
| --- | --- | --- |
| 2026-12-04 | 初始版本：核心原则 / 命名内容 / 词汇与一致性 / 长度与形式 / 语言格式（含三仓映射）/ 要避免的 / 快速自检 | 团队函数命名约定沉淀为 shared 权威文档（用户提供的规则总结整体入住） |
| 2026-12-04 | §3 增术语表联动（命名歧义先查 TERMINOLOGY.md，新概念先登记再命名）；新增 §6 数据字段三槽位（ISO/IEC 11179-5 的 `<对象>_<特性>_<表示>` 与表示后缀词表），§6→§7、§7→§8 顺延 | 跨领域调研（术语学 ISO 704 / 数据工程 11179-5 / 化学 IUPAC / 医学禁用清单 / 林奈法）收敛的三层最优解中，补齐概念查表与规则层两个低成本增量 |
