# P1 · 批量 IFC → 题目

- 来源：`sylvainHellin/ifc-bench@d536c338` 的 `*/arc.ifc`（20 个）
- 成功 19 / 失败 1
- 题目 **247** 条，族分布 {'C1a': 95, 'X1': 76, 'C1b': 76}
- C1a 正负：19 / 76；X1 空差集 47/76

## 1. 每个模型的产出

| 项目 | 楼层 | 房间 | 墙 | 门 | 出口 | 不可达/房间 | 基线违例 | 题数 | 可用 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 4351 | 01 First Floor | 2 | 68 | 15 | 6 | 0/2 | 0 | 12 | ✅ |
| ac20 | 1. Obergeschoss | 22 | 58 | 22 | 0 | 22/22 | 22 | 8 | ⚠️ |
| city_house_munich | 1. Kellergeschoss | 6 | 10 | 4 | 0 | 6/6 | 6 | 8 | ⚠️ |
| dental_clinic | First Floor | 154 | 1252 | 148 | 11 | 14/154 | 42 | 17 | ✅ |
| digital_hub | B01_OKRD | 12 | 38 | 13 | 0 | 12/12 | 13 | 8 | ⚠️ |
| duplex | Level 1 | 10 | 42 | 8 | 4 | 0/10 | 4 | 17 | ✅ |
| fantasy_hotel_1 | GROUND FLOOR | 14 | 24 | 14 | 12 | 2/14 | 4 | 17 | ✅ |
| fantasy_hotel_2 | GROUND FLOOR | 20 | 36 | 22 | 20 | 0/20 | 0 | 13 | ✅ |
| fantasy_office_building_1 | EG | 14 | 32 | 12 | 2 | 8/14 | 8 | 17 | ⚠️ |
| fantasy_office_building_2 | 3rd Floor | 5 | 77 | 49 | 49 | 0/5 | 25 | 11 | ✅ |
| fantasy_office_building_3 | EG | 18 | 44 | 17 | 3 | 2/18 | 3 | 17 | ✅ |
| fantasy_residential_building_1 | Ground Floor | 19 | 36 | 33 | 16 | 0/19 | 0 | 12 | ✅ |
| fzk_house | Erdgeschoss | 6 | 18 | 5 | 2 | 0/6 | 0 | 13 | ✅ |
| hitos | kjeller | 9 | 116 | 7 | 1 | 1/9 | 1 | 16 | ✅ |
| molio | Kælder | 14 | 27 | 14 | 0 | 14/14 | 14 | 8 | ⚠️ |
| samuel_macalister_sample_house | Level 1 | 6 | 32 | 3 | 0 | 6/6 | 8 | 8 | ⚠️ |
| schependomlaan | — | — | — | — | — | — | — | — | ❌ ValueError: no IfcSpace at all |
| sixty5 | 00 begane grond | 7 | 463 | 20 | 20 | 7/7 | 7 | 11 | ⚠️ |
| smiley_west | 1.OG | 40 | 140 | 50 | 20 | 0/40 | 10 | 17 | ✅ |
| wbdg_office | Level 1 | 60 | 510 | 66 | 6 | 7/60 | 10 | 17 | ✅ |

## 2. 可用子集（剔除「全员不可达」的模型）

- 可用模型 12/19，题目 **179** 条
- C1a 正负：**19 / 51**（⚠️ 失衡）

> 全量 247 条的 C1a 是 19/76 —— 一个「永远答不合规」的策略就能拿 80%。**这不是评测集，是 bug 清单。** 发布版必须只保留可用子集，并重新平衡。

## 2b. 平衡子集（只用基线合规的场景）

- 基线合规的场景：4 个 → 题目 **50** 条（`out/p1/batch/tasks-balanced.jsonl`）
- C1a 正负：**18 / 6**（⚠️ 仍失衡）

> 逻辑：题问的是「改动之后是否合规」，所以正例必须来自**本来就合规**的场景，否则 base 自带违例，所有答案都变成「否」。

- `schependomlaan`：ValueError: no IfcSpace at all

## 3. 分布观察

- 房间数范围：2 ~ 154
- 基线全合规：4 个；有违例：15 个
- **可用模型（有出口且不可达 ≤50%）：12/19**

### 最大的坑：上层没有出口门

ac20 / smiley_west 这类多户住宅的上层，模型里只有户内门、没有通向外部的疏散门；抬到 Keller 时又没有外墙门。结果是**全部房间不可达**，题目退化成恒否定。
这不是算法错误，是**单层合规的固有边界**：真实疏散要经过楼梯/门厅，跨层才能闭合。
→ 这类模型在发布时必须标 `usable=false`，或者实现「楼梯视为出口」的规则。

## 4. 已知问题

- 只取单层；跨层疏散（楼梯）未实现 → 上层建筑会全员不可达。
- 凸包足迹高估凹形房间。
- 出口判定靠几何探测，对「门开向未建模空间」会误判。
- schependomlaan 没有 IfcSpace，直接失败。
