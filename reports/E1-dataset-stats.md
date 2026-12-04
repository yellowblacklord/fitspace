# E1 · ifc-bench 数据集画像（事实采集）

- repo: `sylvainHellin/ifc-bench`
- **revision: `d536c338cf76699e1ba0e45dd6efef531e79d64a`** ← 所有实验必须固定这个 sha

## 1. 版本与重复

| 文件 | 行数 | 说明 |
|---|---:|---|
| `ifc-bench-v1.csv` | 105 | 旧版，其中 33 题不在 v2 |
| `ifc-bench-v2.csv` | 1026 | **当前主集**（含 category） |
| `eval-split-hellin2026.csv` | 1026 | 只有 id + split，需按 id 合并 |

**有效题量：1026 题**（Qwen 交接文档写 1027，实测 1026，差 1 题）。
划分：{'test': 514, 'train': 512}

## 2. 四类分布（v2）

| cat | 名称 | 数量 | 占比 |
|---|---|---:|---:|
| 1 | 直接检索 | 152 | 14.8% |
| 2 | 计算聚合 | 568 | 55.4% |
| 3 | 几何/空间 | 112 | 10.9% |
| 4 | 信息不完整 | 194 | 18.9% |

合计 1026 题。

## 3. 答案类型 × 类别

```
ans_type  bool  list  number_in_text  text
category                                  
1            1     0             136    15
2            2     1             554    11
3            1     0             105     6
4            1     1              60   132
```

> 决定 E1 评分方式：数值题可用相对误差，文本题只能精确匹配或人工判。

## 4. 类别 × 项目

```
project   4351  ac20  dental_clinic  digital_hub  duplex  ettenheim_gis  fantasy_hotel_1  fantasy_office_building_1  fantasy_office_building_2  fantasy_office_building_3  fantasy_residential_building_1  fzk_house  hitos  molio  samuel_macalister_sample_house  schependomlaan  sixty5  smiley_west  wbdg_office
category                                                                                                                                                                                                                                                                                                            
1            2     6              9           15      18              4                4                          4                          4                          3                               4         13     14     21                              11              10       1            4            5
2           18    32             10           70      14              8               25                         19                         18                         21                              19         24     27     30                              48              16      88           19           62
3           15     1              6            4       5              3                1                          8                          7                          6                               8          0      0      0                               8               3      17            8           12
4            8     9             18           13      32              6               11                          4                          2                          5                               6         12     10      7                               7              22       9           11            2
```

## 5. category=3（几何/空间）样例

- `#2` **4351/arc**  
  Q: What is the space breakdown of the building grouped by floor with their respective areas and totals?  
  A: First Floor: - Kitchen: 33.2 m² - Space 4: 279.7 m² - Total First Floor Area: 312.9 m²  Second Floor: - Space 5: 197.4 m² - Balkon: 116.1 m²

- `#3` **4351/arc**  
  Q: What is the space breakdown of the first floor with respective areas and total?  
  A: First Floor Space Breakdown: - Kitchen: 33.2 sq m - Space 4: 279.7 sq m  Total First Floor Area: 312.9 sq m

- `#4` **4351/arc**  
  Q: What is the space breakdown of the second floor with respective areas and total?  
  A: Space 5: 197.4 sq m Balkon: 116.1 sq m Total Second Floor Area: 313.5 sq m

- `#6` **4351/arc**  
  Q: What is the total gross floor area of the building?  
  A: The IFC model does not store a single building-level GrossFloorArea value. Summing the stored GSA Space Areas.GSA BIM Area values across all

- `#7` **4351/arc**  
  Q: What are the floor-to-floor heights between all consecutive levels?  
  A: The floor-to-floor height between levels is: - 01 First Floor to 02 Second Floor: 4.72 m - 02 Second Floor to 03 Third Floor: 4.42 m - 03 Th

- `#13` **4351/arc**  
  Q: What is the percentage of wall volume that is load-bearing, including the volume breakdown?  
  A: Percentage of load-bearing walls by volume: - Load-bearing walls: 31.5 cu m (5.1% of total wall volume) - Total wall volume: 623.3 cu m

- `#17` **4351/arc**  
  Q: What is the total volume of insulation material needed for exterior walls that have insulation material in their structure?  
  A: The total volume of insulation material needed is 82.20 cu m for exterior walls that have insulation material in their structure.

- `#20` **4351/arc**  
  Q: What is the total length of exterior walls?  
  A: The total length of exterior walls is 267.45 m.

## 6. 对 E1 的直接影响

1. 主集固定 v2（1026 题），v1 只用于观察演化。
2. **cat3 只有 112 题（10.9%）**：单模型 95% 置信区间约 ±9pp，所以 E1 至少跑 2 个模型，结论按方向表述，不报小数点后两位的差值。
3. 若 cat3 数值题占比低，说明它更接近"空间判断"而非"算数"，与我们的假设一致。
4. `split` 列必须用上：只在 test 上报数，避免我们无意中在 train 上调 prompt。
