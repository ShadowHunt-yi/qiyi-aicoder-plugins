---
marker: qiyi-aicoder-en-self-repo
managed-by: qiyi-aicoder-en
---

# qiyi-aicoder-en 开发仓标志（DEV-REPO-MARKER）

本文件是 qiyi-aicoder-en skill「开发仓自我识别」机制 is_self_repo 的显式哨兵
——它存在、且含上方 frontmatter 的 marker 暗号，就代表「当前目录是
qiyi-aicoder-en 的开发仓本体」。

## 作用
qiyi-aicoder-en 有双身份：既给业务项目装 AI 编程环境，自己又是开发仓。本标志
让 skill 在自家仓里运行时认出「这是自家」，从而跳过「给业务项目装环境」的动作
（不装 .qiyi/sixpack、不删全局 ~/.claude/agents/ 的 qiyi 系列 agent），避免自伤。

## 识别机制
is_self_repo(project_root) 三判据皆真才认定开发仓：
1. 项目根目录名 == qiyi-aicoder-en；
2. 项目根存在本文件 DEV-REPO-MARKER.md；
3. 本文件含 frontmatter 暗号 marker: qiyi-aicoder-en-self-repo。
判据只校验「文件存在 + marker 暗号」、不解析正文——正文可自由编辑补充，但请勿
改动顶部 frontmatter 的 marker 行。

## 请勿删除 / 移动 / 改名 / 改 marker
删、改名、或改掉 marker 暗号 → 开发仓被误判成普通业务项目 → auto-heal 会误删
开发机全局 qiyi 系列 agent、主 agent dispatch 全失败。这是机制级保护，勿手动移除。

## 不随 plugin 发布
本文件不在 bump.sh 发布白名单，业务项目 /plugin install 装 skill 不会带上本
文件——故业务项目永不被误判为开发仓。
