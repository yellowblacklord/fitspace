# P1 · 题目 v0（含违例注入）

- 条文集：`cn-gb50016-2018.v0.1`
- 场景：7 个（6 合成 + 1 真实 Duplex）
- 题目：**101 条**，族分布 {'C1a': 42, 'C1b': 24, 'X1': 35}
- C1a 正负：是 18 / 否 24

> 注：这是**开发集**，答案随题目一起给出。公开集会剥离 `answer`，只留 `verifier`。

## 1. 变体表

| 场景 | 变体 | 改动 | 基线违例 | 改后违例 | 新增 |
|---|---|---|---:|---:|---:|
| v1 | base | 原样 | 0 | 0 | 0 |
| v1 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v1 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v1 | block_exit | 封掉出口 door:EXIT1 | 0 | 4 | 4 |
| v1 | narrow_door | door:D1 净宽 850 → 750 | 0 | 1 | 1 |
| v1 | widen_door | door:D1 净宽 850 → 950 | 0 | 0 | 0 |
| v2 | base | 原样 | 0 | 0 | 0 |
| v2 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v2 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v2 | block_exit | 封掉出口 door:EXIT1 | 0 | 4 | 4 |
| v2 | narrow_door | door:D1 净宽 1000 → 750 | 0 | 1 | 1 |
| v2 | widen_door | door:D1 净宽 1000 → 1100 | 0 | 0 | 0 |
| v3 | base | 原样 | 0 | 0 | 0 |
| v3 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v3 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v3 | block_exit | 封掉出口 door:EXIT1 | 0 | 3 | 3 |
| v3 | narrow_door | door:D1 净宽 800 → 750 | 0 | 1 | 1 |
| v3 | widen_door | door:D1 净宽 800 → 900 | 0 | 0 | 0 |
| v4 | base | 原样 | 0 | 0 | 0 |
| v4 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v4 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v4 | block_exit | 封掉出口 door:EXIT1 | 0 | 7 | 7 |
| v4 | narrow_door | door:DS1 净宽 800 → 750 | 0 | 1 | 1 |
| v4 | widen_door | door:DS1 净宽 800 → 900 | 0 | 0 | 0 |
| v5 | base | 原样 | 0 | 0 | 0 |
| v5 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v5 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v5 | block_exit | 封掉出口 door:EXIT1 | 0 | 6 | 6 |
| v5 | narrow_door | door:D1 净宽 850 → 750 | 0 | 1 | 1 |
| v5 | widen_door | door:D1 净宽 850 → 950 | 0 | 0 | 0 |
| v6 | base | 原样 | 0 | 0 | 0 |
| v6 | narrow_exit | door:EXIT1 净宽 1200 → 850 | 0 | 1 | 1 |
| v6 | widen_exit | door:EXIT1 净宽 1200 → 1300 | 0 | 0 | 0 |
| v6 | block_exit | 封掉出口 door:EXIT1 | 0 | 4 | 4 |
| v6 | narrow_door | door:D1 净宽 1200 → 750 | 0 | 1 | 1 |
| v6 | widen_door | door:D1 净宽 1200 → 1300 | 0 | 0 | 0 |
| duplex | base | 原样 | 4 | 4 | 0 |
| duplex | narrow_exit | door:d05 净宽 813 → 463 | 4 | 5 | 1 |
| duplex | widen_exit | door:d05 净宽 813 → 913 | 4 | 3 | 0 |
| duplex | block_exit | 封掉出口 door:d05 | 4 | 3 | 0 |
| duplex | narrow_door | door:d01 净宽 864 → 750 | 4 | 5 | 1 |
| duplex | widen_door | door:d01 净宽 864 → 964 | 4 | 4 | 0 |

## 2. 抽检 10 条（人工核对用）

### `v3-widen_door-X1`
- **Q**: 场景 v3 做如下改动：door:D1 净宽 800 → 900。合规结论会新增与消除哪些违例？
- **A**: `{"added": [], "removed": []}`
- **verifier**: `{"op": "cf.diff", "code": "cn-gb50016-2018.v0.1", "variant": "widen_door"}`

### `v2-widen_exit-X1`
- **Q**: 场景 v2 做如下改动：door:EXIT1 净宽 1200 → 1300。合规结论会新增与消除哪些违例？
- **A**: `{"added": [], "removed": []}`
- **verifier**: `{"op": "cf.diff", "code": "cn-gb50016-2018.v0.1", "variant": "widen_exit"}`

### `v4-block_exit-X1`
- **Q**: 场景 v4 做如下改动：封掉出口 door:EXIT1。合规结论会新增与消除哪些违例？
- **A**: `{"added": ["R3:space:C", "R3:space:R1", "R3:space:R2", "R3:space:R3", "R3:space:R4", "R3:space:R5", "R3:space:R6"], "removed": []}`
- **verifier**: `{"op": "cf.diff", "code": "cn-gb50016-2018.v0.1", "variant": "block_exit"}`

### `v6-widen_door-X1`
- **Q**: 场景 v6 做如下改动：door:D1 净宽 1200 → 1300。合规结论会新增与消除哪些违例？
- **A**: `{"added": [], "removed": []}`
- **verifier**: `{"op": "cf.diff", "code": "cn-gb50016-2018.v0.1", "variant": "widen_door"}`

### `v1-block_exit-C1a`
- **Q**: 场景 v1（封掉出口 door:EXIT1）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": false}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "block_exit"}`

### `v1-narrow_door-C1a`
- **Q**: 场景 v1（door:D1 净宽 850 → 750）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": false}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "narrow_door"}`

### `v5-widen_door-C1a`
- **Q**: 场景 v5（door:D1 净宽 850 → 950）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": true}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "widen_door"}`

### `v1-widen_door-C1a`
- **Q**: 场景 v1（door:D1 净宽 850 → 950）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": true}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "widen_door"}`

### `v4-widen_exit-C1a`
- **Q**: 场景 v4（door:EXIT1 净宽 1200 → 1300）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": true}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "widen_exit"}`

### `v6-widen_exit-C1a`
- **Q**: 场景 v6（door:EXIT1 净宽 1200 → 1300）是否符合条文集 cn-gb50016-2018.v0.1？只需回答是或否。
- **A**: `{"compliant": true}`
- **verifier**: `{"op": "compliance.evaluate", "code": "cn-gb50016-2018.v0.1", "variant": "widen_exit"}`

## 3. 抽检结论（人工核对 10 条）

- **10 条抽检答案全部正确**：bool 与集合都能从规则 engine 复算，未发现错标。
- **X1 共 35 条，其中空差集 13 条（37%）**。空集是合法答案（改动没有改变合规结论），但必须**单独报空集子集**，否则模型只要永远答“无变化”就能在该子集上拿满分。
- **基线就不合规的场景：duplex**。这些场景的 base 不是正例，会把 C1a 的平衡往负例拉。
- **block_exit 在 duplex 上“新增 0、消除 1”**：删掉的是一扇本就不合规的出口门，R1 违例随门消失。→ X1 必须同时报 `added` 与 `removed`，只报新增会漏。
- **规模**：101 条 < G1.1 要求的 200 条。扩量靠更多 IFC 模型（ifc-bench 还有 49 个，每个能出 10+ 条）。

## 4. 下一步（P1 收尾）

1. 把 ifc-bench 其余模型批量跑一遍（脚本已具备，只需循环）。
2. C1b 的答案集合可能很大（如 block_exit 一次 7 个），需要评测指标支持 F1 而不只是精确匹配。
3. 空集/非空集、合规/不合规要分层报告，避免多数类把分数抬高（E3 的教训）。
