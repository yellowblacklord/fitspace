# 三件事：工艺推断 / 方面级 CI / 方面内 scope

日期：2026-12-04 · 状态：**全部落地**

---

## 1. 工艺推断（弱）

`src/fitspace/infer.py`：只给建议，不强制。

| 证据 | 建议方面 | 分数 |
|---|---|---|
| 有折弯面 + 板厚 ≤3mm | sheetmetal | 0.9 |
| 单圆柱 + 两端平面 | cnc（车削） | 0.8 |
| 有拔模面 + 无折弯 | injection | 0.7 |
| 壁厚 >3mm、无折弯、非回转体 | cnc | 0.6 |
| 板厚 ≤3mm、无折弯 | sheetmetal | 0.5 |
| 都不满足 | general | 0.4 |

用法：

```powershell
python scripts\fitspace_check.py part.step --suggest        # 只看建议
python scripts\fitspace_check.py part.step --aspects auto   # 用最高分方面
```

实测：L 型折弯件 → `sheetmetal 0.9`（折弯 + 1.5mm）；平板 2mm → `sheetmetal 0.5`；60×60×100 块 → `cnc 0.6`。

**它只是"猜"，不是判据**——分数明确写出，输出里也标明"可用 --aspects 覆盖"。

---

## 2. 方面级 CI

`scripts/ci_aspects.py`：整个方面一起跑，而不是逐规则跑。

```
22 次检查，0 失败，0 次额外命中（--strict 通过）
```

早先有 2 条告警：DFA-210 的样例孔口没有倒角，DFA-204 正确地报了"无倒角"。
**不是误报，是样例没隔离**——一个样例只应验证一条规则，别的规则会自然触发。

修法：给 DFA-210 的样例孔补一个**合规倒角**（宽 0.8 ≥ 0.1D、半锥角 30° < 45°）。
修完后 DFA-204 不再误伤，方面级 CI 可以开 `--strict` 把"额外命中"当失败。

```powershell
python scripts\ci_aspects.py --strict
```

### 修复过程（两层原因）

**表层**：孔的深度只量到 10.39mm（实际约 21.3），射线起点落在半途，量到的"边距"是斜面的距离。

**根因一（几何工具）**：`holes.py` 用**面顶点**求沿轴跨度。曲面的顶点常常只有**接缝两点**，
包围盒退化成一条线（本例 z 19.6~30），深度自然错。
→ 新增 `topo.py`，改用 `BRepBndLib` 求面包围盒（考虑曲面参数范围），孔深/边距/操作空间的跨度全部改用它。

**根因二（样例本身）**：DFM-102 的"楔形件"切割体取错了半空间——本来想留"斜顶的块"，
结果留下了"顶部的薄楔"。所以那个孔本来就是斜穿薄楔，边距 3mm 是真的。
→ 修正样例的切割方向。

修复后：DFM-102 仍命中 30° 孔口，DFM-103 不再误报；孔深 23.2（含 bbox 保守量），blind=True。

---

## 3. 方面内 scope

每条规则加了 `scope.process`：

```json
{"id": "DFM-101", "aspect": "cnc", "scope": {"process": "cnc"}}
```

CLI 行为：当 `--ctx` 里给了 `process` 且与规则不符时，**跳过并记录原因**。

```
--aspects cnc --ctx '{"process":"injection"}'
→ 发现 0 条，未执行 11 条（scope 不匹配）

--aspects cnc --ctx '{"process":"cnc"}'
→ 发现 1 条
```

这样同一个人误把机加工规则套在注塑件上时，工具会明确说"跳过了"，而不是给一堆误报。

---

## 4. 现状

```
规则 46 条 / 6 方面 / 11 条可执行
工具链：
  fitspace_check.py   —— 按方面检查（--suggest / --aspects auto / --ctx）
  ci_rules.py         —— 逐规则 CI（22 项）
  ci_aspects.py       —— 方面级 CI（22 项）
  add_scope.py        —— scope 迁移
  classify_rules.py   —— aspect 迁移
```

## 5. 下一步

| 问题 | 优先级 |
|---|---|
| scope 扩到材料/板厚分档 | 中 |
| 方面级 CI 纳入主 CI（与 ci_rules 并列） | 低 |
| 曲面 bbox 的保守量（23.2 vs 21.3） | 低（可换曲面参数范围） |
