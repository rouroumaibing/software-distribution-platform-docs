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

## 6. 要避免的

- 含糊词：`doSomething`、`handle`、`manage`、`Data`、`Info`、`Util`
- 名字里带 `And`（如 `validateAndSave`），通常说明职责不单一，应拆分
- 靠注释来解释名字，说明名字没起好

## 7. 快速自检

1. 新同事不看实现，能猜对函数做什么吗？
2. 名字和实际行为完全一致吗？
3. 调用处读起来通顺吗？如 `user.hasPermission("admin")`
4. 名字里有含糊词或 `And` 吗？有就重新审视职责。

## 变更历史

| 日期 | 变更内容 | 原因 |
| --- | --- | --- |
| 2026-12-04 | 初始版本：核心原则 / 命名内容 / 词汇与一致性 / 长度与形式 / 语言格式（含三仓映射）/ 要避免的 / 快速自检 | 团队函数命名约定沉淀为 shared 权威文档（用户提供的规则总结整体入住） |
