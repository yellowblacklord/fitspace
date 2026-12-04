# E1 · cat3（几何/空间，112 题）内部构成

> 关键词分桶，一条题只进一个桶（按优先级）。粗分，用于判断量级。

| 桶 | 含义 | 题数 | 占比 |
|---|---|---:|---:|
| `metric_area` | 面积 / 空间清单 | 77 | 68.8% |
| `metric_volume` | 体积 | 9 | 8.0% |
| `semantic` | 语义问答（非空间） | 6 | 5.4% |
| `metric_length` | 长度 / 高度 / 距离 | 5 | 4.5% |
| `metric_ratio` | 比例 / 百分比 | 4 | 3.6% |
| `connectivity` | 邻接 / 连通 / 进出 | 4 | 3.6% |
| `metric_count` | 计数 / 数量 | 2 | 1.8% |
| `orientation` | 朝向 / 方向 | 1 | 0.9% |
| `path_egress` | 路径 / 疏散 / 出口 | 1 | 0.9% |
| `position` | 位置 / 坐标 / 标高 | 1 | 0.9% |
| `proximity` | 远近 / 邻近 | 1 | 0.9% |
| `containment` | 包含 / 围合 | 1 | 0.9% |

## 汇总

- **度量类（面积/体积/长度/计数/比例）：97 / 112 = 86.6%**
- **空间类（可见性/连通/路径/邻近）：6 / 112 = 5.4%**
- 语义问答（非空间）：6
- 其他：0

## `connectivity`（4）

- `#27` Which rooms have direct access to outdoor spaces?
- `#120` Which rooms are connected to room 1B07?
- `#121` Which rooms are adjacent to room 1B07?
- `#246` How many rooms have access to outdoor space?

## `path_egress`（1）

- `#257` What is the distance from the furthest point to the nearest emergency exit?

## `proximity`（1）

- `#325` Which gate is closest to the hospital?

## `orientation`（1）

- `#241` How many windows are there on the north facade?

## `containment`（1）

- `#326` What is the total area of the town within the inner wall (Mauer-Innen)?

## `position`（1）

- `#312` Which building(s) stand on the highest ground elevation, and in which part of the town are they located?

## `semantic`（6）

- `#40` What are the specific MEP system names and their corresponding types present in the building?
- `#89` Which roof structure elements are used?
- `#179` What type of structural system is used in the building, and how is the structural grid determined?
- `#250` Are there any steel beams spanning the living room of Duplex B?
- `#478` What is the typical room configuration found in the residential units?
- `#1027` Which elements carry structural loads and what are the load paths?
