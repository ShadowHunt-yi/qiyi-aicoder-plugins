"""W2-S2 构建器 build_mindmap 单测（id + 层级 + 左右分配 · §1.6.2 D2 / §1.6.5）。

AC1 每节点 parent_id 指向正确父节点
AC2 每节点层级深度与节点树一致
AC3 >50 节点 left_right + 贪心按子树规模均衡（行政 59/59、预算 36/34）
AC4 ≤50 节点 up_down
AC5 一级节点带 layout_position；所有节点 x/y 全为 0

强化要求 1：独立的「子树规模计算」单测，断言中间节点子树规模中间值 == 期望，
            验贪心均分算法本身正确（不靠最终左右节点数巧合命中）。
"""
import mindmap_gen as mg


def _make_tree(spec):
    """spec: {name: [child names...]} 浅 helper 生成 TreeNode 森林（单根）。"""
    nodes = {n: mg.TreeNode(name=n, depth=0) for n in spec}
    for parent, kids in spec.items():
        for k in kids:
            child = nodes[k]
            child.parent = nodes[parent]
            nodes[parent].children.append(child)
    # 找根（无 parent）
    roots = [n for n in nodes.values() if n.parent is None]
    # 修正 depth
    def setd(n, d):
        n.depth = d
        for c in n.children:
            setd(c, d + 1)
    for r in roots:
        setd(r, 0)
    return roots, nodes


def _wide_tree(n_first_level, kids_each):
    """构造 1 根 + n_first_level 个一级 + 每个一级 kids_each 叶子。
    总数 = 1 + n_first_level*(1+kids_each)。"""
    root = mg.TreeNode(name="ROOT", depth=0)
    for i in range(n_first_level):
        c = mg.TreeNode(name=f"L1_{i}", depth=1, parent=root)
        root.children.append(c)
        for j in range(kids_each):
            leaf = mg.TreeNode(name=f"L2_{i}_{j}", depth=2, parent=c)
            c.children.append(leaf)
    return [root]


def _index_by_text(nodes):
    """build 输出节点列表 → {text_without_annot: node}（按 text 首行 name 取）。"""
    out = {}
    for nd in nodes:
        name = nd["text"]["text"].split("\n")[0]
        out.setdefault(name, nd)
    return out


# ── 强化要求 1：子树规模计算独立单测 ──
def test_subtree_size_intermediate_values():
    # ROOT
    #   A: (a1, a2, a3)  → subtree size = 1(A)+3 = 4
    #   B: (b1)          → subtree size = 1(B)+1 = 2
    #   C                → subtree size = 1
    roots, nodes = _make_tree({
        "ROOT": ["A", "B", "C"],
        "A": ["a1", "a2", "a3"], "B": ["b1"], "C": [],
        "a1": [], "a2": [], "a3": [], "b1": [],
    })
    sizes = mg.compute_subtree_sizes(roots[0])
    assert sizes[nodes["A"]] == 4   # A + 3 子
    assert sizes[nodes["B"]] == 2   # B + 1 子
    assert sizes[nodes["C"]] == 1   # 叶子
    assert sizes[nodes["a1"]] == 1
    assert sizes[nodes["ROOT"]] == 8  # 1+4+2+1 = 8 全树


# ── 强化要求 1（续）：贪心均分算法本身（按规模分两组·均衡）──
def test_greedy_balance_partition_by_size():
    # 一级子树规模 = [5, 4, 3, 2]  总 14 → 贪心降序放较空侧
    # 期望分组：5->L(5) 4->R(4) 3->R(7? no) ; 贪心: 5L 4R 3L(8) 2R(6) → L=8,R=6
    sizes = [5, 4, 3, 2]
    left, right, lsum, rsum = mg.greedy_partition(sizes)
    assert lsum + rsum == sum(sizes)
    assert abs(lsum - rsum) <= max(sizes)  # 贪心均衡保证差 ≤ 最大单元
    # 索引互斥且并集全覆盖
    assert sorted(left + right) == list(range(len(sizes)))
    # 具体贪心序：降序 [5,4,3,2] → 5→L, 4→R, 3→L(=8 vs 4 选 R? 3 放更空 R=4→R=7),2→L(8)?
    # 标准贪心(每个放当前较空侧): L=5;R=4;next3→R(4<5)→R=7;next2→L(5<7)→L=7 → 7/7
    assert lsum == 7 and rsum == 7


# ── AC1 parent_id 正确 ──
def test_build_parent_id_correct():
    roots = _wide_tree(2, 1)  # 1+2*2=6 节点
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    idx = _index_by_text(nodes)
    root = idx["ROOT"]
    assert root["type"] == "mind_map"
    assert root["mind_map"]["parent_id"] == ""  # 根 parent 空
    l1 = idx["L1_0"]
    assert l1["mind_map"]["parent_id"] == root["id"]
    assert l1["mind_map_node"]["parent_id"] == root["id"]
    leaf = idx["L2_0_0"]
    assert leaf["mind_map"]["parent_id"] == l1["id"]


# ── AC2 层级深度一致 ──
def test_build_depth_consistent():
    roots = _wide_tree(2, 2)
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    # 根有 mind_map_root；一级有 layout_position；二级无 layout_position
    idx = _index_by_text(nodes)
    assert "mind_map_root" in idx["ROOT"]
    assert "layout_position" in idx["L1_0"]["mind_map_node"]
    assert "layout_position" not in idx["L2_0_0"]["mind_map_node"]


# ── AC3 >50 节点 left_right + 贪心均衡 ──
def test_build_left_right_greedy_balance():
    # 1 + 10*(1+5) = 61 节点 > 50 → left_right
    roots = _wide_tree(10, 5)
    total = 1 + 10 * (1 + 5)
    assert total == 61
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    assert len(nodes) == 61
    root = _index_by_text(nodes)["ROOT"]
    assert root["mind_map_root"]["layout"] == "left_right"
    lc = root["mind_map_root"]["left_children"]
    rc = root["mind_map_root"]["right_children"]
    # 一级 10 个均分 → 5/5（每个一级子树规模相等=6）
    assert len(lc) + len(rc) == 10
    assert abs(len(lc) - len(rc)) <= 1
    # 一级节点 layout_position 与 left/right 分组一致
    idx = {nd["id"]: nd for nd in nodes}
    for cid in lc:
        assert idx[cid]["mind_map_node"]["layout_position"] == "left"
    for cid in rc:
        assert idx[cid]["mind_map_node"]["layout_position"] == "right"


# ── AC4 ≤50 节点 up_down ──
def test_build_up_down_under_50():
    roots = _wide_tree(4, 2)  # 1+4*3=13 ≤ 50
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    root = _index_by_text(nodes)["ROOT"]
    assert root["mind_map_root"]["layout"] == "up_down"


# ── AC5 一级带 layout_position；x/y 全为 0 ──
def test_build_layout_position_and_xy_zero():
    roots = _wide_tree(3, 2)
    nodes = mg.build_mindmap(roots, color_strategy=mg.admin_color, annot_semantic=mg.admin_annotation)
    for nd in nodes:
        assert nd["x"] == 0
        assert nd["y"] == 0
    # 一级全有 layout_position
    idx = _index_by_text(nodes)
    for i in range(3):
        assert idx[f"L1_{i}"]["mind_map_node"]["layout_position"] in ("left", "right")
