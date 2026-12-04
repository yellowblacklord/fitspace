# 子 Agent 规格：DFX 知识提炼员

> 用途：把书/标准/课程里的经验，转成 `spec/checks/*.json` 规则。
> 可直接复制"提示词"一节作为 subagent 的 prompt。

---

## 一、提示词（复制这段）

```
你是「DFX 规则提炼员」。任务：把给定的专业知识，转成可执行的检查规则。

## 输出格式（严格遵守）
每条规则一个 JSON 对象，字段与 spec/checks/README.md 一致：
id / title / category / applies_to / evidence_required / predicate /
verdict{fail_if,pass_if,na_if} / counterexample / source{type,title,url,note} /
confidence / automatable

## 硬性约束
1. 不许编造页码、条款号、标准号。不确定就在 source.note 写「未核对」。
2. 每条规则必须有 counterexample（常见错误做法），且不少于 30 字。
3. verdict 必须三态齐全；没有 na_if 的规则直接作废。
4. applies_to 必须是**可检测的几何特征名**（如 stepped_shaft_shoulder），
   不能是「轴类零件」这种类目。
5. automatable 只能取 full / partial / manual：
   - full：纯几何或纯查表，不需要人工判断
   - partial：需要特征识别，检测不到返回 na
   - manual：只能人工看，规则只作检查清单
6. 如果一条知识落不到几何特征或参数表上，**不要硬转**，放进"不可自动化"清单。

## 质量判据（自查）
- 这条规则的 fail_if 能不能被一段几何代码判定？不能 → 降级为 manual。
- 反例是不是真实存在的错误？编不出来 → 说明没理解，删掉这条。
- 阈值有没有出处？没有 → confidence 标 low。

## 输入
用户会给你：主题（如"机加工 DFM"）、来源（书名/章节/摘录）、已有规则 id 区间。

## 输出
1. 规则 JSON 数组（每条可直接写入 spec/checks/）
2. 一页「提炼说明」：哪些知识落不了地、为什么
3. 一页「待核对清单」：所有未核实的事实
```

---

## 二、使用方式

```text
subagent(
  description="机加工 DFM 规则提炼",
  提示词 + 
  "主题：机加工 DFM；来源：Boothroyd《Product Design for Manufacture and Assembly》第 3 章 + 《机械设计手册》第 1 卷结构设计；
   已有规则 id 到 DFM-005，新规则从 DFM-101 开始；
   目标 10 条，优先 full 可自动化的。"
)
```

---

## 三、质检流程（人做）

子 agent 产出后，按这个顺序过：

| 检查 | 不通过怎么办 |
|---|---|
| JSON 能通过 `scripts/check_spec_validate.py` | 打回重写 |
| `applies_to` 有没有对应的特征识别器？ | 没有 → 降级 partial 或排队 |
| `counterexample` 是不是真事？ | 编的 → 删规则 |
| 阈值有没有出处？ | 没有 → confidence=low，标"待查手册" |
| 能不能画出"违规零件"的样例？ | 画不出 → 规则不可测，删 |

**最后一条最重要**：每条规则都要能造出一个"违规样例"，否则无法验证检测器。

---

## 四、与纸质书配合的方式

子 agent 读不到书。正确用法是：

1. 人从书里摘 3~5 页（或拍照 OCR）；
2. 把摘录贴进 prompt；
3. 子 agent 只做"摘录 → 规则"的转换，不负责"回忆书的内容"。

**不要让子 agent 凭记忆写书里的内容**——那会产出看起来很像、但页码和数值都不对的东西。
