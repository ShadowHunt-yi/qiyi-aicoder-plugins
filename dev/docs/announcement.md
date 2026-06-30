# Qiyi AI Coder Plugins — 安装指南

## 一句话

Qiyi AI Coder Plugins 是 Claude Code 插件集，提供 AI 编程环境管理、上下文续跑、飞书集成等能力。

仓库地址：https://github.com/qiyi-workflow/qiyi-aicoder-plugins

---

## 前置条件（1 分钟自检）

- **有 Claude Code CLI**：终端里 `claude --version` 能打印版本号。没有？见 https://claude.ai/code
- **有 git 命令**：`git --version` 有输出

两项都 ✓ 就继续。

---

## 怎么装（1 条命令）

在 Claude Code 中执行：

```bash
# 添加插件源
/plugin marketplace add https://github.com/qiyi-workflow/qiyi-aicoder-plugins.git

# 安装需要的 skill
/plugin install qiyi-aicoder-en@qiyi-aicoder-plugins
/plugin install qiyi-context@qiyi-aicoder-plugins
/plugin install qiyi-feishu@qiyi-aicoder-plugins
```

---

## 怎么升级

```bash
/plugin marketplace update qiyi-aicoder-plugins
```

---

## 当前收录

| Skill | 作用 |
|-------|------|
| qiyi-aicoder-en | 环境管家——建立/检查/修复 AI 编程环境 + 备齐 9 个 agent |
| qiyi-context | 上下文续跑——clear 前保存状态，恢复时自动读回 |
| qiyi-feishu | 飞书集成——评论收敛 + mermaid 转飞书画图 |

---

## 遇到问题怎么办

- **Skill 未生效**：重启 Claude Code CLI
- **安装失败**：确认 Git 已配置，且能正常访问 GitHub

其他问题：
- 在 GitHub 提 issue：https://github.com/qiyi-workflow/qiyi-aicoder-plugins/issues
