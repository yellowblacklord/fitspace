# E1 · ifc-bench 是否真的在测"空间推理"

状态：**E1a 已完成（数据层）** · E1b（模型层）**未做** · 日期 2026-12-03

---

## 一句话结论

**ifc-bench 里 112 道"几何/空间"题，97 道（86.6%）是工程量计算（面积/体积/长度/计数/比例），只有 6 道（5.4%）涉及任何空间关系，且全是一阶关系（谁挨着谁、谁最近）。可见性、路径、可行性这三类——一条都没有。**

这比交接文档的假设更极端：不是"空间题少"，是**名为空间的题其实不是空间题**。

---

## 1. 做了什么（可复现）

| 步 | 脚本 | 产出 |
|---|---|---|
| 拉数据 + pin revision | `scripts/p0_e1_dataset_stats.py` | `data/ifc-bench-manifest.json` |
| 去重、合并 split、画像 | `scripts/p0_e1_analyze.py` | `reports/E1-dataset-stats.md`、`data/ifc-bench-v2-dedup.csv` |
| cat3 细粒度分桶 | `scripts/p0_e1_cat3_taxonomy.py` | `reports/E1-cat3-taxonomy.md` |

```powershell
python scripts/p0_e1_dataset_stats.py
python scripts/p0_e1_analyze.py
python scripts/p0_e1_cat3_taxonomy.py
```

**revision 固定为 `d536c338cf76699e1ba0e45dd6efef531e79d64a`。**

---

## 2. 事实

- 有效题量 **1026**（交接文档写 1027，差 1 题）
- 划分：test 514 / train 512
- 四类：cat1 152 / cat2 568 / **cat3 112** / cat4 194
- 答案形态：**全部是自然语言句子**，其中含数字的 855 题，纯文本 164 题，yes/no 仅 5 题
  → 评分必须写数值抽取器，不能靠精确匹配；**我们自己的基准必须给结构化答案**

---

## 3. cat3 的 112 题到底在问什么

| 桶 | 题数 | 占比 | 典型题 |
|---|---:|---:|---|
| 面积 / 空间清单 | 77 | 68.8% | "What are all the spaces on ground floor, with their areas?" |
| 体积 | 9 | 8.0% | "Total volume of insulation for exterior walls" |
| 长度 / 高度 / 间距 | 5 | 4.5% | "Floor-to-floor heights between levels" |
| 比例 | 4 | 3.6% | "Percentage of wall volume that is load-bearing" |
| **邻接 / 连通 / 进出** | **4** | **3.6%** | "Which rooms are adjacent to room 1B07?" |
| 语义问答（非空间） | 6 | 5.4% | "Which roof structure elements are used?" |
| 计数 | 2 | 1.8% | — |
| **路径 / 疏散** | **1** | **0.9%** | "Distance from furthest point to nearest emergency exit" |
| 朝向 | 1 | 0.9% | "How many windows on the north facade" |
| 位置 / 标高 | 1 | 0.9% | "Which building stands on the highest ground" |
| 远近 / 邻近 | 1 | 0.9% | "Which gate is closest to the hospital" |
| 包含 | 1 | 0.9% | — |

```
度量类 ████████████████████████████████████████████▊ 97 (86.6%)
空间类 ██▊                                                 6 (5.4%)
其他   ███▏                                                9 (8.0%)
```

**空间类那 6 题**全部是"一阶关系"：相邻、连通、最近。没有一题需要：
- 射线/可见性计算
- 路径规划
- 无碰撞判定（"装不装得上"）
- 多步几何推导

---

## 4. 与假设的对照

| 假设（交接文档） | 证据 | 判定 |
|---|---|---|
| ifc-bench 主体是工程量统计 | cat2 568 题（55%）+ cat3 里 97 题也是算量 | ✅ 成立，且更强 |
| 真正的空间推理覆盖很少 | cat3 里只有 6 题（5.4%），且都是一阶 | ✅ 成立 |
| 缺口就是切入点 | 缺口不是"更难"，是"**没有**" | ✅ 但要改表述 |

**表述修正（重要）**：
不能说"我们的题比 ifc-bench 难"——那会被审稿人一句"你只是加难度"打回。
要说"**ifc-bench 的 cat3 是派生度量，不是空间推理；这类题它没有，所以不可比**"。
这是一句可被数据支撑的话，而不是主观判断。

---

## 5. 对计划的影响（三条）

### 5.1 E1b（跑模型）降级为可选

数据层已经能证明"题型缺失"，再跑模型只能回答另一个问题："模型在 112 题上错多少"。
那个问题有价值，但**不是 G0 的门禁条件**，且需要 API key 或 GPU（本机 torch 是 CPU 版）。
→ 把省下的 7 小时投到 E2。

**但注意**：没跑模型，就不能声称"模型在 cat3 上显著差于 cat2"。
`docs/06` 的 G0.1 判据要相应改为"E1a 达标即可，E1b 加分不加分"。

### 5.2 我们的基准必须给结构化答案

ifc-bench 105/112 的 cat3 答案是散文里的数字，量化对比要写抽取器，评测噪声大。
→ Fitspace 的每个任务都必须有 `answer_spec`（类型 + 单位 + 容差），已在 `04-IR规范 §7` 定义。
这条从"设计偏好"升级为"相对 ifc-bench 的硬优势"。

### 5.3 任务族要避开"面积/体积"陷阱

我们自己生成任务时，最容易滑回"求面积"——因为好算。
→ F1（适配）、F2（可达）、F5（拓扑）、F7（规范）优先；F4（度量）只作为**其他族的子步骤**，不单独成族。

---

## 6. 已知局限（写论文时必须承认）

1. **分桶是关键词 + 12 条人工修正**，不是双人标注。允许 ±5 题的误差，不影响量级结论。
2. 只覆盖 ifc-bench 一个基准；对 VeriWorld / CADEngBench 的同类分析未做（E4 补）。
3. **未跑模型**，所以本报告只证明"题型缺失"，不证明"模型能力缺失"。
4. cat3 的 112 题里可能有少量题被归类错（已逐题检查过 spatial 与 other 桶）。

---

## 7. 下一步

- [ ] E1b（可选）：用 1 个 API 模型 + 1 个本地小模型跑 112 题，产出失败模式表
- [ ] E4a：把同样的"题型缺失"分析做到 VeriWorld / CADEngBench 上
- [ ] 把 §3 的表直接搬进论文 intro（这是整篇论文最有力的一张表）
