# 如何发布

这个目录已经是**可直接上传的干净副本**。三种方式，按你机器情况选。

## 方式 A：Git for Windows（推荐）

```powershell
# 1. 安装：https://git-scm.com/download/win
# 2. 在 GitHub 建空仓库（不要勾 README / .gitignore / license）
cd fitspace-public
git init
git add .
git commit -m "Initial public release: rule engine, detectors, samples, CI"
git branch -M main
git remote add origin https://github.com/yellowblacklord/fitspace.git
git push -u origin main
```

首次 push 会弹浏览器登录（Git Credential Manager），**不需要手贴 token**。

## 方式 B：GitHub Desktop

1. 安装 GitHub Desktop → `File > Add Local Repository` → 选 `fitspace-public`
2. `Publish repository` → 取消勾选 "Keep this code private"
3. 仓库名建议 `fitspace`

## 方式 C：网页上传

1. 新建空仓库 → `Add file > Upload files`
2. 把 `fitspace-public` 里的文件夹拖进去
3. 注意：网页上传对多层目录不友好，文件多时容易漏，建议用 A 或 B

## 发布后检查

- [ ] 首页 README 正常渲染
- [ ] `samples/` 里的 STEP 能点开
- [ ] 无痕窗口打开，确认没有不该出现的内容
- [ ] 仓库 Description 填：`可执行的设计规范检查器：STEP → 规则 → 带出处的审查报告`
- [ ] Topics 加：`cad` `dfm` `design-review` `opencascade` `mechanical-engineering`

## 不要提交的东西（.gitignore 已覆盖）

书籍抽取文本、IFC 样本、`out/`、个人对话存档。

## 首次发布建议

先私有建仓 → 自己看一遍 → 再转公开。转公开的操作不可逆（会有索引/缓存），看过再放。
