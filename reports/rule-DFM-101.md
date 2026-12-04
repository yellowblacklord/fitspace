# 规则 01：DFM-101 端到端打通

日期：2026-12-04 · 状态：**规则 → 检测器 → 评估器 → finding → 报告，全链路跑通**

---

## 1. 证明了什么

规则不再是一段 JSON 文本，而是可执行物：

```
spec/checks/draft/DFM-101.json
        │  detector: hole.detect
        ▼
   features（孔：D / 深度 / 盲通 / 轴线）
        │  evaluator: deep_hole_ratio
        ▼
   findings（L/D 超限 + 测量值 + 阈值 + 出处）
        │
        ▼
   out/findings/DFM-101/{bad,ok}.findings.json + .report.md
```

## 2. 实测

| 用例 | 输入 | 期望 | 实测 |
|---|---|---|---|
| 违规 | D8 × 90mm 盲孔（L/D=11.25） | 1 条 | ✅ 1 条 |
| 合格 | D8 × 30mm（L/D=3.75） | 0 条 | ✅ 0 条 |
| 工艺豁免 | 违规件 + `has_deep_hole_note=true` | 0 条 | ✅ 0 条 |

finding 长这样：

```json
{"rule":"DFM-101","feature_id":"hole_0","severity":"major",
 "message":"盲孔长径比 11.25 超限（D=8.0mm, L=90.0mm, 限 8.0）",
 "measured":{"diameter_mm":8.0,"depth_mm":90.0,"ld_ratio":11.25},
 "threshold":{"ld_limit":8.0,"rule_text":"盲孔且 L/D ≥ 8 …"},
 "evidence":{"source":{...},"counterexample":"45 钢板上一根 φ8、深 90mm 的盲孔…"}}
```

## 3. 新增文件

| 文件 | 作用 |
|---|---|
| `src/fitspace/findings.py` | Finding 契约（规则 id / 特征 / 测量 / 阈值 / 出处） |
| `src/fitspace/evaluators.py` | 评估器注册表 + `deep_hole_ratio` |
| `scripts/make_sample.py` | 参数化生成正反样例（OCP 图元 + 布尔） |
| `scripts/check_rule.py` | 单规则执行器（含 `--expect` CI 模式） |
| `scripts/ci_rules.py` | 批量 CI：违规必中、合格为零 |
| `samples/DFM-101/{bad,ok}.step` | 样例 |

## 4. 设计决定

1. **阈值写在规则里，不写在代码里**——evaluator 从 `rule` 读 `verdict` 与 severity。
2. **上下文单独传入**（`--ctx`）——"图纸有没有标注啄钻"这种信息检测器拿不到，由调用方给。
3. **finding 必须带出处与反例**——报告里的每一句都能追到书。

## 5. 还差什么才算"可发布"

| 门禁 | 状态 |
|---|---|
| 格式校验 | ✅ |
| 正反样例 | ✅ |
| 违规必中 | ✅ |
| 合格为零 | ✅ |
| **人工看 3 个真实案例，误报 ≤5%** | ❌ 未做 |
| 有出处 | ✅（但 L/D 阈值标了"未核对"） |

**所以它仍是 draft**：机制通了，真实世界精度没验。

## 6. 下一步

按同一骨架复制到下一条规则，优先选**不需要新检测器**的：

| 候选 | 依赖 | 成本 |
|---|---|---|
| DFA-209（可抓取尺寸 >15mm / >2mm） | `dims.bbox`（极简） | 半天 |
| DFM-103（孔边距） | `boundary.distance` | 1~2 天 |
| DFA-204（倒角 0.1D / <45°） | `chamfer.detect` | 2 天 |

建议先做 **DFA-209**：它能立刻验证"评估器不依赖孔检测器"这条通用性，成本最低。
