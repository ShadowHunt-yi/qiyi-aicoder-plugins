"""W23-S3 — 存量项目旧名 flag 仍被收编逻辑正确识别·不误收编进 dev/。

机械绑 contract.yaml acceptance::test_stale_flag_in_legacy_project_still_recognized
（W23-S3-DP1）+ uat/W23-S3.md AC3/AC4。

运行时控制信号位置语义绑定项目根·收编进 dev/ 会破坏主 agent gate/dispatch 握手 →
_converge_dev_artifacts 经 CONVERGE_DEV_NEVER 兜底排除（旧名 .unit-pass + 新名 .unit-pass.yaml
均留项目根原位）。stdlib-only / tmp_path 隔离（host 零接触）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w23s3b", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

_converge_dev_artifacts = ec._converge_dev_artifacts


def test_stale_flag_in_legacy_project_still_recognized(tmp_path):
    """AC3：存量项目旧名 flag（.unit-pass 无后缀）不被误收编·留项目根原位。"""
    proj = tmp_path / "legacy-project"
    proj.mkdir()
    (proj / ".unit-pass").write_text("# .unit-pass\nexit: 0\n", encoding="utf-8")

    moved = _converge_dev_artifacts(proj, proj / "dev")
    assert ".unit-pass" not in moved  # 旧名运行时 flag 不被误收编
    assert (proj / ".unit-pass").exists()  # 留在项目根原位（位置语义绑定）


def test_new_name_flag_also_not_misconverged(tmp_path):
    """AC4：新名 flag（.unit-pass.yaml）同样不被误收编·留项目根原位。"""
    proj = tmp_path / "new-project"
    proj.mkdir()
    (proj / ".unit-pass.yaml").write_text("# .unit-pass\nexit: 0\n", encoding="utf-8")

    moved = _converge_dev_artifacts(proj, proj / "dev")
    assert ".unit-pass.yaml" not in moved  # 新名运行时 flag 不被误收编
    assert (proj / ".unit-pass.yaml").exists()  # 留在项目根原位（位置语义绑定）
