# 检测器 01：faces.classify

日期：2026-12-04 · 状态：**已实现 + 自测通过**

---

## 1. 作用

把 B-rep 的每个面按曲面类型分类，并给出几何参数。这是所有下游检测器的地基：

- 孔 = 圆柱面（有轴线、半径）
- 倒角 = 锥面（有半角）
- 圆角 = 环面或小半径圆柱
- 平面 = 配合面、基准面

## 2. 契约

```json
{"type":"face","id":"face_6","source_faces":[6],
 "measurements":{"surface":"cylinder","area_mm2":628.32,"reversed":false,
                 "radius_mm":5.0,"axis_point":[0,0,0],"axis_dir":[0,0,1]},
 "location":{"bbox":[...]},"confidence":1.0}
```

外加一条 `faces.summary`：`{"count":10,"by_surface":{"plane":8,"cylinder":1,"torus":1}}`。

**失败处理**：单个面出错不抛异常，返回 `confidence:0` + `reason`，其余面继续。

## 3. 自测结果

| 用例 | 期望 | 实测 |
|---|---|---|
| 立方体 | 6 plane | ✅ 6 plane |
| 圆柱 | 2 plane + 1 cylinder | ✅ |
| 圆锥 | 2 plane + 1 cone | ✅ |
| 圆环 | 1 torus | ✅ |
| 合成体 | 8 plane + 1 cyl + 1 torus | ✅ 10 面 |
| STEP 往返 | 与内存一致 | ✅ 完全一致 |

**几何自洽校验**（不是只数个数）：

| 量 | 公式 | 实测 |
|---|---|---|
| 圆柱侧面积 | 2πrh = 2π·5·20 | **628.32** ✅ |
| 圆环面积 | 4π²Rr = 4π²·10·2 | **789.57** ✅ |

## 4. 文件

```
src/fitspace/features.py            Feature 契约
src/fitspace/detectors/base.py      注册表（register / run）
src/fitspace/detectors/faces.py     faces.classify
scripts/test_faces.py               自测（图元 + 合成 + STEP 往返）
scripts/faces_classify.py           CLI
out/features/test_compound.faces.json
```

## 5. 设计决定

1. **每个面一条 Feature**，不是整体一条——下游按面检索（孔需要找相邻圆柱面）。
2. **`source_faces` 存面索引**，后续 finding 能定位到具体面。
3. **面积用 `BRepGProp.SurfaceProperties_s`**，不是三角化估算——精确。
4. **方向信息保留 `reversed`**：圆柱内壁 vs 外壁靠这个区分（孔是内壁，轴是外壁）。

## 6. 下一步：hole.detect

用 faces.classify 的输出做孔识别：

1. 取所有 `cylinder` 面
2. 按 `(axis_dir, axis_point)` 共线聚类（同轴的一组面属于同一个孔）
3. 孔的直径 = 2×半径；深度 = 沿轴线方向该组的跨度
4. 盲孔/通孔：看两端是否有平面封口
5. 内壁/外壁：`reversed` + 邻接面法向

解锁规则：DFM-101（深孔比）、DFM-102（斜面孔口）、DFM-103（孔边距）、DFM-106（螺纹盲孔）。

## 7. 已知限制

- 只分类，不识别**特征组**（孔/凸台/型腔要下一步做）；
- 不处理**拟合曲面**（NURBS 圆角会被归为 bspline，需要专门判断）；
- 未做**精度/性能**测试（大模型面数上万时需缓存）。
