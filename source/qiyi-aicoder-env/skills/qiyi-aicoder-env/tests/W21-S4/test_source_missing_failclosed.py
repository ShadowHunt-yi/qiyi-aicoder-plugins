"""W21-S4 — _source_missing_failclosed 单元（源缺失 fail-closed·开发仓源损坏不瞎补）。

绑 contract design_points L79-81（_source_missing_failclosed）+ UAT AC3。
开发仓「开发位 templates/ 就是权威源」——源没了就没有更权威的可依，必须：
  ① 跳过该项（不瞎补·不拿坏/无源覆盖好副本）；
  ② 健康报告标红「开发仓源缺失 XX·需人工补」。

铁律：独立断言（W15 D1-F）·禁 `assert a or b`。
"""
from __future__ import annotations

import sys
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import _source_missing_failclosed  # noqa: E402


def _src_with(tmp_path: Path, present_names) -> Path:
    """造源目录·只写 present_names 的 .md（其余视为源缺失）。"""
    src = tmp_path / "templates" / "agents"
    src.mkdir(parents=True)
    for n in present_names:
        (src / f"{n}.md").write_text("SRC\n", encoding="utf-8")
    return src


def test_source_missing_failclosed_flags_missing_and_filters(tmp_path):
    src = _src_with(tmp_path, ["qiyi-generator", "qiyi-planner"])
    # 诊断清单含 3 个漂移·其中 qiyi-evaluator.md 源缺失（src 没写它）
    diagnosis = {
        "drift": {"global_agents": ["qiyi-generator.md", "qiyi-planner.md",
                                    "qiyi-evaluator.md"]},
    }

    # expected_names 显式注入 3 个（隔离单元·只验这 3 个的源在/缺判定）
    out = _source_missing_failclosed(
        diagnosis, src,
        expected_names=["qiyi-generator", "qiyi-planner", "qiyi-evaluator"])

    # 断言 1：源缺失项被识别（qiyi-evaluator.md 进 missing）
    assert "qiyi-evaluator.md" in out["missing"]
    # 断言 2：源在的项不进 missing（qiyi-generator 源存在）
    assert "qiyi-generator.md" not in out["missing"]
    # 断言 3：过滤后的漂移清单剔掉源缺失项（不瞎补·交 repair 的只剩有源的）
    assert "qiyi-evaluator.md" not in out["filtered_drift"]
    assert set(out["filtered_drift"]) == {"qiyi-generator.md", "qiyi-planner.md"}
    # 断言 4：报告文案标红「开发仓源缺失 ... 需人工补」
    assert "开发仓源缺失" in out["report"]
    assert "需人工补" in out["report"]


def test_source_missing_failclosed_all_present_no_red(tmp_path):
    src = _src_with(tmp_path, ["qiyi-generator", "qiyi-planner"])
    diagnosis = {"drift": {"global_agents": ["qiyi-generator.md", "qiyi-planner.md"]}}

    out = _source_missing_failclosed(
        diagnosis, src, expected_names=["qiyi-generator", "qiyi-planner"])

    # 断言 1：源全在 → missing 为空
    assert out["missing"] == []
    # 断言 2：过滤后清单 == 原清单（无剔除）
    assert set(out["filtered_drift"]) == {"qiyi-generator.md", "qiyi-planner.md"}
    # 断言 3：无源缺失 → red 标记为 False（健康）
    assert out["red"] is False


# ───────────────────────────────────────────────────────────────────────────
# 加固2（round2 ADV-2·源缺失边界）：补全「源全缺」+「src_dir 整体不存在」两极端边界。
#   原两测试只覆盖「部分缺」+「全在」中间态·缺极端态（全缺/目录不存在）覆盖。
# ───────────────────────────────────────────────────────────────────────────

def test_source_missing_failclosed_all_missing_all_red(tmp_path):
    """源全缺：src_dir 存在但**所有** expected agent 源文件都缺 → 全部进 missing + red=True。"""
    # src_dir 存在（建空目录）·但一个 agent 源文件都不写（全缺）
    src = tmp_path / "templates" / "agents"
    src.mkdir(parents=True)
    diagnosis = {"drift": {"global_agents": ["qiyi-generator.md", "qiyi-planner.md"]}}
    expected = ["qiyi-generator", "qiyi-planner", "qiyi-evaluator"]

    out = _source_missing_failclosed(diagnosis, src, expected_names=expected)

    # 断言 1：expected 全集每个源文件都进 missing（全缺·一个不漏）
    assert "qiyi-generator.md" in out["missing"]
    assert "qiyi-planner.md" in out["missing"]
    assert "qiyi-evaluator.md" in out["missing"]
    # 断言 2：missing 恰为 expected 全集（无多无少·全缺口径）
    assert set(out["missing"]) == {"qiyi-generator.md", "qiyi-planner.md",
                                   "qiyi-evaluator.md"}
    # 断言 3：源全缺 → filtered_drift 为空（drift 清单里没一个源在·全剔掉·不瞎补）
    assert out["filtered_drift"] == []
    # 断言 4：红（有源缺失即标红）
    assert out["red"] is True
    # 断言 5：报告标红文案含「开发仓源缺失」+「需人工补」
    assert "开发仓源缺失" in out["report"]
    assert "需人工补" in out["report"]


def test_source_missing_failclosed_src_dir_absent_all_red(tmp_path):
    """src_dir **整体不存在**（目录都没建）→ 全标红 + 源缺失项不进 filtered_drift（不拿空源覆盖好副本）。"""
    # src_dir 整体不存在（不 mkdir·路径指向不存在的目录）
    src = tmp_path / "nonexistent" / "agents"
    assert not src.exists()  # 前置：确认目录真不存在
    diagnosis = {"drift": {"global_agents": ["qiyi-generator.md", "qiyi-planner.md"]}}
    expected = ["qiyi-generator", "qiyi-planner"]

    out = _source_missing_failclosed(diagnosis, src, expected_names=expected)

    # 断言 1：目录不存在 → expected 全集进 missing（is_file 对不存在目录返回 False·全缺）
    assert set(out["missing"]) == {"qiyi-generator.md", "qiyi-planner.md"}
    # 断言 2（独立·防 repair 拿空源覆盖好副本）：drift 清单里的项都不进 filtered_drift
    #   （源目录都没了·一个都不该交 repair 处置·否则 repair 用空源覆盖好的全局副本=损坏）。
    assert "qiyi-generator.md" not in out["filtered_drift"]
    assert "qiyi-planner.md" not in out["filtered_drift"]
    # 断言 3：filtered_drift 为空（彻底无源可依·全剔）
    assert out["filtered_drift"] == []
    # 断言 4：红
    assert out["red"] is True
