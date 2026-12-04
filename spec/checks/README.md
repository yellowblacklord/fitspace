# 检查规则格式（v0）

> 一条规则 = **一个可判定的工程断言** + **出处** + **反例**。
> 规则是数据，不是代码：新增规则不改程序。

---

## 1. 为什么是这个格式

视频、手册、老师傅的经验，最后都要落到三个问题上：

1. **什么时候适用**（特征签名）
2. **判什么**（几何/参数条件）
3. **凭什么信**（出处 + 置信度）

缺了第 3 条，规则库就退化成一堆"AI 觉得不对"。

---

## 2. 字段

```json
{
  "id": "DFM-002",
  "title": "阶梯轴肩应有退刀槽",
  "category": "manufacturability",       // fit | manufacturability | assembly | clearance | tolerance
  "applies_to": "stepped_shaft_shoulder",
  "evidence_required": ["shoulder_face", "mating_bore_corner", "groove_present"],
  "predicate": "if mating_bore.seats_on(shoulder) and not groove_present then warn",
  "verdict": { "fail_if": "no relief feature within 0.5×pitch of the shoulder", "pass_if": "relief groove or undercut present", "na_if": "bore corner is chamfered AND shaft end is clear of the shoulder" },
  "counterexample": "用孔口倒角代替退刀槽：看似省一道工序，实际装配时轴肩先碰到孔口倒角，接触面变成线接触，应力集中且无法保证端面贴合。",
  "source": { "type": "video", "title": "机械设计中最容易被误解的特征", "url": "https://www.bilibili.com/video/BV1523T65ESe/", "note": "内容未能自动抓取，由人工转述" },
  "confidence": "medium",
  "automatable": "partial"
}
```

### 2.1 `applies_to`：特征签名

必须是**可检测的特征名**，不是"轴类零件"这种类目。检测器负责把几何映射到签名；
检测不到就返回 `na`，不算失败。

### 2.2 `predicate`：人话 + 伪代码

一行人能读懂的判定，加一行伪代码。**不要写成代码**——代码由实现决定，规则只描述意图。

### 2.3 `verdict`：三态

`fail_if` / `pass_if` / `na_if` 都要写。
**只写 fail_if 的规则是危险的**：它会把"不适用"也判成违规。

### 2.4 `counterexample`：必填

这是规则库里最值钱的部分——它记录了"常见的错误做法长什么样"。
没有反例的规则，多半是从手册上抄的定义，不是经验。

### 2.5 `source` + `confidence`

- `source.type`: `video` | `handbook` | `standard` | `expert` | `inferred`
- `confidence`: `high`（标准条文）/ `medium`（教材、专家）/ `low`（推断、单一来源）
- **视频类来源必须标注"内容是否人工核对"**，因为自动抓不到。

### 2.6 `automatable`

| 值 | 含义 |
|---|---|
| `full` | 几何 + 参数可直接判定 |
| `partial` | 需要特征检测器识别，检测不到就 `na` |
| `manual` | 只能人工判断，规则只作为检查清单 |

---

## 2.7 v1 新增字段（能跑、能验、能管）

| 字段 | 必填 | 作用 |
|---|---|---|
| `severity` | 发布必填 | `blocker` / `major` / `minor` / `info`；报告排序与 CI 门禁 |
| `scope` | 否 | 规则生效条件（工艺、零件类型），避免误报 |
| `detector` | full/partial 必填 | 依赖哪个检测器（`{"name","params"}`），缺检测器自动 `na` |
| `evidence_spec` | 发布必填 | 报告必须展示哪些证据，缺一不给过 |
| `fix_hint` | 否 | 建议器的约束模板，防止自由发挥 |
| `samples` | 发布必填 | `{"violating","passing"}` 两个样例模型，规则 QA 用 |
| `precision_target` | 发布必填 | 上线门槛（如 0.95），低于目标不进默认包 |
| `version` / `supersedes` | 发布必填 | 规则版本管理 |

**上线六条门禁**见 [docs/product/产品功能与工作流.md](../../docs/product/产品功能与工作流.md) §6。

---

## 3. 怎么写一条新规则（流程）

1. 从视频/手册里抄下**一句断言**（一句话，不超过 40 字）。
2. 问：**反例是什么？** 想不出来就说明还没理解，先别入库。
3. 问：**需要什么证据才能判？** 列成 `evidence_required`。
4. 问：**判不了的时候怎么返回？** 写 `na_if`。
5. 标置信度，标可自动化程度。
6. 跑 `scripts/check_spec_validate.py` 校验格式。

---

## 4. 已入库

| id | 标题 | 可自动化 |
|---|---|---|
| DFM-001 | 多面配合时只让两个基准面贴合 | partial |
| DFM-002 | 阶梯轴肩应有退刀槽 | partial |
| DFM-003 | 最小壁厚（按工艺给阈值） | full |
