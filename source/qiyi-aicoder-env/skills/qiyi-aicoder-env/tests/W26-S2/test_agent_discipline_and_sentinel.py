"""W26-S2 — P2 全量 pytest 兜底/如实记录纪律（agent md）+ P11 W21-S6 哨兵 fake HOME 隔离。

机械绑 dev/W26/contract.yaml design_points W26-S2-DP10/DP11/DP12 + acceptance AC-S2-9/10/11
+ uat/W26-S2.md。权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（§3.2 P2/P11 实证）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
EVALUATOR_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-evaluator.md"
DEPLOYER_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-deployer.md"
W21S6_TEST = SKILL_ROOT / "tests" / "W21-S6" / "test_baseline_converge.py"


# ───────────────────────── AC-S2-9：qiyi-evaluator.md 全量 pytest 兜底纪律（P2）─────────────────────────

def test_evaluator_full_pytest_fallback_discipline():
    """AC-S2-9：qiyi-evaluator.md 含「全量 pytest 兜底」纪律行（独立断言纪律存在 + 语义明确）。"""
    src = EVALUATOR_MD.read_text(encoding="utf-8")

    # 断言 1（独立·含「全量 pytest」纪律关键字）
    assert "全量 pytest" in src, \
        "qiyi-evaluator.md 须含「全量 pytest」兜底纪律（P2·治 per-story 隔离掩盖全量态盲区）"

    # 断言 2（独立·语义明确 per-story 跑后加跑一次全量·非只 per-story）
    assert "per-story" in src, \
        "qiyi-evaluator.md 纪律须明确 per-story 跑后加跑全量（语义明确·非泛词）"

    # 断言 3（独立·点明 per-story 隔离「掩盖」全量态·round3 拆 or 为独立断言·禁 X or Y）
    assert "掩盖" in src, \
        "qiyi-evaluator.md 须点明 per-story 隔离「掩盖」全量态（RFC §3.2 实证 1 FAILED 被 747 passed 掩盖）"

    # 断言 4（独立·点明全量态「盲区」根因·round3 拆 or 为独立断言·禁 X or Y）
    assert "盲区" in src, \
        "qiyi-evaluator.md 须点明 per-story 隔离掩盖全量态「盲区」根因（P2·根因 B）"


# ───────────────────────── AC-S2-10：qiyi-deployer.md 全量结果如实记录纪律（P2）─────────────────────────

def test_deployer_full_pytest_record_truthfully():
    """AC-S2-10：qiyi-deployer.md ship 记录含「全量 pytest 结果如实记录」纪律行（独立断言）。"""
    src = DEPLOYER_MD.read_text(encoding="utf-8")

    # 断言 1（独立·含「如实记录」纪律关键字）
    assert "如实记录" in src, \
        "qiyi-deployer.md 须含「全量 pytest 结果如实记录」纪律（P2·RFC §3.2「747 passed」不实）"

    # 断言 2（独立·语义明确须写 X passed / Y failed）
    assert "passed" in src and "failed" in src, \
        "qiyi-deployer.md 纪律须明确写 X passed / Y failed（不单写 passed 掩盖 failed）"

    # 断言 3（独立·点明禁单写 passed 掩盖 failed）
    assert "掩盖" in src, \
        "qiyi-deployer.md 须点明禁单写 passed 掩盖 failed（治「N passed」掩盖红）"


# ───────────────────────── AC-S2-11：W21-S6 哨兵改 fake HOME 隔离 fixture（P11）─────────────────────────

# W27-S2 DP8/M3 升级对齐：P11 哨兵（旧名 test_w21_s6_isolation_real_global_agents_untouched·
#   只写文件断自己字节的隔离态摆设）已升级为「真守护」哨兵 test_w21_s6_sentinel_real_guard_zero_spillover
#   （fake_home 装已知 agent → 真跑 S6 清理 → 断不该动的字节逐一不变）。本元测试锚新哨兵名·
#   P11 语义不变量全保留（fake_home 隔离 + 不断真实全局字节硬编码 941 + 带隔离 fixture 参数）。
_SENTINEL_FUNC = "test_w21_s6_sentinel_real_guard_zero_spillover"


def test_w21s6_sentinel_fake_home_isolated():
    """AC-S2-11：W21-S6 哨兵改 fake HOME 隔离 fixture（独立断言 fake_home 隔离 + 不断真实全局字节）。"""
    src = W21S6_TEST.read_text(encoding="utf-8")

    # 断言 1（独立·哨兵函数存在·W27-S2 DP8 真守护新名）
    assert f"def {_SENTINEL_FUNC}" in src, \
        f"W21-S6 哨兵 {_SENTINEL_FUNC} 须存在（W27-S2 DP8 真守护升级版·替代旧摆设哨兵）"

    # 断言 2（独立·哨兵用 fake_home 隔离 fixture·改隔离态）
    # 提取哨兵函数体
    sentinel_body = _extract_func_body(src, _SENTINEL_FUNC)
    assert "fake_home" in sentinel_body, \
        "哨兵须用 fake_home 隔离 fixture（P11·原 monkeypatch-free 断真实全局字节·改隔离态）"

    # 断言 3（独立·哨兵不再断真实全局字节硬编码 941·改断隔离态字节·不依赖真实环境）
    assert "941" not in sentinel_body, \
        "哨兵不应断真实全局字节硬编码 941（P11·原 941≠实测 1105 跨机必 fail·改隔离态不依赖真实环境）"

    # 断言 4（独立·哨兵不再「故意不 monkeypatch HOME」断真实环境·改隔离 fixture）
    # 隔离态：哨兵函数应接收 fixture 参数（fake_home/tmp_path/monkeypatch）·非无参数读真实 HOME
    assert _sentinel_has_fixture_param(src), \
        "哨兵函数应接收隔离 fixture 参数（fake_home/monkeypatch·非无参数读真实 HOME·P11 改隔离）"


def _extract_func_body(src: str, func_name: str) -> str:
    """提取指定函数的函数体文本（def 行到下一个顶级 def/EOF）。"""
    lines = src.splitlines()
    body = []
    capturing = False
    for line in lines:
        if line.startswith(f"def {func_name}"):
            capturing = True
            body.append(line)
            continue
        if capturing:
            # 下一个顶级 def 结束
            if line.startswith("def ") and func_name not in line:
                break
            body.append(line)
    return "\n".join(body)


def _sentinel_has_fixture_param(src: str) -> bool:
    """哨兵函数签名是否含隔离 fixture 参数（fake_home/monkeypatch/tmp_path·非无参数 ()）。"""
    for line in src.splitlines():
        if line.startswith(f"def {_SENTINEL_FUNC}"):
            # 签名行含 fixture 参数（括号内非空·含 fake_home/monkeypatch/tmp_path）
            sig = line.split("(", 1)[1] if "(" in line else ""
            return any(fx in sig for fx in ("fake_home", "monkeypatch", "tmp_path"))
    return False
