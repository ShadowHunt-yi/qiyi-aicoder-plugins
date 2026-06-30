"""W27-S5 round2 — reviewer triage 后小修 2 项（双认逻辑健壮化·TDD RED→GREEN）。

【A·medium】双认读取 UnicodeDecodeError 穿透（W27-S2 M2 刚治过的同型债在 S5 新代码复发）：
  heal 侧 qiyi_env_check.read_active_w + gate 侧 qiyi-ship-gate.autodetect_artifact_root
  两处 read_text(encoding="utf-8-sig") 只捕 OSError——rfc-approved.ini / .rfc-approved
  存 GBK/二进制损坏字节时 UnicodeDecodeError 穿透崩 heal/gate。
  修法（与各文件既有 M2 风格同构·两处同构）：捕获扩 (OSError, UnicodeDecodeError)·
  fail-soft 回落正常路径（read_active_w → "" / autodetect → dev/ 根）。

【B·low】双名并存零提示（调试黑洞）：rfc-approved 新旧双名并存时 presence 优先读新名·
  旧名被静默忽略 → 两处双认逻辑加一行 stderr 警告（写 stderr 防污染 stdout JSON）。
  验证：并存用例 stderr 含提示 + 仍读新名 + stdout 不污染；单名在位不告警（防噪声）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
路径定位：本 test 在 tests/W27-S5/x.py → parents[2] = skill root（code-root）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKS_DIR = REPO_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as ec  # noqa: E402

SHIP_GATE = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _load_ship_gate():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本·非全局旧副本）。"""
    mod_name = "qiyi_ship_gate_w27s5_round2"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


GATE = _load_ship_gate()

# 双名并存警告锚词（实现必含·绑「并存」语义·两处同构同文案）
COEXIST_HINT = "并存"


# ═════════════════════════════════════════════════════════════════
# A — UnicodeDecodeError fail-soft（heal 侧 read_active_w）
# ═════════════════════════════════════════════════════════════════

def test_read_active_w_non_utf8_new_name_fail_soft(tmp_path):
    """A·heal 侧：新名 rfc-approved.ini 存非 UTF-8 乱字节（UTF-16 BOM 头 b'\\xff\\xfe'）
    → 不崩（无 UnicodeDecodeError 穿透）·fail-soft 返回 ""（回落正常路径）。"""
    (tmp_path / "rfc-approved.ini").write_bytes(b"\xff\xfeSTORY=W41\n\x00\x81")
    assert ec.read_active_w(tmp_path) == ""


def test_read_active_w_non_utf8_old_name_fail_soft(tmp_path):
    """A·heal 侧旧名回退路：仅 .rfc-approved 在位且为 GBK 乱字节 → 同样 fail-soft 返回 ""。"""
    # "STORY=W42·中文备注".encode("gbk") 含 0x80-0xFF 区间字节·UTF-8 解码必炸
    (tmp_path / ".rfc-approved").write_bytes("STORY=W42\n中文备注\n".encode("gbk"))
    assert ec.read_active_w(tmp_path) == ""


# ═════════════════════════════════════════════════════════════════
# A — UnicodeDecodeError fail-soft（gate 侧 autodetect_artifact_root）
# ═════════════════════════════════════════════════════════════════

def test_autodetect_non_utf8_new_name_fail_soft(tmp_path):
    """A·gate 侧：新名存非 UTF-8 乱字节 → 不崩·fail-soft 回退 dev/ 根（与两名皆缺同路径）。"""
    (tmp_path / "rfc-approved.ini").write_bytes(b"\xff\xfeSTORY=W41\n\x00\x81")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev"


def test_autodetect_non_utf8_old_name_fail_soft(tmp_path):
    """A·gate 侧旧名回退路：仅 .rfc-approved 在位且为 GBK 乱字节 → fail-soft 回退 dev/ 根。"""
    (tmp_path / ".rfc-approved").write_bytes("STORY=W44\n中文备注\n".encode("gbk"))
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev"


# ═════════════════════════════════════════════════════════════════
# B — 双名并存 stderr 提示（heal 侧 read_active_w）
# ═════════════════════════════════════════════════════════════════

def test_read_active_w_coexist_warns_stderr_and_uses_new(tmp_path, capsys):
    """B·heal 侧：双名并存（都非空）→ stderr 一行并存提示（含两个文件名·助调试）+
    仍读新名（行为不变·提示不改语义）+ stdout 零污染（防破坏 stdout JSON 消费方）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W51\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W51"  # 仍读新名（presence 优先不变）
    captured = capsys.readouterr()
    assert COEXIST_HINT in captured.err          # stderr 含并存提示
    assert "rfc-approved.ini" in captured.err    # 提示点名新名（可定位）
    assert ".rfc-approved" in captured.err       # 提示点名旧名（知道清谁）
    assert captured.out == ""                    # stdout 零污染（JSON 安全）


def test_read_active_w_new_name_only_no_warning(tmp_path, capsys):
    """B·heal 侧负例：仅新名在位 → 不告警（防常态噪声·告警只绑并存）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W52\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W52"
    assert COEXIST_HINT not in capsys.readouterr().err


def test_read_active_w_old_name_only_no_warning(tmp_path, capsys):
    """B·heal 侧负例：仅旧名在位（存量项目常态）→ 不告警（双认回退本身合法）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W53\n", encoding="utf-8")
    assert ec.read_active_w(tmp_path) == "W53"
    assert COEXIST_HINT not in capsys.readouterr().err


# ═════════════════════════════════════════════════════════════════
# B — 双名并存 stderr 提示（gate 侧 autodetect_artifact_root·两处同构）
# ═════════════════════════════════════════════════════════════════

def test_autodetect_coexist_warns_stderr_and_uses_new(tmp_path, capsys):
    """B·gate 侧：双名并存 → stderr 并存提示 + 仍按新名推 dev/{W} + stdout 零污染
    （gate stdout 是门禁 JSON·绝不可混入提示）。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W54\n", encoding="utf-8")
    (tmp_path / ".rfc-approved").write_text("STORY=W99\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W54"
    captured = capsys.readouterr()
    assert COEXIST_HINT in captured.err
    assert "rfc-approved.ini" in captured.err
    assert ".rfc-approved" in captured.err
    assert captured.out == ""


def test_autodetect_new_name_only_no_warning(tmp_path, capsys):
    """B·gate 侧负例：仅新名在位 → 不告警。"""
    (tmp_path / "rfc-approved.ini").write_text("STORY=W55\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W55"
    assert COEXIST_HINT not in capsys.readouterr().err


def test_autodetect_old_name_only_no_warning(tmp_path, capsys):
    """B·gate 侧负例：仅旧名在位（存量项目常态）→ 不告警。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W56\n", encoding="utf-8")
    assert GATE.autodetect_artifact_root(tmp_path) == tmp_path / "dev" / "W56"
    assert COEXIST_HINT not in capsys.readouterr().err
