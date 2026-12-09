# 契约 gate 漏检回流（harness 审计 ↔ 契约 gate 的桥）

## 为什么需要这座桥

平台有两套独立治理机制：

| 机制 | 管什么 | 漏检闭环 |
| --- | --- | --- |
| 契约 gate（console contract-sync / hub swagger-check + protocol-contract / runner check-crds） | 契约事实源与生成物一致性 | **原本没有**——gate 没抓到的漂移只会一直漏 |
| harness 审计（各仓 `governance/`） | AI 改动行为与验证举证 | 有：`miss-log.md` 的 `miss_to_rule` / `bug_finder_replay` 两条转化路径 |

harness 的采纳边界只认 `required_rules` 里的登记表规则，契约 gate 不在其中——它的漏检不会自动进入审计闭环。本文件定义显式桥接：**契约 gate 的漏检，按下面的映射写进对应仓的 `governance/miss-log.md`**，让 A 的闭环覆盖 B。

## 回流映射

契约 gate 漏检分三类，按类进不同的 miss-log 段：

| 漏检类型 | 例子 | 进 miss-log 哪段 | 转化动作 |
| --- | --- | --- | --- |
| gate 自身盲区 | 生成器解析不了的写法让漂移绕过检查 | `miss_to_rule.entries` | 同型 ≥2 次 + ≥2/3 finder 漏检 → 转成 `REVIEW.md` 可判定条目（人审批准） |
| 已知事故未被 gate 拦截 | 契约漂移进主干但 CI 全绿 | `bug_finder_replay.entries` | 3 finder 回放该事故，≥2 命中算可检测；未达标拆小 diff 或补 gate 规则 |
| 规则过期 | 某 gate 规则连续两季度零命中且被常驻门覆盖 | `prune.entries` | 季度清理触发 |

## 记录格式

每条回流条目至少包含：`gate`（哪个契约 gate）、`case`（漏检场景）、`severity`、`evidence`（commit / CI 输出路径）、`decision`（待采纳 / 已转 REVIEW / 已清理）。`status=pending` 表示尚需在组织侧执行。

## 边界

- 本文件只定义桥接规则，**不复制** harness 的阈值（阈值在各仓 `governance/miss-log.md`）或契约 gate 的实现（在各仓脚本）。
- 契约 gate 发现缺口时仍由工程侧先修（fail-closed），回流是为了让同类漏检下次被更早发现，不替代即时修复。
- harness 审计者保持"只报不改"：回流条目是给人的建议，是否转成强制规则由人决定。
