"""精绘 mind_map 生成器（RFC v0.12 §1.6.4-§1.6.6）。

一套核心、两图通用：解析器 + 构建器 + 建节点封装三段流水线，
行政树 / 预算树的差异全部收敛进三个可插拔参数（配色策略 / 标注语义 / 左右分配），
build/parse 核心零业务 if 分叉。

模块（§1.6.5）：
  parse_indent_tree  缩进树文本 → 节点树（按缩进算父子）
  build_mindmap      节点树 → mind_map JSON（自增 id / 算层级 / cat 继承 / 左右分配 / x·y 全 0）
  to_create_board_nodes_payload  mind_map JSON → create_board_nodes 入参（过滤只读字段·不建 connector）
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional

# ───────────────────────── S1 解析器 ─────────────────────────

# `名称 [标注]` 拆分：标注在末尾方括号内（annotation 语义随图而定）
_ANNOT_RE = re.compile(r"^(?P<name>.*?)\s*\[(?P<annotation>[^\[\]]*)\]\s*$")
# 合并行 `名称 [标注]: [叶1, 叶2 [标注], ...]` 的右侧叶子列表块
_INLINE_LEAF_RE = re.compile(r"^\[(?P<body>.*)\]$")


@dataclass(eq=False)  # eq=False → 身份哈希（可作 dict key·子树规模映射用）
class TreeNode:
    """解析后的节点树节点（纯结构 · 不含配色/id/布局，那些在 build 阶段算）。"""

    name: str
    annotation: str = ""  # 空缺 = "" （无标注）
    depth: int = 0
    children: List["TreeNode"] = field(default_factory=list)
    parent: Optional["TreeNode"] = field(default=None, repr=False)


def _split_name_annotation(token: str) -> tuple[str, str]:
    """把 `名称 [标注]` 拆成 (name, annotation)。无 [标注] → annotation 为空串。"""
    token = token.strip()
    m = _ANNOT_RE.match(token)
    if m:
        return m.group("name").strip(), m.group("annotation").strip()
    return token, ""


def _split_inline_leaves(body: str) -> List[str]:
    """拆 `叶1, 叶2 [标注], 叶3` → ['叶1', '叶2 [标注]', '叶3']（逗号分隔·尊重标注）。"""
    return [p.strip() for p in body.split(",") if p.strip()]


def parse_indent_tree(text: str) -> List[TreeNode]:
    """缩进树文本（§1.6.4）→ 节点树森林。

    语法：
      - 2 空格 / 层级缩进表父子（depth = 缩进格数 / 2）；
      - 每行 `名称 [标注]`，空缺省略 [标注]；
      - 冒号结尾 `名称 [标注]:` → 有内部子节点逐行往下缩进；
      - 全叶子合并行 `名称 [标注]: [叶1, 叶2 [标注], ...]` → 右侧展开为多叶子。
    返回顶层节点列表（depth==0）。
    """
    roots: List[TreeNode] = []
    # stack[depth] = 该层级当前节点，供下一行挂父
    stack: dict[int, TreeNode] = {}

    for raw in text.splitlines():
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        depth = indent // 2
        content = raw.strip()

        inline_leaves: List[str] = []
        if content.endswith(":"):
            # 冒号结尾·内部子逐行缩进
            head = content[:-1].strip()
        elif ":" in content:
            # 可能是合并行 `名称 [标注]: [叶...]`
            head, _, tail = content.partition(":")
            head = head.strip()
            tail = tail.strip()
            lm = _INLINE_LEAF_RE.match(tail)
            if lm:
                inline_leaves = _split_inline_leaves(lm.group("body"))
            else:
                # 冒号在内但非合并行格式：当作名称的一部分（罕见·保守不丢字符）
                head = content
        else:
            head = content

        name, annotation = _split_name_annotation(head)
        node = TreeNode(name=name, annotation=annotation, depth=depth)

        parent = stack.get(depth - 1)
        if parent is None:
            roots.append(node)
        else:
            node.parent = parent
            parent.children.append(node)
        stack[depth] = node
        # 清理更深层级的陈旧栈项（回到浅缩进时）
        for d in [k for k in stack if k > depth]:
            del stack[d]

        # 合并行叶子：作为本节点的子（depth+1）
        for leaf_tok in inline_leaves:
            lname, lannot = _split_name_annotation(leaf_tok)
            leaf = TreeNode(name=lname, annotation=lannot, depth=depth + 1, parent=node)
            node.children.append(leaf)

    return roots


# ───────────────────────── S2 构建器 ─────────────────────────

# 布局阈值（§1.6.2 D2 / §1.6.5）：>50 节点 left_right；≤50 节点 up_down
LAYOUT_THRESHOLD = 50

# create_board_nodes 节点固定外观常量（非配色·配色由策略注入）
_FILL_OPACITY = 100
_BORDER_STYLE = "solid"
_BORDER_WIDTH = "extra_narrow"
_LINE_STYLE = "round_angle"
_ROOT_SHAPE = "mind_map_round_rect"
_NODE_SHAPE = "mind_map_round_rect"


def compute_subtree_sizes(root: TreeNode) -> dict:
    """自底向上算每节点子树规模（含自身）。返回 {TreeNode: int}。"""
    sizes: dict = {}

    def visit(n: TreeNode) -> int:
        s = 1
        for c in n.children:
            s += visit(c)
        sizes[n] = s
        return s

    visit(root)
    return sizes


def greedy_partition(weights: List[int]):
    """贪心按规模均衡二分：降序遍历·每项放入当前较空侧。

    返回 (left_idx, right_idx, left_sum, right_sum)，idx 为 weights 原始下标。
    """
    order = sorted(range(len(weights)), key=lambda i: weights[i], reverse=True)
    left_idx: List[int] = []
    right_idx: List[int] = []
    lsum = rsum = 0
    for i in order:
        if lsum <= rsum:
            left_idx.append(i)
            lsum += weights[i]
        else:
            right_idx.append(i)
            rsum += weights[i]
    # 还原为输入顺序（稳定·便于断言）
    left_idx.sort()
    right_idx.sort()
    return left_idx, right_idx, lsum, rsum


def count_nodes(roots: List[TreeNode]) -> int:
    total = 0
    for r in roots:
        total += compute_subtree_sizes(r)[r]
    return total


def _make_style(fill_color: str, border_color: str) -> dict:
    return {
        "fill_color": fill_color,
        "fill_opacity": _FILL_OPACITY,
        "border_color": border_color,
        "border_style": _BORDER_STYLE,
        "border_width": _BORDER_WIDTH,
    }


def build_mindmap(
    roots: List[TreeNode],
    color_strategy: Callable[[TreeNode, int], tuple],
    annot_semantic: Callable[[TreeNode], str],
    partition_strategy: Callable[[List[int]], tuple] = greedy_partition,
) -> List[dict]:
    """节点树 → mind_map JSON 节点列表（自增 id / 算层级 / cat 继承 / 左右分配 / x·y 全 0）。

    三可插拔参数（两图差异全收敛于此·build 核心零业务 if）：
      color_strategy(node, depth) -> (fill_color, border_color)   配色策略
      annot_semantic(node) -> str  标注语义（产显示文字尾段·空则不追加）
      partition_strategy(weights) -> (left_idx, right_idx, l, r)  左右分配
    约束：单根（思维导图单 root）。x/y 全给 0 交飞书自动布局。
    """
    if len(roots) != 1:
        raise ValueError("mind_map 需单根输入树")
    root = roots[0]

    total = compute_subtree_sizes(root)[root]
    layout = "left_right" if total > LAYOUT_THRESHOLD else "up_down"

    # 一级节点贪心分左右（layout 无论 left_right/up_down 都算·up_down 时 left/right 仅作分组）
    first_level = root.children
    sizes_map = compute_subtree_sizes(root)
    weights = [sizes_map[c] for c in first_level]
    left_idx, right_idx, _, _ = partition_strategy(weights)
    side_of = {}
    for i in left_idx:
        side_of[id(first_level[i])] = "left"
    for i in right_idx:
        side_of[id(first_level[i])] = "right"

    nodes: List[dict] = []
    counter = {"n": 0}
    id_of: dict = {}

    def next_id() -> str:
        counter["n"] += 1
        return f"n{counter['n']}"

    def text_for(node: TreeNode) -> str:
        tail = annot_semantic(node)
        return f"{node.name}\n{tail}" if tail else node.name

    def emit(node: TreeNode, parent_id: str, depth: int, inherited_side: Optional[str]):
        nid = next_id()
        id_of[id(node)] = nid
        fill, border = color_strategy(node, depth)
        child_ids = [None] * len(node.children)  # 占位·子 emit 后回填

        if parent_id == "":
            # 根
            obj = {
                "id": nid,
                "type": "mind_map",
                "x": 0,
                "y": 0,
                "mind_map": {"parent_id": ""},
                "mind_map_root": {
                    "layout": layout,
                    "line_style": _LINE_STYLE,
                    "type": _ROOT_SHAPE,
                    "left_children": [],   # 回填
                    "right_children": [],  # 回填
                },
                "text": {"text": text_for(node)},
                "style": _make_style(fill, border),
            }
        else:
            node_block = {
                "parent_id": parent_id,
                "type": _NODE_SHAPE,
                "children": child_ids,
                "collapsed": False,
            }
            # layout_position 仅一级（depth==1）；二级起继承父侧·不写
            if depth == 1:
                node_block["layout_position"] = side_of[id(node)]
            obj = {
                "id": nid,
                "type": "mind_map",
                "x": 0,
                "y": 0,
                "mind_map": {"parent_id": parent_id},
                "mind_map_node": node_block,
                "text": {"text": text_for(node)},
                "style": _make_style(fill, border),
            }
        nodes.append(obj)

        # 子节点：一级把自身 side 传下；继承侧
        my_side = side_of.get(id(node), inherited_side) if depth >= 1 else None
        emitted_child_ids = []
        for c in node.children:
            cid = emit(c, nid, depth + 1, my_side)
            emitted_child_ids.append(cid)
        # 回填子 id
        if parent_id == "":
            for i, c in enumerate(node.children):
                cid = id_of[id(c)]
                if side_of.get(id(c)) == "left":
                    obj["mind_map_root"]["left_children"].append(cid)
                else:
                    obj["mind_map_root"]["right_children"].append(cid)
        else:
            obj["mind_map_node"]["children"] = emitted_child_ids
        return nid

    emit(root, "", 0, None)
    return nodes


# ─────────── 可插拔策略：配色（S3）/ 标注语义（S4）默认实现引用 ───────────
# 占位引用·真实现见下方 S3 / S4 段（同文件·避免循环 import）。

# ───────────────────────── S3 配色策略（§1.6.3）─────────────────────────
# 色板常量表（Ant Design 标准色板 · 色相 × 明度档 · 双档用法：底=浅档 / 边=主色档）。
# 所有 hex 集中此常量区·配色函数体内零裸 hex（落「不写死单图 hex」要求 INV8）。
PALETTE = {
    # 拂晓蓝 Blue（行政层级深浅用·明度递减 档3→档2→档1）
    "blue": {
        "shade3": "#91D5FF", "shade2": "#BAE7FF", "shade1": "#E6F7FF",
        "shade0": "#F0FBFF",  # 更浅档（三级用）
        "main6": "#1890FF", "main_deep": "#0050B3", "main_mid": "#40A9FF",
        "main_light": "#69C0FF",
    },
    # 极光绿 Green（利润中心）
    "green": {"fill": "#F6FFED", "border": "#52C41A"},
    # 明青 Cyan（费用中心）
    "cyan": {"fill": "#E6FFFB", "border": "#13C2C2"},
    # 中性灰（预算汇总层·纯容器）
    "grey": {"fill": "#F5F5F5", "border": "#D9D9D9"},
    # 金盏黄（根节点·暖色最突出）
    "gold": {"fill": "#FFE7A8", "border": "#FAAD14"},
}

# 行政深浅蓝档位序列：index = depth（0 根最深 → 递浅），超界 fallback 末档。
ADMIN_BLUE_SHADES = [
    (PALETTE["blue"]["shade3"], PALETTE["blue"]["main_deep"]),   # depth0 根
    (PALETTE["blue"]["shade2"], PALETTE["blue"]["main6"]),       # depth1 一级
    (PALETTE["blue"]["shade1"], PALETTE["blue"]["main_mid"]),    # depth2 二级
    (PALETTE["blue"]["shade0"], PALETTE["blue"]["main_light"]),  # depth3 三级
]

# 预算责任中心配色映射（语义键 → (fill, border)）。加责任中心从扩展池取下一色相。
BUDGET_CENTER_COLORS = {
    "profit": (PALETTE["green"]["fill"], PALETTE["green"]["border"]),
    "cost": (PALETTE["blue"]["shade1"], PALETTE["blue"]["main6"]),  # 成本拂晓蓝 #E6F7FF/#1890FF
    "expense": (PALETTE["cyan"]["fill"], PALETTE["cyan"]["border"]),
    "summary": (PALETTE["grey"]["fill"], PALETTE["grey"]["border"]),
    "root": (PALETTE["gold"]["fill"], PALETTE["gold"]["border"]),
}

# 责任中心配色映射（round2 §1.6.3）：两级映射——
#   第 1 级 真实标注词 → 责任中心类型（本表 BUDGET_ANNOT_TO_CENTER）
#   第 2 级 类型 → 色（BUDGET_CENTER_COLORS·5 档色板常量）
# 真实标注词取自 budget 黄金树（成本中心/经营性/区域）；根 [预算维度] 走 depth==0 特殊判定、
# 不查此表。expense/summary 当前无真实数据但保留色板定义作扩展备用。
# 未登记的真实标注词 → budget_color raise ValueError（根治 ADV-2·不静默归灰）。
BUDGET_ANNOT_TO_CENTER = {
    "成本中心": "cost",
    "经营性": "profit",
    "区域": "profit",
}


def admin_color(node: "TreeNode", depth: int) -> tuple:
    """行政配色策略：按层级明度档取色（零业务语义·只看 depth）。"""
    return _admin_color_impl(node, depth)


def budget_color(node: "TreeNode", depth: int) -> tuple:
    """预算配色策略：根金盏黄·其余按责任中心标注取 5 色。"""
    return _budget_color_impl(node, depth)


def admin_annotation(node: "TreeNode") -> str:
    return _admin_annotation_impl(node)


# 配色函数体内**零裸 hex**（INV8）：只索引常量表 / 映射键。
def _admin_color_impl(node, depth):
    idx = depth if depth < len(ADMIN_BLUE_SHADES) else len(ADMIN_BLUE_SHADES) - 1
    return ADMIN_BLUE_SHADES[idx]


def _budget_center_node(node, depth):
    """定位「责任中心标注所在节点」：责任中心标注挂在 depth==1 一级节点上，
    其下子树叶子标注为空 → 沿 parent 上溯到 depth==1 祖先继承其责任中心类型。
    （黄金树实测：成本中心/经营性/区域 仅标在一级节点，整棵子树同色。）"""
    cur = node
    while cur is not None and cur.depth > 1:
        cur = cur.parent
    return cur if cur is not None else node


def _budget_color_impl(node, depth):
    """两级映射（round2）：根 depth==0 金色；其余 真实标注词 → 类型 → 色。
    责任中心标注挂一级节点·子树继承（上溯 depth==1 祖先取标注）。
    INV8：函数体零裸 hex（只索引常量表）·故用 docstring 不用井号行内注释。"""
    if depth == 0:
        return BUDGET_CENTER_COLORS["root"]
    center_node = _budget_center_node(node, depth)
    annot = center_node.annotation
    center = BUDGET_ANNOT_TO_CENTER.get(annot)
    if center is None:
        raise ValueError(
            f"未知预算责任中心标注 [{annot}]（一级节点 {center_node.name!r}）："
            f"请登记到映射表 BUDGET_ANNOT_TO_CENTER（真实标注词 → 责任中心类型）"
        )
    return BUDGET_CENTER_COLORS[center]


# ───────────────────────── S4 标注语义映射（§1.6.4）─────────────────────────
# 可插拔标注语义：把 [标注] 按图语义解释·并产显示文字尾段（build 用 text=名称\n尾段）。
# 行政语义 = 负责人；预算语义 = 责任中心类型（同时驱动 W2-S3 配色分类）。
# 两者实现一致（原样回传标注作显示尾段）·语义差异在"如何解读"·分两函数显式表达图意图、
# 也便于将来某图改解读规则（如脱敏负责人）而不影响另一图——零业务 if 收敛于可插拔参数。

def _admin_annotation_impl(node) -> str:
    """行政：标注解释为负责人·原样作显示尾段（空标注 → 空串）。"""
    return node.annotation or ""


def budget_annotation(node: "TreeNode") -> str:
    """预算：标注解释为责任中心类型·原样作显示尾段（空标注 → 空串）。
    配色分类由 budget_color 读同一 node.annotation 实现（语义联动·见 S3）。
    """
    return node.annotation or ""


# ───────────────────────── S5 create_board_nodes 封装 ─────────────────────────
# 只读字段（§1.6.5 防坑 2）：get_board_nodes 读回会带·写时必过滤。
# 注意：x/y 不属此集合——它们要保留为 0 交飞书自动布局（INV9）；过滤的是"算出的 x/y"，
# 即 get_board_nodes 反推时带的真实布局坐标·但本生成器从不产非 0 x/y·故 x/y 恒保留 0。
READONLY_FIELDS = (
    "z_index",
    "fill_color_type",
    "border_color_type",
    "border_opacity",
    "theme_id",
    "theme_type",
    "width",
    "height",
)


def _strip_readonly(obj: dict) -> dict:
    """深拷贝并剔除只读字段（顶层 + style 内）·不改原 obj。"""
    import copy

    clean = copy.deepcopy(obj)
    for k in READONLY_FIELDS:
        clean.pop(k, None)
    style = clean.get("style")
    if isinstance(style, dict):
        for k in READONLY_FIELDS:
            style.pop(k, None)
    return clean


def to_create_board_nodes_payload(nodes: List[dict]) -> List[dict]:
    """mind_map JSON 节点列表 → create_board_nodes 入参（过滤只读字段·不建 connector）。

    纯函数·不调任何 MCP / 飞书 API（运行时由调用方把返回数组传给 create_board_nodes）：
      - 过滤 READONLY_FIELDS（z_index / *_color_type / border_opacity / theme_* / width / height）；
      - x/y 保留为 0（交飞书自动布局·INV9）；
      - 思维导图自带连线·**不生成 connector 节点**（仅返回 mind_map 节点·INV9）。
    """
    return [_strip_readonly(nd) for nd in nodes if nd.get("type") == "mind_map"]


def generate_mindmap_payload(
    indent_text: str,
    color_strategy: Callable[["TreeNode", int], tuple],
    annot_semantic: Callable[["TreeNode"], str],
    partition_strategy: Callable[[List[int]], tuple] = greedy_partition,
) -> List[dict]:
    """端到端流水线封装：缩进树文本 → create_board_nodes 入参 JSON 数组。

    调用方拿返回值后自行调 MCP `create_board_nodes`（本函数不碰飞书）。
    行政图：color_strategy=admin_color, annot_semantic=admin_annotation
    预算图：color_strategy=budget_color, annot_semantic=budget_annotation
    """
    roots = parse_indent_tree(indent_text)
    nodes = build_mindmap(roots, color_strategy, annot_semantic, partition_strategy)
    return to_create_board_nodes_payload(nodes)
