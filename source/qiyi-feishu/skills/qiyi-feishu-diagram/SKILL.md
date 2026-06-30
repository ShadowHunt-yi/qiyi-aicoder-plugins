---
name: qiyi-feishu-diagram
description: 飞书画图 skill（qiyi-feishu plugin）——把 mermaid 脚本渲染成飞书白板【原生可编辑图】（非图片），双写 ```text 块 AI 可读回。⚠️ 临时方案（过渡期触发词收窄）：当前仅【直转图】（mermaid 自动转可编辑图·11 图种 flowchart/sequence/class/state/er/mindmap/timeline 等）✅ 立即可用；精绘图（组织架构语义配色）✅可用（生成器 `mindmap_gen.py`）/ 手画图（用例图等）🚧开发中，过渡期纯手画图（用例图/架构变更对比）暂仍由 feishu-diagram 承接（根治：diagram 生成器开发完 → 退役 feishu-diagram → 放开触发词）。当用户说「把 mermaid 画进飞书 / 飞书原生可编辑图 / 飞书白板 mermaid / qiyi-feishu-diagram」时触发。
triggers:
  - /qiyi-feishu-diagram
  - 把 mermaid 画进飞书
  - mermaid 转飞书白板
  - 飞书原生可编辑图
  - 飞书 mermaid 画图
---

# qiyi-feishu-diagram — 飞书画图统一 skill

> **自研飞书画图流程**。

## 1. 这个 skill 解决什么（定位）

把 mermaid 脚本 / 画图需求渲染成飞书白板**原生可编辑图**（非静态图片），产出 **AI 和人同时可读** 的图：

- **给人看**：飞书原生节点（mind_map / composite_shape / table_uml / life_line 等）白板可视化、可拖拽编辑。
- **给 AI 读**：双写 ` ```text ` 块装**同源** mermaid / JSON 脚本，`fetch_doc` 读得回（白板读回只剩 `<whiteboard token=.../>` 空壳、源码全丢；`text` 块原样可读回）。

目标完整替代旧 feishu-diagram（Board API 手画 shape+connector）。⚠️ **临时方案（过渡期并存）**：本次先重组（直转图✅可用·精绘/手画生成器🚧待开发），feishu-diagram **暂不退役**、继续承接手画图能力；待 diagram 生成器开发完成再退役（详见 §10）。

## 2. 三种渲染方式（选哪种）

| 方式 | 触发 | 路径 | 开发状态 |
|------|------|------|---------|
| **直转图** | 通用图，接受飞书默认样式 | mermaid → `create_doc`/`update_doc` 写 ` ```mermaid ` 块 → 飞书自动转可编辑图 | ✅ **立即可用**（飞书官方解析） |
| **精绘图** | 组织架构，需语义配色 + 双向 + 多行 | 生成器算布局配色 → `create_board_nodes` 建 `mind_map` 节点 | ✅ **可用**（`scripts/mindmap_gen.py` ·  实现） |
| **手画图** | 用例图 / 变更对比 / 手控布局 | 生成器算坐标 → `create_board_nodes` 建 `shape`+`connector` | 🚧 **生成器待开发**（规范先落 · 承接 feishu-diagram） |

### 2.1 选图指南（决定走哪条路径）

```mermaid
flowchart TD
  START[画图需求] --> Q1{需精确语义配色或双向布局}
  Q1 -->|否·通用图接受默认| DIRECT[走直转图·写mermaid块]
  Q1 -->|是| Q2{是组织架构树}
  Q2 -->|是| FINE[走精绘图·mind_map节点]
  Q2 -->|否·需手控坐标或变更对比| HAND[走手画图·shape加connector]
```

```text
flowchart TD
  START[画图需求] --> Q1{需精确语义配色或双向布局}
  Q1 -->|否·通用图接受默认| DIRECT[走直转图·写mermaid块]
  Q1 -->|是| Q2{是组织架构树}
  Q2 -->|是| FINE[走精绘图·mind_map节点]
  Q2 -->|否·需手控坐标或变更对比| HAND[走手画图·shape加connector]
```

**口诀**：通用图 → 直转（零开发即用）；要语义配色 / 双向 → 精绘 mind_map；要手控坐标 / 变更对比 → 手画 shape+connector。

## 3. 直转图（✅ 立即可用）

mermaid 脚本写进 ` ```mermaid ` 块，`create_doc` / `update_doc` 时飞书**自动转成可编辑图**（非静态图片：class→`table_uml` / sequence→`life_line` / mindmap→`mind_map` / flowchart→`composite_shape`+`connector` 等原生节点）。

**覆盖 11 种飞书原生图种**：

| mermaid 语法 | 用途 | 直转产物示例 |
|-------------|------|------------|
| `flowchart` | 流程 / 架构 | composite_shape + connector |
| `sequenceDiagram` | 多方交互时序 | life_line |
| `classDiagram` | 类 / 接口结构 | table_uml |
| `stateDiagram` | 状态流转 | composite_shape + connector |
| `erDiagram` | 数据模型 ER | 实体节点 |
| `mindmap` | 思维导图 / 层级树 | mind_map |
| `timeline` | 时间线 | 时间线节点 |
| `gantt` | 甘特图 | 甘特节点 |
| `pie` | 饼图 | 饼图节点 |
| `quadrantChart` | 四象限 | 象限节点 |
| `xychart` | 坐标图 | 坐标节点 |

> ⛔ **journey / gitGraph 飞书不支持**直转 → 走手画图或降级提示用户。
> ⚠️ **直转样式不可控**：配色 / 左右布局用飞书默认，`:::classDef` 自定义配色会**报错**。需精确语义配色 / 双向布局 / 多行节点 → 走精绘图（§4）。

## 4. 精绘图（✅ 生成器可用 · `scripts/mindmap_gen.py`）

组织架构树渲染成飞书原生 `mind_map` 白板，语义配色 + 双向布局 + 多行节点。**生成器已实现**：`scripts/mindmap_gen.py`（ · BMAD + TDD · 30 测试 + 真集成对账黄金白板）。

**用法**：输入缩进树文本（§1.6.4 格式：2 空格缩进 / `名称 [标注]`），调 `generate_mindmap_payload(indent_text, color_strategy, annot_semantic)` → 返回 `create_board_nodes` 入参 JSON 数组（行政用 `admin_color` + `admin_annotation`、预算用 `budget_color` + `budget_annotation`）→ 把数组传给 MCP `create_board_nodes` 建白板。预算配色按**真实标注词 → 责任中心类型 → 色**两级映射（成本中心蓝 / 经营性·区域绿 / 根金），未知标注报警；详见 RFC  §1.6.3 + 代码常量表 `BUDGET_ANNOT_TO_CENTER` / `BUDGET_CENTER_COLORS`。

### 4.1 配色规范 （Ant Design 色板·底色档1 + 边框档6）

**行政组织 = 层级深浅**（同色系明度递减·零配置不按业务线）：根深 → 一级中 → 二级浅，逐层明度递减。

**预算组织 = 责任中心三色**（按责任中心类型上色）：

| 责任中心 | 底色 | 边框 | 色名 |
|---------|------|------|------|
| 利润中心 | `#F6FFED` | `#52C41A` | 极光绿 |
| 成本中心 | `#E6F7FF` | `#1890FF` | 拂晓蓝 |
| 费用中心 | `#E6FFFB` | `#13C2C2` | 明青 |
| 汇总层 | `#F5F5F5` | `#D9D9D9` | 中性灰 |
| 根节点 | `#FFE7A8` | `#FAAD14` | 金盏黄 |

### 4.2 布局分流（D2 · 按节点数程序控左右）

| 规模 | layout | 左右分流策略 |
|------|--------|------------|
| ≤ 50 节点 | `up_down` | 全往下 |
| > 50 节点 | `left_right` | 贪心按子树规模程序控左右（大子树均分两侧） |

### 4.3 mind_map JSON 结构（范本 `Ri2ewUeSjhfs9xbpllpcxAdwnqc` 实测）

- **根节点**：`mind_map_root{layout, line_style:"round_angle", left_children:[...], right_children:[...]}`；双向 = `left_children` / `right_children` 分两组。
- **一级子节点**：`mind_map_node{layout_position:"left"|"right", parent_id, children:[...], collapsed:false}`（**仅 `left_right` 一级填 `layout_position`**）。
- **二级起子节点**：同上**去掉 `layout_position`**（继承父侧）。

```json
// 根节点
{ "id":"g", "type":"mind_map", "x":0, "y":0,
  "mind_map": { "parent_id":"" },
  "mind_map_root": { "layout":"left_right", "line_style":"round_angle",
    "type":"mind_map_round_rect", "left_children":["c1"], "right_children":["c2"] },
  "text": { "text":"根节点\n第二行" },
  "style": { "fill_color":"#FFE7A8", "fill_opacity":100,
    "border_color":"#FAAD14", "border_style":"solid", "border_width":"extra_narrow" } }
// 一级子节点（仅一级填 layout_position）
{ "id":"c1", "type":"mind_map", "x":0, "y":0,
  "mind_map": { "parent_id":"g" },
  "mind_map_node": { "parent_id":"g", "layout_position":"left",
    "type":"mind_map_round_rect", "children":[], "collapsed":false },
  "text": { "text":"一级节点\n负责人" }, "style": { } }
```

**坑（精绘图专属）**：
- 节点级 `layout` 被**忽略**（只根节点 `mind_map_root.layout` 生效）。
- 单树子节点 `x/y` 被**无视** → **全给 0** 交飞书自动排布。
- 创建时**必过滤只读字段**（`get_board_nodes` 读回会带、写时去掉）：`z_index` / `*_color_type` / `border_opacity` / `theme_*` / 实际算出的 `x/y/width/height`。

## 5. 手画图（🚧 生成器待开发 · 规范先落 · 承接 feishu-diagram）

用例图 / 变更对比 / 手控布局图，生成器算坐标 → `create_board_nodes` 建 `shape`+`connector`。承接 feishu-diagram 全部画图规范，本节先落规范，生成器后续 Story 开发。

### 5.1 变更语义 4 色

| 语义 | 颜色 |
|------|------|
| 原逻辑 | `#F0F4FC`（浅蓝灰） |
| 新增 | `#DFF5E5`（浅绿） |
| 修改 | `#FEF1CE`（浅黄） |
| 删除 | `#BBBFC4`（灰） |

图例三椭圆横排置顶；**颜色 ≤ 3**（删除场景才用第 4 色灰）。

### 5.2 各图规范（承接 feishu-diagram）

- **用例图**：actor 小人 `composite_shape type=actor` + 统一椭圆 + `straight` 直线 + 边界 `narrow`。
- **架构图**：系统能力视角 + 层级框白底 `fill_opacity=0` + 模块标色 + 业务域分组。
- **流程图**：紧凑一页 + 节点宽 120~160 文字 2~6 字 + 折线 `polyline`；⛔ 禁间距 > 40 / 单列 > 8 / 文字 > 8 字。
- **实体图**：中文名不带「表」字 + 已有表 `#F0F4FC` + 业务域分区虚线框 + 跨域虚线 / 域内实线。

**布局四原则**：亲密 / 对齐 / 对比 / 重复。
**线条规则**：⛔ 禁交叉 / 禁穿图 / 先摆后连 + 实虚线区分 + 箭头统一 + 平行 ≥ 8px。

### 5.3 AI 可读源（D9 方案 B）

手画图的 AI 可读源用**结构化 JSON/YAML**（`summary` + `nodes` + `edges` + `legend`），就是 `create_board_nodes` 的**输入本身**——放紧贴 ` ```text ` 块、源即渲染输入零漂移。

## 6. 双写机制（每张图两块同源·铁律）

每张图**两块同源**，从同一份脚本渲染：

- **块 1 白板**（转白板·**给人看**）：直转图 ` ```mermaid ` 块 / 精绘手画图是 `create_board_nodes` 渲染的白板。
- **块 2 紧贴 ` ```text ` 块**（源码·**给 AI 读回**）：装**完全相同**的 mermaid 脚本（直转图）或 JSON/YAML 输入（精绘 / 手画图）。

**铁律**：
- 白板是 `text` 源的**派生物**，改图 = 改 `text` 源 → 重新生成整块，**白板永不手改**（关系如 `.exe` 之于 `.c`）。
- 含 mermaid / JSON 源的文档**可 overwrite**（白板可重渲）；⛔ **纯手画无源画板须 `replace_range` 避开**（不可重建会被 `replace_all` 杀掉）。
- 一致性靠「两块同源渲染 + 白板永不手改」保证，不靠事后比对（白板内容物理读不回，无法双向校验）。

## 7. Board API 要点（精绘 / 手画图用）

- **端点**：`POST /open-apis/board//whiteboards/{id}/nodes`，单次 **≤ 3000 节点**。
- **坐标**：`x/y` 是**左上角**；精绘 mind_map / 单树场景 x/y 全给 0 交飞书自动布局。
- **composite_shape 类型**：`ellipse` / `rect` / `round_rect` / `actor` / `diamond` / `predefined_process` / `flow_chart_*`。
- **connector**：shape `straight` / `polyline` / `cure` / `right_angled_polyline` + `snap_to` `left` / `right` / `top` / `bottom`。
- ⚠️ **无更新 / 删除端点** → **改图 = 删板重建**（`update_doc` 把 `<whiteboard token=…/>` 换成 `<whiteboard type="blank"></whiteboard>` 拿新 token 重画）。

## 8. 防坑 9 条（核心·别重踩）

1. `create_board_nodes` **原生支持 `mind_map` 节点**（范本 12 节点「双向 + 自定义配色 + 多行」全成功·成功范本 `Ri2ewUeSjhfs9xbpllpcxAdwnqc`）。
2. **直转样式不可控**：`:::classDef` 自定义配色**报错** → 需精确配色走精绘 `fill_color`。
3. ❌ **别走 plantuml `@startmindmap`**：飞书转**静态死图、不可编辑**。
4. **Board API 无改 / 删单节点** → 改图 = 重画整张白板。
5. ⛔ **禁 `replace_all` 丢画板**：含 mermaid / JSON 源的文档可 overwrite（白板可重渲）；纯手画无源画板须 `replace_range` 避开。
6. **mindmap + classDef 配色失败** → 走精绘 `fill_color`（完全可控、不被主题覆盖）。
7. **体积差**：mind_map 119 节点 ≈ 46KB 一次成 / flowchart 带 connector ≈ 70KB **传不动** → 大图优先精绘 mind_map。
8. **`fill_color` 实测原样生效**（不被主题覆盖）；`text` 用 `\n` 换行、height 自适应多行。
9. **x/y 全给 0** → 飞书自动布局，连线思维导图**自带、不要再建 connector**。

## 9. 开发状态（直转可用·生成器待开发）

| 渲染方式 | 状态 | 说明 |
|---------|------|------|
| 直转图 | ✅ **立即可用** | 飞书官方解析 mermaid → 可编辑图，零生成器代码 |
| 精绘图 | ✅ **可用** | `scripts/mindmap_gen.py`：缩进树 → mind_map ·  TDD 30 测试 + 真集成对账黄金白板（行政 119 完美复现 / 预算 71 配色根治） |
| 手画图 | 🚧 **生成器待开发** | 坐标算法 + shape/connector 脚本（规范已落 §5，承接 feishu-diagram，后续 Story TDD） |

> 当前阶段：**直转图可用**，需精确配色 / 双向 / 多行 / 手控坐标的精绘 + 手画图**生成器待开发**，规范先落本 SKILL.md 作开发依据。

## 10. 运维（feishu-diagram 过渡期并存 · 推迟退役）

- ⚠️ **临时方案（过渡期并存）**：本次先重组（直转图✅可用·精绘/手画生成器🚧待开发），feishu-diagram **暂不退役**、继续承接手画图（用例图/架构变更对比）能力；qiyi-feishu-diagram 触发词过渡期收窄（仅直转图特色词·见 frontmatter）避与 feishu-diagram 撞。**根治路径**：diagram 精绘/手画生成器开发完成（后续 Story TDD）→ 手画能力迁入 qiyi-feishu-diagram → feishu-diagram 退役 → 放开 qiyi-feishu-diagram 触发词。
- 飞书画图统一入口收敛到 qiyi-feishu-diagram：通用图走直转、组织架构走精绘、用例 / 变更对比走手画。
- 配色 / Board API 手册历史参考：`~/.claude/skills/feishu-diagram/SKILL.md`（退役前作迁移参照）。

## 11. 变更记录

| 版本 | 日期 | 变更 |
|------|------|------|
| 0.1.0 | 2026-06-22 | 重组落地：从 qiyi-feishu-mermaid 改名进 qiyi-feishu plugin，落 SKILL.md 设计稿——三渲染方式（直转图 ✅ 可用 / 精绘图 🚧 待开发 / 手画图 🚧 待开发）+ 选图指南 + 直转图 11 图种 + 精绘图配色规范 （行政层级深浅 / 预算责任中心三色）+ mind_map JSON 结构 + 手画图变更 4 色 + 各图规范 + AI 可读源 D9 方案 B + 双写机制 + Board API 要点 + 防坑 9 条 + 开发状态表（直转可用·生成器待开发）+ 运维（feishu-diagram 退役）。生成器代码后续 Story 单独 TDD。 |
| 0.2.0 | 2026-06-24 | 精绘图生成器实现（ · BMAD + TDD）：`scripts/mindmap_gen.py`（缩进树解析 + 构建器 + 三可插拔参数 配色/标注/左右分配）· 30 测试全绿 + 真集成对账黄金白板（行政 119 完美复现 / 预算 71 配色根治）· 精绘图状态 🚧→✅ · 配合 RFC  预算配色真实标注词两级映射（成本中心蓝/经营性·区域绿/根金·未知标注报警） |
