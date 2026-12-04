# 规则分类：按「方面」组织

日期：2026-12-04 · 状态：**已落地**（46 条规则全部标注 aspect，CLI 按方面运行）

---

## 1. 为什么必须分类

整包跑 `all` 时暴露了典型的跨方面误报：

| 零件 | 跑了什么 | 结果 |
|---|---|---|
| 钣金件（2mm 板 + D2 孔） | injection 规则 | **PLA-403 报"无拔模"**——平板侧壁当然是垂直的 |
| 薄板（0.8mm） | assembly 规则 | DFA-209 报"可抓取尺寸不足"——但它是钣金件，不是散装小件 |

**规则本身没错，是"拿错方面的尺子量零件"。**
所以 CLI 的默认从 `all` 改成 `general`，工艺方面必须显式指定。

## 2. 六个方面

| aspect | 名称 | 规则数 | 可执行 |
|---|---|---:|---:|
| `general` | 通用结构 | 4 | 1（DFM-003） |
| `cnc` | 机加工工艺性 | 11 | 8 |
| `injection` | 注塑件设计 | 6 | 1（PLA-403） |
| `sheetmetal` | 钣金件设计 | 4 | 2 |
| `assembly` | 装配设计 | 10 | 3 |
| `tolerance` | 公差分析 | 11 | 0（等尺寸链输入） |

## 3. 数据结构

每条规则新增两个字段：

```json
{"id": "DFM-101", "aspect": "cnc", "aspect_name": "机加工工艺性"}
```

新的 `spec/checks/aspects.json`：

```json
{"aspects": [
  {"id": "cnc", "name": "机加工工艺性", "description": "...",
   "rules": ["DFM-002", "DFM-101", ...],
   "required_detectors": ["hole.detect", ...]}
]}
```

旧的 `packs.json` 保留兼容，但新代码只读 `aspects.json`。

## 4. CLI

```powershell
python scripts\fitspace_check.py part.step                      # 默认 general
python scripts\fitspace_check.py part.step --aspects cnc        # 只跑机加工
python scripts\fitspace_check.py part.step --aspects cnc,general
```

报告按方面分节：

```
## 机加工工艺性（cnc，1 条）

### major
- **DFM-101 · hole_0**：盲孔长径比 11.25 超限…
```

## 5. 隔离验证

| 场景 | 结果 |
|---|---|
| 钣金件 + `--aspects sheetmetal` | 1 条（SHM-503） ✅ |
| 机加工件 + `--aspects cnc` | 1 条（DFM-101） ✅ |
| 薄板 + 默认 `general` | 1 条（DFM-003） ✅ |
| 钣金件 + `--aspects injection` | 仍报 PLA-403 —— **用户选错方面，属于误用** |

最后一行要写进文档：**方面必须与零件的实际工艺匹配**，工具不替用户判断工艺。

## 6. 下一步

1. **工艺自动推断**（弱）：按几何特征猜零件类型（薄板/回转体/箱体），给出方面建议但不强制；
2. **方面内再分 scope**：同一方面里按材料/板厚分档（如注塑 ABS vs PC 的壁厚下限已支持）；
3. **方面级 CI**：每个方面一套样例，而不是每条规则一套。

---

## 7. 一句话

> **分类不是为了整齐，是为了让"错误答案"不再被生成。**
> 注塑的尺子量钣金件，量得再准也是错的。
