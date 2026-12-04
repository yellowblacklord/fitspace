# 上下文档案（profile）

规则是否适用、阈值取多少，取决于**工艺、材料、批量、环境**。
把这些声明成一份 JSON，替代手填 `--ctx`。

## 用法

```powershell
python scripts\fitspace_check.py part.step --aspects cnc --profile spec\profiles\cnc-steel.json
```

档案里的字段会并入上下文；`--ctx` 里同名字段优先级更高（用于临时覆盖）。

## 字段

| 字段 | 说明 | 被谁使用 |
|---|---|---|
| `process` | 工艺（cnc / injection / sheetmetal / assembly / tolerance / am） | 规则 `scope` 与阈值选择 |
| `material` | 材料牌号 | 目前只记录，阈值仍走工艺默认 |
| `build_dir` | 增材构建方向 | `overhang.angle` |
| `thickness_mm` | 板材/工件厚度 | 钣金规则 |
| `batch` | prototype / small / mass | 目前只记录 |
| `appearance` | visible / hidden | 目前只记录 |
| `environment` | 环境（marine / outdoor / lab） | 目前只记录，**未实现规则** |

## 坦白说

**目前真正生效的字段：**

| 字段 | 生效方式 |
|---|---|
| `process` | 决定跑哪些规则（scope）与阈值查表的键 |
| `build_dir` | `overhang.angle` 的构建方向 |
| `material` | 查 `spec/materials/materials.json`，覆盖最小壁厚/孔径等阈值 |

**仍只是记录、没有规则使用的：** `batch`、`appearance`、`environment`。

把字段留出来，是为了以后加规则时不用改调用方——但不要假装它们已经起作用。

## 材料库

`spec/materials/materials.json` 里按 `material → 属性 → 工艺` 存阈值，例如：

```json
{"id": "pc", "min_wall_mm": {"injection": 1.5}}
```

评估器的取值优先级：**ctx 显式值 > 材料库 > 规则自带的 thresholds[process] > 代码默认**。

实测（`scripts/test_materials.py`）：

| 几何 | 材料 | 结果 |
|---|---|---|
| 1.3mm 壁厚 | ABS（1.2） | 通过 |
| 1.3mm 壁厚 | PC（1.5） | 不通过 |
| D0.55 孔（AM） | 316L（0.5） | 通过 |
| D0.55 孔（AM） | Ti64（0.6） | 不通过 |

## 示例

- `cnc-steel.json`：机加工钢件，小批量
- `am-lpbf-316l.json`：LPBF 不锈钢，构建方向 +Z
