# Fitspace

> **给 CAD 做"可执行的设计规范"**：把机械设计规范变成可运行、可复算、可引用的检查器。

- 语言：Python 3.12 · 几何内核：OpenCASCADE（`OCP`）
- 定位：**不生成模型，不训练大模型，不做求解器**；只做"规范 → 检查 → 定位"这一层。

> **公开版说明**：本仓库不含书籍抽取文本（版权）、第三方 IFC 数据集、实验输出与内部历史文档（`docs/01~08`）。
> 见 [data/README.md](data/README.md) 与 [reports/README.md](reports/README.md)。

---

## 0. 一句话说清做什么

设计师在 CAD 里做完模型，导出 STEP，跑一条命令：

```powershell
fitspace check assembly.step --packs assembly,dfm --out report/
```

得到一份报告：

```
[FAIL] DFM-002 阶梯轴肩无退刀槽
  位置：shaft_01，轴肩面 #F217
  条文：机械设计手册 第2卷第7篇 §3.2
  反例：用孔口倒角代替 → 线接触 + 应力集中
  建议：轴肩根部增加 2×0.5 退刀槽
```

**没有分数，只有"哪里、为什么、怎么改"。**

---

## 1. 当前状态（2026-12-05）

| 模块 | 状态 |
|---|---|
| 规则库 | **80 条**（DFM 31 / DFA 10 / PLA 6 / SHM 4 / TOL 13 / AM 4 / ASM 12），按 **7 个方面**组织，含 `scope.process` |
| 规则格式 | v1（含 severity/detector/samples 等 8 个新字段） |
| 检测器 | **39 个实现**：faces.classify、hole.detect、dims.bbox、fillet.radius_set、boundary.distance、hole.opening、clearance.tool_access、chamfer.lead_in、wall.thickness、draft.angle、bend.detect、hole.to_bend、hole.spacing、shaft.slender、visibility.undercut、overhang.angle、cavity.detect、assembly.interference、motion.interference、assembly.extractability、bend.radius、bend.height、fillet.kind、boss.detect、symmetry.test、edge.sharp、hole.crossing、assembly.contacts、shaft.crossholes、shaft.step_undercut、assembly.sequence、keepout.check、tolerance.chain、edge.convex_sharp、assembly.gap、frame.tube、column.check |
| 正反样例 | **76 组**（每条可执行规则一对 bad/ok） |
| 公差引擎 | L0 算术 + L1 分配**已跑通**（WC/RSS/修正/MC/最小成本分配） |
| STEP 探针 | 已跑通（OCP 读 B-rep、零件数、接触对、面类型） |
| 管线 | S0–S3 + S7 **已可整包运行**（`scripts/fitspace_check.py`）：76 条规则、7 个方面 |
| 知识库 | 4 本书已抽文本（Boothroyd/Chase×2/Meyer）；钟元 OCR 完成（324 页） |
| 真实零件 | **NIST AM Bench 3 件**（公共领域）验证：暴露工艺错配误报 → 已加 `requires` 闸与「未验证」章节 |
| 产品壳 | **CLI + MCP（stdio，5 工具）**；知识入库脚本 `knowledge_ingest.py` |
| SOP 规则 | **7 条**（DFM-111/113、ASM-704~708），全部带正反样例；来源为厂内 SOP，原文不随仓库分发 |
| 知识入库 | `knowledge_ingest.py`（inbox→text→manifest）+ `docs/product/知识入库流程.md`；5 份扫描 SOP 已 OCR（45 页） |
| 壁厚采样 | `wall.thickness` 默认按面采样（每平面 6 条射线）；`rays_per_face=0` 恢复全采样 |
| 配合解析 | `src/fitspace/fits.py`：配合符号解析（H7/g6）+ IT4~IT11 查表 + 配合性质（间隙/过渡/过盈） |
| 手册规则 | **DFM-120~128**（铸造壁厚/斜度、倒角分档、孔轴级差、基准制、等级区间、装拆频次、精确用孔、性质翻转），来自机械设计手册第六版，均带正反样例 |
| 候选状态 | [66 条候选落地状态](reports/candidate-status.md)（24 条已落地） |
| 规则目录 | [规则清单](reports/rules-catalog.md) · [可视化目录](reports/rules-catalog.html) · [分布图](reports/rules-catalog.png) · [整体回执](reports/status-receipt.md) |

**结论：规则是文档，不是可执行物。** 缺口与落地路径见 [docs/product/缺口与落地路径.md](docs/product/缺口与落地路径.md)。

---

## 2. 核心链路

```
规则(JSON) ──► 检测器 ──► 特征(Feature) ──► 评估器 ──► 发现(Finding) ──► 报告
   │             │              │                │              │
 出处/阈值     几何算法      统一结构          命名函数        证据+位置
```

**四个契约**（待实现，G1）：

| 契约 | 内容 |
|---|---|
| `model.json` | 单位、包围盒、零件清单、哈希 |
| `features.json` | 每零件的特征（孔/圆角/壁厚/倒角/配合面） |
| `findings.jsonl` | 每条发现（规则 id、证据、位置、见证） |
| `bundle.json` | 报告 + 规则版本 + 模型哈希（可归档） |

---

## 3. 架构：8 阶段流水线

| # | 阶段 | 谁做 | 输出 | 并行 |
|---|---|---|---|---|
| S0 | 接入规范化 | 确定性 | model.json | — |
| S1 | 特征识别 | 确定性检测器 | features.json | 按零件 |
| S2 | 规则调度 | 确定性 | plan.json | — |
| S3 | 检查执行 | 确定性函数 | findings.jsonl | 按规则×零件 |
| S4 | 分诊去重 | 算法 + 轻 LLM | triage.json | — |
| S5 | 解释 | **LLM** | explanation.json | 按 finding |
| S6 | 修改建议 | **LLM + 规则** | remediation.json | 按 finding |
| S7 | 报告装配 | 确定性 | report + bundle | 按 finding_id 合并 |
| S8 | 人审反馈 | 人 | review.json | — |

**三条不变量**：

1. 契约先行——阶段之间交换的是带 schema 版本的 JSON；
2. **LLM 只做叶子**——解释/建议用 LLM，调度/判定/合并用代码；
3. 可追溯——每条 finding 能追到 `规则→阈值→几何→见证`。

设计与信息隔离细节：[docs/product/产品功能与工作流.md](docs/product/产品功能与工作流.md)。

---

## 4. 规则体系

### 4.1 规则 v1 字段

必填：`id title category applies_to evidence_required predicate verdict{counterexample} source confidence automatable`；
发布必填：`severity detector evidence_spec samples precision_target version`。

- `verdict` **三态**（fail_if / pass_if / **na_if**），缺一作废；
- `counterexample` 必填（≥30 字）——没有反例的规则多半是抄定义；
- `source` 视频类必须标注是否人工核对。

### 4.2 规则方面（`spec/checks/aspects.json`）

规则按**方面**组织，一次只处理一个方面；方面必须与零件实际工艺匹配。

| aspect | 名称 | 规则数 | 可执行 |
|---|---|---:|---:|
| `general` | 通用结构（壁厚/配合/越界/应力/铸造/倒角/级差/基准制/冲裁/镗孔/模锻） | 17 | 17 |
| `cnc` | 机加工工艺性 | 14 | 13 |
| `injection` | 注塑件设计 | 6 | 6 |
| `sheetmetal` | 钣金件设计 | 4 | 4 |
| `assembly` | 装配设计（干涉/运动/装入性/缝隙/方通/门隙/转盘/立柱/孔系偏差/三向间距） | 19 | 19 |
| `tolerance` | 公差分析（链输入/统计法/等分配） | 13 | 13 |
| `am` | 增材制造（悬垂/壁厚/孔径/排粉） | 4 | 4 |

> 旧的 `packs.json` 保留兼容，新代码只读 `aspects.json`。

### 4.3 上线六门禁

1. 格式校验通过；2. 有 `violating`/`passing` 样例；3. bad 触发；4. ok 不触发；5. 人工看 3 例误报 ≤5%；6. 有出处。

**当前 33 条全部卡在第 2 关。**

### 4.4 现有规则

| 组 | id 范围 | 可自动化 |
|---|---|---|
| DFM 基础 | DFM-001~005 | full 2 / partial 3 |
| 机加工 | DFM-101~110 | full 4 / partial 6 |
| 公差 | TOL-301~308 | partial 3 / manual 5 |
| DFA 装配 | DFA-201~210 | full 2 / partial 8 |
| 塑胶件（钟元） | PLA-401~406 | partial 6（2 条 confidence=low） |
| 钣金件（钟元） | SHM-501~504 | partial 4（1 条 confidence=low） |

**可自动化分布：full 8 / partial 20 / manual 5。**

---

## 5. 检测器

### 5.1 Feature 契约

```json
{"type":"hole","id":"hole_3","source_faces":[17,23],
 "measurements":{"diameter_mm":8.0,"depth_mm":90.0,"blind":true},
 "location":{"point":[12,30,5]},"confidence":0.98}
```

**铁律：测不到返回 `null` + `reason`，绝不猜。**

**开发规范（踩过三次的坑）**：曲面的顶点常常只有**接缝两点**，用顶点求包围盒/跨度会退化。
一律用 `topo.face_bbox` / `topo.span_along`（基于 `BRepBndLib`）。

### 5.2 检测器阶梯

| 级别 | 检测器 | 算法 | 难度 | 解锁 |
|---|---|---|---|---|
| L0 | `dims.bbox` | 包围盒 | 极低 | DFA-209 |
| L1 | `faces.classify` | `BRepAdaptor_Surface` | 低 | 基础 |
| L1 | `hole.detect` | 圆柱面聚类 + 轴线 | 中 | DFM-101/102/103/106 |
| L1 | `fillet.radius_set` | 环面半径直方图 | 中 | DFM-104/110 |
| L1 | `chamfer.detect` | 锥面/窄条面 | 中 | DFA-204 |
| L2 | `wall.thickness` | 面采样 + 法向射线 | 中 | DFM-003 |
| L2 | `visibility` | 射线可见性 | 中 | DFM-004/DFA-210 |
| L3 | `pocket.detect` | 平面簇 + 凹腔 | 高 | DFM-104 |
| L3 | `symmetry` | 点云反射比对 | 高 | DFA-203 |
| L4 | `assembly.contacts` | B-rep 距离 | 中 | DFA-201/202/207 |

**第一刀**：`faces.classify + hole.detect + fillet.radius_set + chamfer.detect`（不需要网格化）。

---

## 6. 公差引擎（已实现）

### 6.1 L0 算术（`src/fitspace/tolerance.py`）

| 模型 | 公式 | 说明 |
|---|---|---|
| WC | Σ\|sign\|·T | 最坏情况 |
| RSS | √Σ(sign·T)² | ±3σ |
| 修正 RSS | Cf·√Σ(T/Zi)² | survey Eq.3（Cf 1.4~1.8，Zi √3） |
| MC | 固定种子采样 | 比较**相对名义值的偏差** |

### 6.2 L1 分配（`src/fitspace/allocation.py`）

- **比例分配**：Ti = TASM·Ti0/ΣWi·Ti0
- **最小成本**：min Σ Bi/Ti^k s.t. ΣWi·Ti ≤ TASM（WC，拉格朗日闭式解）/ RSS（二分）
- 样例结果：比例 5480 → 最小成本 2959，**省 46%**（WC 口径，残差 0）

### 6.3 边界（Chase 原文的诚实结论 + 竞品事实）

**先说清楚：公差求解器已经有人做了，而且做得比我们好。**

| 工具 | 厂商 | 说明 |
|---|---|---|
| CETOL 6σ | Sigmetrix | **Chase 方法的商业化**（ADCATS 出身），直连 SW/Creo/CATIA/NX |
| 3DCS | DCS | 3D Monte Carlo + 测量闭环 |
| VisVSA | Siemens | 装配约束引擎 |
| TolAnalyst | SolidWorks | 内置 1D 堆叠 |

**所以 L0/L1 只是"快速自检计算器"，不是产品。** 我们从路线图里删掉了 3D DLM 求解器。

**我们做的是求解器之前和之后**：
- 之前——TOL-301~308 检查"模型声明是否成立"（阶段、Cf/mi、形位公差、线性化），可作 CETOL 的前置体检；
- 之后——把公差结论翻译成带条文与反例的设计审查发现。

Chase 原文的边界仍然成立：装配函数/矢量环**没有自动生成方法**；"小变异"**没有数值判据**；形位公差在 1998 那篇被**明确排除**（1996 那篇才纳入）。

设计文档：[docs/knowledge/公差分析体系设计.md](docs/knowledge/公差分析体系设计.md)。

---

## 7. 知识生产

### 7.1 流程

```
书/论文 → 文本抽取(pymupdf/EPUB) → 子 agent 检索原文 → 规则草案 → 人工质检 → spec/checks
```

- 抽取：`scripts/extract_books.py`（PDF 逐页带页码；EPUB 按 XHTML 顺序）
- OCR：`scripts/ocr_book.py`（RapidOCR 离线，断点续跑）；扫描件批量 OCR：`scripts/ocr_scans.py`
- 入库：`scripts/knowledge_ingest.py`（新资料放 `data/knowledge/inbox/`，抽正文到 `text/`，登记 manifest）
- 导入：`scripts/import_rules.py`（子 agent 产出 → v1 格式）
- 校验：`scripts/check_spec_validate.py`

### 7.2 纪律

- 子 agent **必须从原文找依据**，逐字引文 + 页码/行号；
- 不许编造页码/标准号；不确定标"未核对"；
- 每条规则必须能想象出一个"违规零件"。

### 7.3 语料现状

| 来源 | 状态 | 产出 |
|---|---|---|
| Boothroyd DFMA (3rd) | ✅ 146 万字符 | DFA-201~210（逐字引文+行号） |
| Chase 公差综述 | ✅ 6.7 万字符 | TOL-301~308 |
| Chase 3D | ✅ 4.6 万字符 | 同上 |
| Chase 1996（形位公差进矢量环） | ✅ 5.5 万字符 | TOL-306/309（零长度矢量、平面度 arctan(t/h)、忽略偏差约 10%） |
| Greenwood & Chase 1988（非线性） | ✅ 1.9 万字符 | TOL-310（非线性下 WC 结果不对称、迭代法） |
| Stricher et al. 2012（柔性件） | ✅ 2.8 万字符 | TOL-311（柔性件不能用刚体模型） |
| Meyer 产品平台 | ✅ 54 万字符 | 未提炼（产品级指标） |
| 钟元《面向制造和装配》 | ✅ OCR 324 页 / 22.3 万字符 | PLA-401~406、SHM-501~504 |
| 《机械设计手册》第六版 | ✅ 8512 页文本抽取（26.8MB）；新版第1卷为扫描件、与第六版主题重叠，暂不 OCR | DFM-120~128（铸造壁厚/斜度、倒角分档、孔轴级差、基准制、等级区间、装拆频次、精确用孔、性质翻转）；fits 解析器已建；另 21 条候选待落地 |
| 厂内 SOP（5 包 63 份） | ✅ 26 份 PDF 转文本；5 份扫描件 OCR（45 页） | DFM-111/113、ASM-704~708（7 条，带正反样例） |

### 7.4 SOP 语料与入库流水线

任何新资料都走同一条流水线，**原文与抽取文本不进公开仓库**：

```
data/knowledge/inbox/  →  knowledge_ingest.py  →  docs/ + text/ + manifest.json
   →  agent 提炼候选（_candidates/）→ 人工审核 → spec/checks/draft/ → CI
```

| 环节 | 脚本/文档 | 说明 |
|---|---|---|
| 入库 | `scripts/knowledge_ingest.py` | PDF/docx/txt 抽正文、sha256 去重、manifest 登记 |
| OCR | `scripts/ocr_scans.py` | 扫描件（RapidOCR + PyMuPDF，2.5× 渲染） |
| 提炼 | 子 agent | 只收「从 STEP 几何 + 声明上下文可判」的规则，必须给出处与反例 |
| 校验 | `scripts/ci.py` | 候选必须带 bad/ok 样例，否则 CI 不过 |

已抽取的 SOP 候选：batch2 24 条 + OCR 批次 12 条（报告在 `reports/`），其中 7 条已落地。
完整的检查口径见 [docs/product/知识入库流程.md](docs/product/知识入库流程.md)。

> 硬约束：出图标注（未注公差、Ra、形位公差）、工艺参数（焊缝高度、热处理）、选型计算一律不收——
> 它们不在 STEP 的 B-rep 里。平面度同理：STEP 的平面是理想平面，测不出制造偏差。

---

## 8. 产品形态

### 8.1 CLI + MCP（同一内核两种壳）

| 模式 | 触发 | LLM | 用途 |
|---|---|---|---|
| CI 模式 | `fitspace check` | 否 | 流水线、批量、可复现 |
| Agent 模式 | MCP 调用 | 是 | 对话式审查、解释、建议 |

MCP server（`scripts/mcp_server.py`，stdio，只读本地文件）暴露 5 个工具：

| 工具 | 作用 |
|---|---|
| `check_step(step, aspects, ctx?, profile?)` | 对 STEP 跑指定方面，返回 findings 与未执行清单 |
| `suggest_process(step)` | 弱推断工艺方面（仅建议） |
| `list_rules()` | 规则库（id/标题/方面/是否可执行/出处） |
| `list_aspects()` | 方面与各自规则 |
| `tolerance_chain(path)` | 公差链评估（WC/RSS/修正/MC） |

接入方式二选一：

1. **任意 MCP 客户端**：command = `python`，args = `["D:/fitspace/scripts/mcp_server.py"]`，transport = stdio
2. **DSH**：写一个配置型 bundle（`cordis.patch.yml` insert `@deepseek-ai/dsh-mcp-client`，
   `transport: stdio`、`command`/`args` 指向本机 python 与 `scripts/mcp_server.py`），
   `plugin_manager install_bundle` 安装后工具以 `mcp__fitspace__*` 出现。
   本机验证过的 bundle 在 `mcp-bundle/`（含本机绝对路径，不随仓库分发）。

实测（本机 DSH）：`mcp__fitspace__list_rules` 返回全部规则，`mcp__fitspace__check_step` 返回 AM-602 壁厚发现。

### 8.2 知识入库（随时添加新资料）

新资料丢进 `data/knowledge/inbox/` → `python scripts\knowledge_ingest.py` → 提候选 → 审核 → CI。
详见 [docs/product/知识入库流程.md](docs/product/知识入库流程.md)。

### 8.3 引用约束（防幻觉的核心）

LLM 写的每句断言必须挂 `finding_id`；后端校验不存在即丢弃。
**LLM 只能重组已有事实，不能发明事实。**

详见 [docs/product/产品形态-MCP.md](docs/product/产品形态-MCP.md)。

---

## 9. 路线图

| 阶段 | 内容 | 门禁 |
|---|---|---|
| **P0（3 周）** | 四个契约 + DFM-103 端到端 + CLI + 3 条样例 | 陌生人 10 分钟跑出第一份报告 |
| **P1（2 周）** | 8 条 full 规则 + 样例 + CI；钟元规则 +10 条 | 规则 CI 全绿，误报 ≤5% |
| **P2（3 周）** | 装配包（DFA）+ MCP + golden demo | agent 能复现报告 |
| **P3** | 出图规范（DXF）/ 标准件（BOM） | 按需 |

**并行**：规则层等钟元 OCR；检测器层不依赖书，现在就能开。

---

## 10. 风险与决策

| 风险 | 对策 |
|---|---|
| 规则全是 draft，没有可执行物 | P0 只做一条规则做穿，再复制 |
| 检测器误报淹没用户 | 先发 8 条 full，误报 ≤5% 才扩 |
| LLM 编造发现 | 引用约束 + 后端校验 |
| 公差规则不可自动化 | 明确标注 manual，只做"模型声明检查" |
| 一人维护不过来 | 内核开源 + 规则分包 |

历史决策（ADR-001~012，含合规线转向与回调）为内部文档，不随本仓库分发。

---

## 11. 目录结构

```
fitspace/
├── README.md               ← 本文
├── docs/
│   ├── 01-08               ← 历史（定位/架构/IR/路线/实验/风险）
│   ├── knowledge/          ← 知识清单、子 agent 规范、公差体系设计
│   ├── product/            ← 产品形态、功能与工作流、缺口与落地
│   └── refs/               ← 原始对话存档
├── spec/
│   ├── checks/             ← 规则 v1 + packs.json + draft/
│   └── semantic_ir.*       ← 早期 IR schema（历史）
├── src/fitspace/           ← tolerance, allocation, ir, compliance, egress, fit3d, adapters, api.py
├── scripts/                ← 校验/导入/抽取/OCR/入库/MCP/公差/STEP 探针
├── mcp-bundle/             ← DSH 配置型 bundle（本地生成；含本机 python 路径，不入库）
├── data/                   ← 书文本、IFC 样本；knowledge/ 与 sops/ 仅本地（gitignored）
├── out/                    ← 实验输出（可重生成）
└── reports/                ← 实验与规则报告（含 SOP 候选报告）
```

---

## 12. 快速开始

```powershell
cd fitspace

# 整包检查（按「方面」运行，默认 general）
python scripts\fitspace_check.py part.step --aspects cnc --out out\check
python scripts\fitspace_check.py part.step --aspects cnc --profile spec\profiles\cnc-steel.json
python scripts\fitspace_check.py part.step --aspects injection --profile spec\profiles\injection-pc.json
python scripts\fitspace_check.py part.step --suggest          # 工艺推断建议

# 公差链评估（读链 JSON，输出 WC/RSS/修正/MC 对比）
python scripts\tol_chain.py spec\chains\gear_gap_demo.json --mc 50000 --out reports\tol-chain.md

# MCP 服务（stdio，供 agent / MCP 客户端调用；工具见 scripts\mcp_server.py）
python scripts\mcp_server.py

# 知识入库：新资料放进 data\knowledge\inbox\ 后执行，正文抽到 data\knowledge\text\
python scripts\knowledge_ingest.py

# 任意真实 STEP：先探测规模（实体/面/包围盒），再逐方面跑
python scripts\part_analyze.py part.step --aspects general,cnc,assembly --timeout 240
python scripts\fitspace_check.py part.step --aspects auto      # 用推断结果
python scripts\fitspace_check.py part.step --aspects cnc --ctx "{\"process\":\"cnc\"}"

# 例：机加工件
python scripts\fitspace_check.py samples\DFM-101\bad.step --aspects cnc --out out\check

# 规则校验（核心 + 草稿）
python scripts\check_spec_validate.py
python scripts\check_spec_validate.py --dir spec/checks/draft

# 全量 CI（格式 + 逐规则 + 方面级严格；进程内执行，约 1 分钟）
python scripts\ci.py

# 规则 CI（违规必中 / 合格为零）
python scripts\ci_rules.py                # 逐规则（26 项）
python scripts\ci_aspects.py --strict     # 方面级 + 样例隔离（严格）

# 单规则调试
python scripts\check_rule.py --rule DFM-101 --step samples\DFM-101\bad.step --expect 1

# 公差 L0 / L1
python scripts\tol_eval.py
python scripts\tol_allocate.py

# STEP 探针自检
python scripts\p0_stage0_step_probe.py --selftest

# 书籍抽取 / OCR（需原文件在 Downloads）
python scripts\extract_books.py
python scripts\ocr_book.py --pdf "<your-downloads>\...pdf" --out data\books\zhongyuan_dfma_ocr.txt
```

---

## 13. 名词表

| 词 | 含义 |
|---|---|
| 规则 | 一条可判定的工程断言（JSON） |
| 检测器 | 从 B-rep 提取特征的纯函数 |
| 特征 | 检测器的结构化输出（孔/圆角/壁厚…） |
| 评估器 | 把特征 + 阈值 → finding 的命名函数 |
| finding | 一条违规证据（含位置、阈值、出处） |
| 规则包 | 一组规则 + 依赖检测器 |
| TASM | 装配公差限（Chase 术语） |
| WC / RSS | 最坏情况 / 统计平方和 |
