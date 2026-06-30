# 贡献指南

欢迎提交 Issue 和 PR。

## 提交 Issue

- Bug：附复现步骤、操作系统、Claude Code 版本
- 建议：说明使用场景

## 提交 PR 前请先开 Issue 讨论

方向统一后再动手可以省时间。

## Skill 命名

所有自建 skill 使用 `qiyi-` 前缀，避免和其他 skill 冲突。

## 禁止在 PR 中包含

严禁把下列内容 commit：

- 任何凭证（app_secret、API key、password）
- 飞书 user_access_token / tenant_access_token
- 数据库密码 / 云厂商凭证
- 客户 PII（身份证、手机号明文）
- 硬编码绝对用户路径

推送前本地跑 `bash scripts/sanitize-check.sh`，必须退出码 0。

## SKILL.md 结构建议

```
---
name: qiyi-<name>
description: 一句话描述（会被 Claude 用来判断何时触发）
triggers:
  - /qiyi-<name>
  - 触发词 1
---

# qiyi-<name> — 标题

## 概述
## 流程（分 Step）
## 约束
## Selftest
```

## License

贡献内容视为以 MIT 协议授权。
