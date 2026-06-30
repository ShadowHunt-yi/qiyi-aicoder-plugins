"""W24-S3（D4 + D8）— 改名锚交付态语义 测试。

机械绑 contract.yaml design_points::W24-S3-DP1/DP2 + uat/W24-S3.md AC-S3-1..4。

治根目标（W23 改名类 Story 锚填旧名 file_missing / grep miss 假 fail 复盘）：
  - D4：qiyi-planner.md file/grep 纪律段补第 5 条——改名/删除类 Story 的 file/grep 锚
    必须指向「交付态新名」（非旧名）。
  - D8：改名类左移自检改为「校验锚名 == Story 声明的交付态新名」（命名一致性·不验
    文件存在·解「改名前新文件还没建」鸡生蛋）；文件存在性真验证由 Evaluator 阶段
    check_a 兜底（那时新名已建）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert（禁浅断言常量）。
路径定位：本 test 在 tests/W24/x.py → parents[2] = skill root（= code-root·UAT §约束）。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
PLANNER_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-planner.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _file_discipline_section(text: str) -> str:
    """截取「file 字段纪律」段（从其标题到下一个一级标题 # 之间）。"""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("# ") and "file 字段纪律" in line:
            start = i
            break
    if start is None:
        raise AssertionError("未找到 file 字段纪律段标题（# ... file 字段纪律 ...）")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("# "):
            end = j
            break
    return "\n".join(lines[start:end])


def test_rename_anchor_delivered_state_naming():
    """AC-S3-1 / DP1：file 纪律段含第 5 条「改名/删除类锚指交付态存在物（新名）」+ 禁旧名。"""
    section = _file_discipline_section(_read(PLANNER_MD))
    # DP1 grep 锚（contract.yaml W24-S3-DP1·Evaluator check_a 验收点）。
    assert "改名/删除类锚指交付态存在物（新名）" in section
    # 第 5 条编号必须真实出现（原 4 条 → W24 D4 新增第 5 条）。
    assert "5." in section
    # 明文禁旧名（AC-S3-1）。
    assert "旧名" in section
    # 给出 W23 踩坑理由（旧名不存在必 file_missing / grep miss）。
    assert "file_missing" in section


def test_rename_selfcheck_validates_name_not_existence():
    """AC-S3-2 / AC-S3-3 / DP2：改名类左移自检改为「校验锚名 == 交付态新名」
    （不验文件存在）+ 点明文件存在性真验证由 Evaluator check_a 兜底。"""
    section = _file_discipline_section(_read(PLANNER_MD))
    # DP2 grep 锚（contract.yaml W24-S3-DP2·Evaluator check_a 验收点）。
    assert "校验锚名 == " in section
    # 自检命名一致性目标 = Story 声明的交付态新名（AC-S3-2）。
    assert "交付态新名" in section
    # 改名类自检「不验文件存在」明文（AC-S3-2·解鸡生蛋）。
    assert "不验文件存在" in section
    # 文件存在性真验证由 Evaluator 阶段 check_a 兜底（AC-S3-3）。
    assert "Evaluator" in section
    assert "check_a" in section
    assert "兜底" in section


def test_file_discipline_has_five_instructions():
    """AC-S3-4：file 纪律段共 5 条（原 4 条 + W24 D4/D8 第 5 条·编号 1..5 完整）。"""
    section = _file_discipline_section(_read(PLANNER_MD))
    # 逐条独立断言编号存在（禁 or 二选一·W15 D1-F）。
    assert "1." in section
    assert "2." in section
    assert "3." in section
    assert "4." in section
    assert "5." in section
    # 原指令引子声明「N 条指令」应更新为 5 条（消除「4 条」内部自相矛盾）。
    assert "4 条指令" not in section
    assert "5 条指令" in section
