# Qiyi AI Coder Plugins

Claude Code 插件集，提供 AI 编程环境管理、上下文续跑、飞书集成等能力。

通过 Claude Code **插件市场（marketplace）** 分发，按需选装。

## 适用范围

- **访问**：任何安装了 Claude Code CLI 的开发者
- **平台**：Mac / Linux / indows 10+

## 安装（marketplace 模式）

在 Claude Code 中执行：

```bash
# 1. 添加插件源（一次性）
/plugin marketplace add https://github.com/qiyi-workflow/qiyi-aicoder-plugins.git

# 2. 安装需要的 skill（按需选装，不必全装）
/plugin install qiyi-aicoder-en@qiyi-aicoder-plugins
/plugin install qiyi-context@qiyi-aicoder-plugins
/plugin install qiyi-feishu@qiyi-aicoder-plugins
```

安装后自动生效（skill 按其 description 触发）。

**更新**：`/plugin marketplace update qiyi-aicoder-plugins`

**卸载**：`/plugin uninstall qiyi-aicoder-en@qiyi-aicoder-plugins`

## 当前收录

| Skill | 作用 | 版本 |
|-------|------|------|
| qiyi-aicoder-en | 环境管家——在任意代码项目建立/检查/修复 AI 编程环境 + 备齐 9 个 agent |  |
| qiyi-context | 上下文续跑——clear 前保存状态，恢复时自动读回 |  |
| qiyi-feishu | 飞书集成——评论收敛 + mermaid 转飞书画图 |  |

## 使用前提

- [Claude Code](https://claude.ai/code) CLI
- Git

## 设计哲学

- **记忆外部化**：skill 产出写进 memory，不假设下次会话记得
- **双保险防丢失**：关键 prompt 同时落盘 + 终端打印
- **零菜单**：展示清单 + Recommended，用户回 `ok` 即执行
- **不自动破坏**：/clear、rm、push 等操作永远要用户明确触发

详见 [docs/philosophy.md](docs/philosophy.md)。

## 约定

所有 skill 使用 `qiyi-` 前缀，避免和其他 skill 冲突。

## License

MIT
