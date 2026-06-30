# <W编号> RFC — <一句话标题> v<version>（<状态>）
<!-- 模板：templates/pack/rfc.tmpl.md（RFC 起草薄模板·D7=C·随 skill 分发·照此填空） -->
> 结构遵循 qiyi-feishu-comment 四章法（完整方案 / 用户决策 / 复杂决策 / 变更记录）——
>   结构权威源在收敛器·本模板不复制，只补收敛器不管的门禁要素↓
> 飞书 SoT（冲突以飞书为准）：<URL>
> SCENE=<S1|S2|S3>｜STORY=<W编号>｜version: v<version>
> 价值锚点：<1 句真目标·给 D 层「范围漂移」当锚>
> 评审机制：本 RFC 评审走 qiyi-feishu-comment（飞书内闭环·第 2 章决策表是唯一待拍板入口）

## 起草必填 ① 门禁 6 要素 + 契约三键（A 层门禁当场可验·治契约债）
> 门禁 6 要素 = id / grep / file / story / test_id / api_schemas（门禁 check_a 消费 id/grep/file/story·
>   check_c 消费 test_id·check_b 消费 api_schemas）。⛔ 禁 token 等词表外字段。
> 改名/新建类锚：file 照填**交付态新名**（文件真存在性留 Evaluator check_a 兜底）。
> AC 惯例（DR4·防死代码假绿）：能力类 Story（接线/新 section/新命令）必含 1 条「真跑用户入口验 stdout」AC。

```yaml
design_points:
  - id: <W编号-S1-DP1>           # 非泛词·可被 grep 命中
    grep: <代码可 grep 的具体 token>
    file: <相对 code-root 主载体·改名类指交付态新名>
    story: <W编号-S1>
acceptance:
  - ac: AC1
    test_id: test_<具体名>        # 形如 test_*
    story: <W编号-S1>
api_schemas:
  <接口名>: { fields: [<真字段全集>] }   # 无外部接口留空·缺字段标 TODO（禁省字段·反模式 4）
```

## 起草必填 ② 流程图（>=1 张·必 mermaid + text 双写·D4）
> 飞书双写铁律：每张 mermaid 图同时产出两块、同源渲染——
>   块 1 ` ```mermaid `（给人看·飞书自动转白板）+ 块 2 紧贴其下 ` ```text `（给 AI 读·fetch_doc 可读回）。
> ⛔ 防漏写 text 块（白板读回只剩空壳·源码全丢）。flowchart 用 TD 方向（禁 LR）。

```mermaid
flowchart TD
  A[现状问题] --> B[方案]
  B --> C[目标态]
```
```text
flowchart TD
  A[现状问题] --> B[方案]
  B --> C[目标态]
```

## 起草必填 ③ 工件落位（本 W 产出落 dev/{W}/·引用 artifact-layout.md·D8/D9）
> 工件目录协议权威源 = `templates/pack/artifact-layout.md`（单一正本·本模板只引用不复制）。
> 本 W 临时产物（contract/stories/subagent-share）进 `dev/{W}/`；成品代码 + `tests/{story}/` 留 code-root。

## 起草必填 ④ project_kind 伸缩（5 类·流程图/风险/安全节按类型轻重伸缩）
> project_kind 5 类（catalog·与 qiyi_env_check.VALID_PROJECT_KINDS 正本一致·禁编造）：
>   skill_natural_language / skill_with_python / cron_task / java_backend / java_vue_fullstack。
> 按类型轻重伸缩——java 全栈/后端重档（流程图/风险/安全节全写）；纯自然语言 skill 轻档（精简流程图、风险/安全可略）。
> 本 W 的 project_kind=<填一类>。

## 起草必填 ⑤ 新机制准入三问（准入律·W27 §1.8·涉及新机制/新检查/新工件的 RFC 必答）
> 1. 谁消费？——新机制有真实调用方且真接进主路径吗（⛔ 拒绝 def 完不接线的死代码上线）。
> 2. 增加哪些副本/同步点？——每个新副本有保障吗（测试守 + 文档同步 + 将来退役的 denylist/清存量配套）。
> 3. 既有机制能覆盖吗？——能复用就不另立新机制（防同步点继续膨胀）。**无保障副本不准入**。

# 注：四章正文结构（# 1 完整方案 / # 2 用户决策 / # 3 复杂决策 / # 4 变更记录）
#     由 qiyi-feishu-comment 第一次收敛时生成·模板不预置（D7=C·避免两处定义漂移）
