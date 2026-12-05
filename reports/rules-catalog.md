# 规则目录

> 自动生成于 2026-12-05；共 **80 条规则**，其中可执行 **76 条**；检测器 **38 个**。

## 总览

| 方面 | 规则数 | 可执行 |
|---|---:|---:|
| 通用结构 | 17 | 17 |
| 机加工工艺性 | 14 | 13 |
| 注塑件设计 | 6 | 6 |
| 钣金件设计 | 4 | 4 |
| 装配设计 | 22 | 19 |
| 公差分析 | 13 | 13 |
| 增材制造 | 4 | 4 |

## 全部规则

### 通用结构（17 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `DFM-001` | 多面配合时只让两个基准面贴合，其余面留间隙 | major | ✅ | `assembly.contacts` | video · 机械设计中最容易被误解的特征 | ✓ |
| `DFM-003` | 最小壁厚（按工艺给阈值） | major | ✅ | `wall.thickness` | handbook · 注塑件/机加工件通用设计准则 | ✓ |
| `DFM-004` | 禁用区域（keep-out zone）必须显式表达并被检查 | major | ✅ | `keepout.check` | expert · 装配/维修可达性通用要求 | ✓ |
| `DFM-005` | 应力集中部位应有足够圆角/过渡 | major | ✅ | `edge.sharp` | handbook · 机械设计手册 · 疲劳强度与应力集中 | ✓ |
| `DFM-120` | 铸件最小可浇铸壁厚按铸造方法/牌号取值 | major | ✅ | `wall.thickness` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-121` | 铸件结构斜度按拔模高度分档 | major | ✅ | `draft.angle` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-126` | 按装拆频次选配合（常拆 g/h、不常拆 k、不拆 m/n） | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-128` | p/r 配合性质随孔等级与直径翻转 | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-129` | 铸件壁厚均匀性（厚薄比 ≤ 2） | major | ✅ | `wall.thickness` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-131` | 箱体镗孔最小直径 φ70 | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-132` | 模锻斜度按 H/B、L/B 查表（5°~15°） | major | ✅ | `draft.angle` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-122` | 未注倒角按被倒角要素直径 D(d) 分档 | minor | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-123` | 孔/轴等级级差：D≤500 且达 IT8 及更精时孔比轴低一级 | minor | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-124` | 常用尺寸优先基孔制（D≤500） | minor | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-125` | 基本偏差代号对应推荐等级区间 | minor | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-127` | 精确用孔连接形式 Ⅰ~Ⅴ 的配合对应 | minor | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `DFM-130` | 冲裁最小孔径 ≥ 0.8×板厚 | minor | ✅ | `pierce.holes` | handbook · 机械设计手册（第六版） | ✓ |

### 机加工工艺性（14 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `DFM-002` | 阶梯轴肩应有退刀槽（而非只给孔口倒角） | major | ✅ | `shaft.step_undercut` | video · Most Mechanical Engineers Misunderstand  | ✓ |
| `DFM-101` | 深盲孔长径比超限（排屑与钻头刚性不足） | major | ✅ | `hole.detect` | handbook · Machinery's Handbook 钻削与深孔加工章节；《机械加工工艺师手 | ✓ |
| `DFM-102` | 孔口落在斜面/曲面上导致钻头偏斜与破边 | major | ✅ | `hole.opening` | handbook · 《机械设计手册》钻削工艺性条目；Machinery's Handbook — D | ✓ |
| `DFM-103` | 孔壁至外表面边距不足（钻孔破边/孔口塌陷） | major | ✅ | `boundary.distance` | handbook · 《机械加工工艺师手册》钻孔工艺性；Bralla《Design for Manuf | ✓ |
| `DFM-104` | 型腔清角半径小于可达刀具半径（让刀与振刀） | major | ✅ | `fillet.kind` | inferred · 由立铣刀悬伸/直径 ≤ 4–5 的上限反推的型腔清角要求 | ✓ |
| `DFM-105` | 三轴方向不可达的倒扣面（需五轴或专用刀具） | major | ✅ | `visibility.undercut` | inferred · 三轴加工可达性与倒扣工艺性通用要求 | ✓ |
| `DFM-106` | 螺纹盲孔底孔深度不足（丝锥顶死、有效螺纹不够） | major | — | `unknown` | handbook · 攻丝盲孔需预留收尾与容屑空间的通用工艺要求 | — |
| `DFM-107` | 细长轴长径比超限且无中心孔/中心架位 | major | ✅ | `shaft.slender` | handbook · 《机械加工工艺师手册》细长轴车削与中心架使用 | ✓ |
| `DFM-108` | 精车回转面上分布横孔/键槽/铣扁（断续切削与二次装夹） | major | ✅ | `shaft.crossholes` | expert · 车间工艺经验：断续切削对精车表面质量的影响 | ✓ |
| `DFM-109` | 交叉孔交线位于封闭内腔、毛刺不可去除 | major | ✅ | `hole.crossing` | inferred · 由去毛刺工具可达性反推的交叉孔判据 | ✓ |
| `DFM-110` | 内圆角半径不在标准刀具系列（非标刀具与过切风险） | major | ✅ | `fillet.radius_set` | handbook · 刀具厂商标准立铣刀半径系列（常见 0.5/1/1.5/2/3/4/5/6/8/1 | ✓ |
| `DFM-112` | 机加件外形必须落在所声明机床的加工行程内 | major | ✅ | `dims.bbox` | standard · 加工设备参考规范（用户提供，原文不随仓库分发） | ✓ |
| `DFM-111` | 未注锐边倒钝（机加件 SOP） | minor | ✅ | `edge.convex_sharp` | standard · 机加工厂内控 SOP（用户提供，原文不随仓库分发） | ✓ |
| `DFM-113` | 紧固过孔应取 ISO 273 正常间隙系列 | minor | ✅ | `hole.detect` | standard · 零件工程图的设计规范（用户提供，原文不随仓库分发） | ✓ |

### 注塑件设计（6 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `PLA-401` | 塑胶件壁厚均匀，厚薄差须以 3T 长度过渡 | major | ✅ | `wall.thickness` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `PLA-402` | 壁厚必须落在该材料合适壁厚区间内（不能太薄也不能太厚） | major | ✅ | `wall.thickness` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `PLA-403` | 与脱模方向平行的成型面必须有脱模斜度，一般 1°~2° | major | ✅ | `draft.angle` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `PLA-404` | 加强筋厚度 ≤ 壁厚 50%~60%，高 ≤3T，间距 ≥2T，根部圆角 0.25T~0.5T，斜度 0.5°~1.5° | major | ✅ | `wall.thickness` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `PLA-405` | 壁与壁连接处圆角：内 0.5T、外 1.5T，内圆角不得小于 0.3T | major | ✅ | `fillet.kind` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `PLA-406` | 螺柱壁厚 ≤0.6T、高 ≤5T、根部厚 ≤0.7T，内外斜度 0.25°/0.50° | major | ✅ | `boss.detect` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |

### 钣金件设计（4 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `SHM-501` | 折弯内半径必须大于该材料的最小折弯半径 | major | ✅ | `bend.radius` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `SHM-502` | 冲孔到折弯边/成形特征距离 ≥ 1.5T + R | major | ✅ | `hole.to_bend` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `SHM-503` | 孔间距/孔边距 ≥1T（不平行）或 1.5T（平行），冲孔直径 ≥1.5T | major | ✅ | `hole.spacing` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |
| `SHM-504` | 折弯/翻边高度 ≥ 2T + R，根部 2T+R 内不得有特征挡料 | major | ✅ | `bend.height` | handbook · 面向制造和装配的产品设计指南（钟元）第2版 | ✓ |

### 装配设计（22 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `ASM-701` | 装配体零件静态干涉（重叠体积） | blocker | ✅ | `assembly.interference` | expert · 装配干涉检查（机械设计通用要求） | ✓ |
| `ASM-702` | 运动干涉（旋转/直线扫掠与其余零件碰撞） | blocker | ✅ | `motion.interference` | expert · 运动包络干涉检查（机构设计通用要求） | ✓ |
| `ASM-703` | 零件在全部装配方向上都无法装入/取出 | major | ✅ | `assembly.extractability` | expert · 装配顺序/可装入性分析（直线扫掠判据） | ✓ |
| `ASM-704` | 焊接件封板/面板与框架缝隙超限（≤1mm） | major | ✅ | `assembly.gap` | standard · 机架加工工艺规范（用户提供，原文不随仓库分发） | ✓ |
| `ASM-706` | 门板与门框单边间隙应为 2mm（±0.5） | major | ✅ | `assembly.gap` | standard · 机架设计参考规范（用户提供，原文不随仓库分发） | ✓ |
| `ASM-708` | 立柱最小截面应按长度分档 | major | ✅ | `column.check` | standard · 机构设计禁忌（用户提供，原文不随仓库分发） | ✓ |
| `ASM-709` | 孔间距偏差按标注法（链式/阶梯式） | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `ASM-710` | 孔间距按连接形式 Ⅰ~Ⅴ 折减 | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `ASM-711` | 沉头/鱼眼孔间距偏差折减 | major | ✅ | `dims.bbox` | handbook · 机械设计手册（第六版） | ✓ |
| `ASM-712` | 风琴罩/导轨类零件三向最小间距 ≥ 2mm | major | ✅ | `assembly.axis_gap` | handbook · 机械设计手册（第六版） | ✓ |
| `DFA-201` | 按三准则消减零件数（理论最小零件数 N_min） | major | — | `unknown` | handbook · Boothroyd, Dewhurst & Knight, Product De | — |
| `DFA-202` | 取消独立紧固件，整体紧固优先（成本序 snap < 弯折 < 铆接 < 螺纹） | major | — | `unknown` | handbook · Boothroyd et al., 3rd Ed. | — |
| `DFA-203` | 零件对称性：端-端对称 + 绕插入轴旋转对称 | major | ✅ | `symmetry.test` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-204` | 插入导入：销与孔双侧倒角，宽度约 0.1D、半锥角 <45° | major | ✅ | `chamfer.lead_in` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-205` | 孔轴插入防卡滞：1+L² > (1−c)²(μ²+1) 才可自由滑入 | major | ✅ | `hole.detect` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-206` | 单轴金字塔装配：全部零件沿同一基准轴自上方层叠，不翻转半成品 | major | ✅ | `assembly.extractability` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-207` | 先定位后松手：零件释放前必须已被约束 | major | ✅ | `assembly.sequence` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-208` | 散装件不得互锁缠绕：孔/槽应小于可穿入的凸起 | major | — | `unknown` | handbook · Boothroyd et al., 3rd Ed. | — |
| `DFA-209` | 可抓取最小尺寸：厚度 >2mm 且外形 >15mm | major | ✅ | `dims.bbox` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `DFA-210` | 紧固操作空间：孔心到障碍面 ≥16mm | major | ✅ | `clearance.tool_access` | handbook · Boothroyd et al., 3rd Ed. | ✓ |
| `ASM-705` | 机架方通规格与壁厚应在标准系列内 | minor | ✅ | `frame.tube` | standard · 机架加工工艺规范（用户提供，原文不随仓库分发） | ✓ |
| `ASM-707` | 转盘厚度/直径比 d/D 应在 1/40~1/30（推荐 1/35） | minor | ✅ | `dims.bbox` | standard · 机构设计禁忌（用户提供，原文不随仓库分发） | ✓ |

### 公差分析（13 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `TOL-311` | 柔性/薄壁件装配不能用刚体公差模型判定 | major | ✅ | `tolerance.chain` | handbook · Stricher, Champaney, Thiebaut, Fricero,  | ✓ |
| `TOL-301` | 公差分配（设计期）与公差分析（量产期）必须先分清，分配结果要回代校验 | minor | ✅ | `tolerance.chain` | handbook · Chase & Parkinson, A Survey of Research  | ✓ |
| `TOL-302` | 一维尺寸链按 ±1.0 灵敏度带符号叠加，不得取绝对值相加 | minor | ✅ | `tolerance.chain` | handbook · Chase & Parkinson (1991) | ✓ |
| `TOL-303` | 累积模型（WC/RSS/六西格玛/Monte Carlo）必须显式声明并与假设匹配 | minor | ✅ | `tolerance.chain` | handbook · Gao, Chase & Magleby, Generalized 3-D to | ✓ |
| `TOL-304` | 用 RSS 报合格率时必须带修正系数 Cf 与 Zi，不能把 RSS 值当 ±3σ | minor | ✅ | `tolerance.chain` | handbook · Chase & Parkinson (1991) | ✓ |
| `TOL-305` | 均值漂移 mi 必须显式给定，它决定结果落在 WC 与 RSS 之间何处 | minor | ✅ | `tolerance.chain` | handbook · Chase & Parkinson (1991) | ✓ |
| `TOL-306` | 形位公差必须进入累积模型；MMC 法本质是 WC，不能报统计合格率 | minor | ✅ | `tolerance.chain` | handbook · Chase, Gao, Magleby & Sorensen, Includin | ✓ |
| `TOL-307` | 装配时的小运动学调整必须作为依赖变量求解 | minor | ✅ | `tolerance.chain` | handbook · Gao, Chase & Magleby (1998) | ✓ |
| `TOL-308` | 线性化只在小变异附近成立，超出须用非线性或 Monte Carlo 复核 | minor | ✅ | `tolerance.chain` | handbook · Gao, Chase & Magleby (1998) | ✓ |
| `TOL-309` | 平面度在配合面上转换为转角变异 arctan(t/h)，不是零 | minor | ✅ | `tolerance.chain` | handbook · Chase, Gao, Magleby & Sorensen (1996), I | ✓ |
| `TOL-310` | 非线性装配函数：公差极值处求解，结果可能不对称 | minor | ✅ | `tolerance.chain` | handbook · Greenwood & Chase, Worst Case Tolerance  | ✓ |
| `TOL-312` | 尺寸链统计法须声明分布系数与置信水平 | minor | ✅ | `tolerance.chain` | handbook · 机械设计手册（第六版） | ✓ |
| `TOL-313` | 等公差分配：各环 ≤ 平均公差且回代不超 T0 | minor | ✅ | `tolerance.chain` | handbook · 机械设计手册（第六版） | ✓ |

### 增材制造（4 条）

| 规则 | 标题 | 严重度 | 可执行 | 检测器 | 出处 | 样例 |
|---|---|---|---|---|---|---|
| `AM-602` | 最小壁厚低于增材制造工艺下限 | major | ✅ | `wall.thickness` | expert · LPBF 最小壁厚经验值（~0.4mm） | ✓ |
| `AM-604` | 封闭内腔无法排粉（增材制造） | major | ✅ | `cavity.detect` | expert · LPBF 排粉工艺要求（封闭腔需排粉孔） | ✓ |
| `AM-601` | 悬垂面超过自支撑角（增材制造需支撑） | minor | ✅ | `overhang.angle` | expert · LPBF 自支撑角经验准则（45°） | ✓ |
| `AM-603` | 孔径小于增材制造工艺下限（易堵孔/椭圆化） | minor | ✅ | `hole.detect` | expert · LPBF 最小成形孔径经验值（~0.5mm） | ✓ |
