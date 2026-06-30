"""P2-a 守门测试 · watchdog 死链清理后防复活（RFC v0.2 D1/D2/D3）。

qiyi-generator parse-fail 复盘根因（feedback_sky_generator_failure）：心跳-watchdog
链路是「subagent 自写心跳 + 主会话自觉起 daemon」的设计，与实际「Agent 工具同步
dispatch」运行方式根本不匹配——空转死链（三次 dogfood 从未真正通电）+ 反噬 generator
稳定性（精确卡第 17 工具调用 parse-fail）。P1 删 7 agent 心跳段（v3.1.0），P2-a 清
watchdog 残体。

本测试为「死链不复活」守门：断言 watchdog 脚本 + env_check 分发 + orchestrator
启停/rc词表/abort 消费段全绝迹。dev_skeleton 通用骨架（staging/rfc-preview/
subagent-share）是六 agent 协同层、非 watchdog 专属，功能保留（含防误删断言）。

断言用 watchdog 死链实现标志（脚本名 / WATCHDOG_PID / rc 词表 / push.json），不断言
"watchdog" 整词——orchestrator 补的 D3 说明「不自建 watchdog」是合法概念词，不算死链。
"""
from pathlib import Path

# tests/ 在 skill root 下 → parent.parent = skill root
SKILL_ROOT = Path(__file__).resolve().parent.parent
WATCHDOG_PY = SKILL_ROOT / "templates" / "scripts" / "sky-agent-watchdog.py"
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
ORCH_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"


def test_watchdog_script_deleted():
    """watchdog 脚本本体整文件删（819 行空转死链脚本绝迹）。"""
    assert not WATCHDOG_PY.exists(), (
        f"sky-agent-watchdog.py 仍在 {WATCHDOG_PY}；P2-a 应整文件删")


def test_env_check_no_repair_watchdog():
    """qiyi_env_check.py 无 repair_watchdog 函数 + 无 run_repair 内调用（auto-heal 分发死链清除）。"""
    src = ENV_CHECK_PY.read_text(encoding="utf-8")
    assert "def repair_watchdog" not in src, "repair_watchdog 函数定义残留"
    assert "repair_watchdog()" not in src, "run_repair 内 repair_watchdog() 调用残留"


def test_env_check_no_watchdog_path_const():
    """qiyi_env_check.py 无 WATCHDOG_TEMPLATE / _watchdog_target（落位路径常量死链清除）。"""
    src = ENV_CHECK_PY.read_text(encoding="utf-8")
    assert "WATCHDOG_TEMPLATE" not in src, "WATCHDOG_TEMPLATE 常量残留"
    assert "_watchdog_target" not in src, "_watchdog_target 函数残留"


def test_env_check_keeps_dev_skeleton():
    """dev_skeleton 通用骨架功能保留（六 agent 协同层、非 watchdog 专属，防误删）。"""
    src = ENV_CHECK_PY.read_text(encoding="utf-8")
    # 逐项独立断言（禁 assert X or Y）
    assert "DEV_SKELETON_SUBDIRS" in src, "dev_skeleton 常量被误删"
    assert "def check_dev_skeleton" in src, "check_dev_skeleton 被误删"
    assert "def repair_dev_skeleton" in src, "repair_dev_skeleton 被误删"


def test_orchestrator_no_watchdog_script_ref():
    """orchestrator.md 无 watchdog 脚本引用 + 无 PID 捕获（dispatch 前启 watchdog 段绝迹）。"""
    src = ORCH_MD.read_text(encoding="utf-8")
    assert "sky-agent-watchdog.py" not in src, "watchdog 脚本引用残留"
    assert "WATCHDOG_PID" not in src, "watchdog 启动命令 WATCHDOG_PID 残留"


def test_orchestrator_no_watchdog_rc_vocab():
    """orchestrator.md 无 watchdog rc 词表段（rc=1/2/3 分诊死链绝迹）。"""
    src = ORCH_MD.read_text(encoding="utf-8")
    assert "watchdog rc 词表" not in src, "watchdog rc 词表段残留"


def test_orchestrator_no_abort_pushjson_consume():
    """orchestrator.md 无 abort push.json 飞书卡片消费段（watchdog rc=1 后处置绝迹）。"""
    src = ORCH_MD.read_text(encoding="utf-8")
    assert "push.json" not in src, "abort push.json 消费段残留"
