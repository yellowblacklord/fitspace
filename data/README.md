# data/
此目录**不放数据**。原始数据要么有版权，要么体积大，需要自行获取。

| 数据 | 用途 | 获取方式 |
|---|---|---|
| 《机械设计手册》《面向制造和装配的产品设计指南》等 | 规则来源 | 自行购买纸质书 / 用 `scripts/extract_books.py` 抽取 |
| Boothroyd《Product Design for Manufacture and Assembly》 | DFA 规则 | 同上 |
| Chase 公差论文 | TOL 规则 | 同上 |
| ifc-bench 样本 | 早期实验 | 原始项目地址 |
| NIST AM Bench STEP | 真实零件验证 | 已在 `samples/real/`（公共领域） |

> 书籍抽取出的文本**不随仓库分发**，`.gitignore` 已排除 `data/books/`。
