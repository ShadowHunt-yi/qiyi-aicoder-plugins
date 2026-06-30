"""ship-gate --artifact-root 默认硬切 dev/（W17-S2 UAT-S2-1 · D2A/D5）。

P2-a（watchdog 死链清理）后：原 done flag 路径 + watchdog poll 自然退出测试（UAT-S2-2）
随 watchdog 链路移除（见 test_no_watchdog_residue.py 守门）；六 agent 心跳路径断言
（UAT-S2-3）在 P1 删七 agent 心跳段（v3.1.0）后已不适用，一并移除；D2A 存量迁移指引
（UAT-S2-4）随 .agent-heartbeat/.agent-done 链路废弃移除。本文件只留 ship-gate argparse
的 --artifact-root default="dev" 契约（D2A 是 dev/ 治理结构根，与 watchdog 无关，独立保留）。

被测：templates/ship-gate/qiyi-ship-gate.py
  - build_parser() argparse --artifact-root default="dev"（D5）

机械绑 contract acceptance（禁 assert X or Y / is not None）：
  - test_w17_s2_artifact_root_default_dev      (UAT-S2-1)
  - test_w17_s2_artifact_root_explicit_override(UAT-S2-1)
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

import pytest

# parent.parent.parent = skill root
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SHIP_GATE_PY = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    # 注册 sys.modules：Python 3.9 dataclass 解析 cls.__module__ 需模块在 sys.modules
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


gate = _load_module("qiyi_ship_gate_artifact_root", SHIP_GATE_PY)


def _build_gate_parser():
    """重建 ship-gate 的 argparse parser（验 --artifact-root default 契约）。"""
    if hasattr(gate, "build_parser"):
        return gate.build_parser()
    pytest.fail(
        "ship-gate 未暴露 build_parser()——需把 argparse 构造抽成可测函数 "
        "以验 --artifact-root default='dev'（D5）"
    )


def _argparse_artifact_root_default():
    """从 ship-gate argparse 取 --artifact-root 的 default 值（D5 验证锚）。"""
    parser = _build_gate_parser()
    ns = parser.parse_args(["W17-S2"])
    return str(ns.artifact_root)


def _resolve_default_artifact_root(proj: Path) -> Path:
    """模拟 main() 不传 --artifact-root 时的默认解析（D2A 硬切 dev/）。"""
    parser = _build_gate_parser()
    ns = parser.parse_args(["W17-S2", "--code-root", str(proj)])
    default_ar = Path(ns.artifact_root)
    # 相对默认 "dev" 锚到 code_root（fake project 根）下
    if not default_ar.is_absolute():
        return proj / default_ar
    return default_ar


# ─────────────────────────────────────────────────────────────────────────────
# UAT-S2-1 · --artifact-root 默认值硬切 dev/（D5 default="dev"）
# ─────────────────────────────────────────────────────────────────────────────
def test_w17_s2_artifact_root_default_dev():
    """不传 --artifact-root 时默认解析为 dev/；旧默认 . / cwd 不再作兜底（D2A 硬切）。

    用 build_parser 解析层验：构造一个 fake project（含 dev/ + contract.yaml），
    只传 story_id + --code-root，不传 --artifact-root，门禁应把 artifact_root 落在
    <fake>/dev/（而非 cwd / fake project 根）。
    """
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td)
        dev = proj / "dev"
        dev.mkdir()
        # contract.yaml 放 dev/（= 默认 artifact_root）；放空壳就够验路径解析
        (dev / "contract.yaml").write_text(
            "epic: W17\ndesign_points: []\nacceptance: []\n", encoding="utf-8"
        )
        # 故意在 cwd（fake project 根）放一份不同的 contract 以证明默认不再指 cwd
        (proj / "contract.yaml").write_text(
            "epic: SHOULD_NOT_BE_READ\ndesign_points: []\nacceptance: []\n",
            encoding="utf-8",
        )
        result = gate.run_gate(
            "W17-S2",
            code_root=proj,
            artifact_root=_resolve_default_artifact_root(proj),
            only="a",
        )
        # 实质断言：默认 artifact_root 解析到 <proj>/dev（非 <proj> 根）
        assert result["artifact_root"] == str(dev)
        # 默认值字面 = "dev"（绑 D5 锚 default="dev"），不是 "." / cwd
        assert _argparse_artifact_root_default() == "dev"


def test_w17_s2_artifact_root_explicit_override():
    """显式传 --artifact-root <path> 时 artifact_root 等于该传入值（覆盖默认）。"""
    parser = _build_gate_parser()
    with tempfile.TemporaryDirectory() as td:
        explicit = Path(td) / "custom-artifacts"
        ns = parser.parse_args(
            ["W17-S2", "--code-root", td, "--artifact-root", str(explicit)]
        )
        assert Path(ns.artifact_root) == explicit
        # 显式覆盖后绝不回退默认 "dev"
        assert str(ns.artifact_root) != "dev"
