# 公差链（chain JSON）格式

`scripts/tol_chain.py` 读取的链文件。一维尺寸链即可，不含几何。

```json
{
  "chain_id": "gear_gap_demo",
  "model": "wc",
  "TASM": {"value": 0.2, "rule": "min_gap"},
  "correction": {"Cf": 1.5, "Zi": 1.732},
  "components": [
    {"id": "A_housing", "nominal": 40.0, "tol": 0.10, "sign": 1,  "dist": "normal"},
    {"id": "B_spacer",  "nominal": 12.0, "tol": 0.05, "sign": 1,  "dist": "normal"},
    {"id": "C_shaft",   "nominal": 25.0, "tol": 0.08, "sign": -1, "dist": "normal"}
  ]
}
```

## 字段

| 字段 | 含义 |
|---|---|
| `chain_id` | 链标识 |
| `model` | `wc` / `rss` / `rss_corrected` / `monte_carlo` |
| `TASM.value` | 装配要求（允许的累积偏差） |
| `correction.Cf` / `.Zi` | 修正 RSS 的修正系数与正态分位 |
| `components[].sign` | 灵敏度（±1）——**必须带符号**，缺省按 1 处理 |
| `components[].tol` | 单环公差（±值） |
| `components[].dist` | 分布（normal 等，MC 用） |

## 口径提醒（和 TOL 规则一致）

- 最坏情况 WC = Σ|sign|·T（绝对值相加是正确的）
- 名义值叠加必须带符号：Σ sign·nominal
- RSS 报合格率必须带 Cf 与 Zi
- 形位公差按配合面转角 arctan(t/h) 进链

## 示例

- `gear_gap_demo.json`：WC 模型，0.23 > 0.2 → 不通过
- `gear_gap_rss_demo.json`：修正 RSS，0.1191 → 通过
