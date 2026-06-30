"""W2-S3 配色策略单测（层级深浅蓝 / 责任中心 5 色 · 色板常量表 · §1.6.3）。

AC1 行政节点 fill/border 按层级明度档命中（根/一级/二级深浅蓝递减）
AC2 预算节点按责任中心标注命中 5 色
AC3 配色取自色板常量表·不在单图函数手写 hex
"""
import inspect

import mindmap_gen as mg


def _node(name, annotation=""):
    return mg.TreeNode(name=name, annotation=annotation)


# ── AC1 行政层级深浅蓝（明度档递减·零业务语义）──
def test_color_admin_level_shade():
    n = _node("示例公司")
    # depth 0 根 / 1 一级 / 2 二级 / 3 三级 → 同色系明度递减
    f0, b0 = mg.admin_color(n, 0)
    f1, b1 = mg.admin_color(n, 1)
    f2, b2 = mg.admin_color(n, 2)
    f3, b3 = mg.admin_color(n, 3)
    # 四档底色互异（明度递减）
    assert len({f0, f1, f2, f3}) == 4
    # 命中 RFC §1.6.3 行政深浅蓝档值
    assert (f0, b0) == ("#91D5FF", "#0050B3")  # 根档3
    assert (f1, b1) == ("#BAE7FF", "#1890FF")  # 一级档2
    assert (f2, b2) == ("#E6F7FF", "#40A9FF")  # 二级档1
    assert (f3, b3) == ("#F0FBFF", "#69C0FF")  # 三级
    # 超深层级 fallback 到最浅档（不崩）
    f9, b9 = mg.admin_color(n, 9)
    assert f9 and b9


# ── AC2 预算责任中心配色：类型→色 5 档色板（profit/cost/expense/summary/root）──
def test_color_budget_responsibility_center():
    # round2：直接断言「类型→色」5 档色板常量（语义键，非标注词）
    type_color = {
        "profit": ("#F6FFED", "#52C41A"),   # 极光绿
        "cost": ("#E6F7FF", "#1890FF"),     # 拂晓蓝
        "expense": ("#E6FFFB", "#13C2C2"),  # 明青（扩展备用）
        "summary": ("#F5F5F5", "#D9D9D9"),  # 中性灰（扩展备用）
        "root": ("#FFE7A8", "#FAAD14"),     # 金盏黄
    }
    for key, expect in type_color.items():
        assert mg.BUDGET_CENTER_COLORS[key] == expect, f"{key} 色板不符"
    # 根节点（depth 0）金盏黄·无视标注
    root = _node("示例公司", annotation="预算维度")
    assert mg.budget_color(root, 0) == ("#FFE7A8", "#FAAD14")


# ── AC2 round2 两级映射：真实标注词 → 责任中心类型 → 色 ──
def test_color_budget_real_annotation_two_level():
    # round2：真实标注词（成本中心/经营性/区域）→ 类型 → 色
    cases = {
        "成本中心": ("#E6F7FF", "#1890FF"),  # cost 拂晓蓝
        "经营性": ("#F6FFED", "#52C41A"),    # profit 极光绿
        "区域": ("#F6FFED", "#52C41A"),      # profit 极光绿
    }
    for annot, expect in cases.items():
        n = _node("X", annotation=annot)
        assert mg.budget_color(n, 1) == expect, f"{annot} 配色不符"
    # 真实标注词→类型映射表存在且键含真实词（不再是利润/成本/费用）
    assert "成本中心" in mg.BUDGET_ANNOT_TO_CENTER
    assert mg.BUDGET_ANNOT_TO_CENTER["成本中心"] == "cost"
    assert mg.BUDGET_ANNOT_TO_CENTER["经营性"] == "profit"
    assert mg.BUDGET_ANNOT_TO_CENTER["区域"] == "profit"
    # 5 档色板常量保留（expense/summary 无真实数据但留作扩展）
    assert "expense" in mg.BUDGET_CENTER_COLORS
    assert "summary" in mg.BUDGET_CENTER_COLORS


# ── AC3 配色取自色板常量表·不手写单图 hex ──
def test_color_from_palette_constant():
    # 色板常量表存在且含 Ant 标准档
    assert hasattr(mg, "PALETTE")
    palette = mg.PALETTE
    assert isinstance(palette, dict)
    # 责任中心 5 色全在常量表里（语义→色相映射可查）
    for key in ("profit", "cost", "expense", "summary", "root"):
        assert key in mg.BUDGET_CENTER_COLORS
    # 配色函数源码体内不出现裸写的最终 hex 字面量（hex 只许定义在常量区）
    admin_src = inspect.getsource(mg._admin_color_impl)
    budget_src = inspect.getsource(mg._budget_color_impl)
    assert "#" not in admin_src, "admin 配色函数体不得手写 hex"
    assert "#" not in budget_src, "budget 配色函数体不得手写 hex"
    # 行政档位序列来自常量表（明度递减）
    assert mg.ADMIN_BLUE_SHADES[0][0] == "#91D5FF"
