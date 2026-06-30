"""P2B-S5 — D 测试债（补 _validate_display_name / _validate_feishu_open_id 单测）。

机械绑 contract.yaml acceptance + uat/P2B-S5.md（⛔ 禁 assert X or Y 浅断言 · W15 D1-F）：
  - AC1 test_p2b_s5_validate_display_name_valid_cases    —— 合法 display_name（普通名 / 边界 1 与 50 / 含 :#" 不拒）
  - AC2 test_p2b_s5_validate_display_name_invalid_cases  —— 非法 display_name（空 / 纯空白 / >50 / 含 \n\r）+ NFR17 通用化
  - AC3 test_p2b_s5_validate_feishu_open_id_valid_cases  —— 合法 open_id（ou_ 前缀合规 / 空串允许跳过 IM 推送）
  - AC4 test_p2b_s5_validate_feishu_open_id_invalid_cases —— 非法 open_id（非 ou_ / 主体不足 6 位 / 含非法字符 / 超长）

被测：checks/qiyi_env_check.py（两函数现状已存在 L886/L902，本 story 为测试侧差量）
  - _validate_display_name(name) -> (bool, str)   规则：长度 1-50；拒 \n / \r；不强制拒 : / # / "（用 _yaml_safe_quote 转义）
  - _validate_feishu_open_id(open_id) -> (bool, str)  规则：^ou_[a-zA-Z0-9_-]{6,64}$；空串允许（跳过 IM 推送语义）

断言镜像真实现 reason 文案（权威源 = qiyi_env_check.py L886-914）：
  - 空 → reason 含「为空」
  - >50 → reason 含「超」+「50」
  - 含换行/回车 → reason 含「换行」「回车」
  - open_id 非法 → reason 含格式串「^ou_」

NFR17 通用化铁律：display_name 由用户输入，校验不得仅对 sky/ceo 放行——
  普通名（张三 / Alice / Bob）合法值正常通过，"sky"/"ceo" 不被特殊拒（与普通名同等放行）。

约束：NFR16 stdlib-only / 纯函数无副作用（无需 tmp_path）/ 跨设备 LF+UTF-8 无 BOM /
      ⛔ 每用例逐条独立 assert，禁 assert valid or expected 二选一。
"""
import importlib.util
import sys
from pathlib import Path

# tests/P2B-S5/ → parent.parent.parent = skill root（与 tests/P2B-S3 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_p2b_s5", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# ──────────────────────────────────────────────────────────────────────────
# AC1 — _validate_display_name 合法值（普通名 / 边界长度 1 与 50 / 含 :#" 不拒）
# ──────────────────────────────────────────────────────────────────────────
def test_p2b_s5_validate_display_name_valid_cases():
    # 普通中文名 → (True, "")
    ok_cn, why_cn = ec._validate_display_name("张三")
    assert ok_cn is True
    assert why_cn == ""

    # 普通英文名 → (True, "")
    ok_en, why_en = ec._validate_display_name("Alice")
    assert ok_en is True
    assert why_en == ""

    # 边界长度 1（最短合法）→ (True, "")
    ok_min, why_min = ec._validate_display_name("A")
    assert ok_min is True
    assert why_min == ""

    # 边界长度 50（最长合法，恰在上限）→ (True, "")
    name_50 = "x" * 50
    assert len(name_50) == 50  # 前置：构造确为 50 字符
    ok_max, why_max = ec._validate_display_name(name_50)
    assert ok_max is True
    assert why_max == ""

    # 含 yaml 特殊字符 : # " 但不强制拒（由 _yaml_safe_quote 安全转义）→ (True, "")
    ok_colon, why_colon = ec._validate_display_name("a:b")
    assert ok_colon is True
    assert why_colon == ""

    ok_hash, why_hash = ec._validate_display_name("a#b")
    assert ok_hash is True
    assert why_hash == ""

    ok_quote, why_quote = ec._validate_display_name('a"b')
    assert ok_quote is True
    assert why_quote == ""


# ──────────────────────────────────────────────────────────────────────────
# AC2 — _validate_display_name 非法值（空 / 纯空白 / >50 / 含 \n\r）+ NFR17 通用化
# ──────────────────────────────────────────────────────────────────────────
def test_p2b_s5_validate_display_name_invalid_cases():
    # 空串 → (False, reason 含「为空」)
    ok_empty, why_empty = ec._validate_display_name("")
    assert ok_empty is False
    assert "为空" in why_empty

    # 纯空白（strip 后为空）→ (False, 非空 reason)
    ok_blank, why_blank = ec._validate_display_name("   ")
    assert ok_blank is False
    assert why_blank != ""
    assert "为空" in why_blank

    # 超长 51 字符 → (False, reason 含「超」+「50」)
    name_51 = "y" * 51
    assert len(name_51) == 51  # 前置：构造确为 51 字符（恰越上限）
    ok_long, why_long = ec._validate_display_name(name_51)
    assert ok_long is False
    assert "超" in why_long
    assert "50" in why_long

    # 含换行 \n → (False, reason 含「换行」「回车」)
    ok_nl, why_nl = ec._validate_display_name("a\nb")
    assert ok_nl is False
    assert "换行" in why_nl
    assert "回车" in why_nl

    # 含回车 \r → (False, 非空 reason)
    ok_cr, why_cr = ec._validate_display_name("a\rb")
    assert ok_cr is False
    assert why_cr != ""
    assert "回车" in why_cr

    # NFR17 通用化：校验未硬编码锁 sky/ceo——
    #   普通名（非 sky/ceo）合法值正常通过 = 通用化（不仅对特定名放行）。
    ok_user1, why_user1 = ec._validate_display_name("Bob")
    assert ok_user1 is True
    assert why_user1 == ""

    ok_user2, why_user2 = ec._validate_display_name("产品经理小王")
    assert ok_user2 is True
    assert why_user2 == ""

    # NFR17 反向：通用化校验对 "sky" / "ceo" 与普通名同等对待——
    #   既不特殊放行也不特殊拒绝（合法长度 + 无非法字符 → 与 Bob 同样 (True, "")）。
    #   证明校验逻辑不含 if name in {"sky","ceo"} 之类硬编码分支。
    ok_sky, why_sky = ec._validate_display_name("sky")
    assert ok_sky is True
    assert why_sky == ""

    ok_ceo, why_ceo = ec._validate_display_name("ceo")
    assert ok_ceo is True
    assert why_ceo == ""


# ──────────────────────────────────────────────────────────────────────────
# AC3 — _validate_feishu_open_id 合法值（ou_ 前缀合规 / 空串允许跳过 IM 推送）
# ──────────────────────────────────────────────────────────────────────────
def test_p2b_s5_validate_feishu_open_id_valid_cases():
    # 合规 ou_ 前缀（主体 12 位字母数字，在 6-64 区间）→ (True, "")
    ok_basic, why_basic = ec._validate_feishu_open_id("ou_abc123def456")
    assert ok_basic is True
    assert why_basic == ""

    # 边界：主体恰 6 位（下限）→ (True, "")
    open_id_min = "ou_" + "a" * 6
    ok_min, why_min = ec._validate_feishu_open_id(open_id_min)
    assert ok_min is True
    assert why_min == ""

    # 边界：主体恰 64 位（上限）→ (True, "")
    open_id_max = "ou_" + "a" * 64
    ok_max, why_max = ec._validate_feishu_open_id(open_id_max)
    assert ok_max is True
    assert why_max == ""

    # 主体含合法字符集 _ 与 -（[a-zA-Z0-9_-]）→ (True, "")
    ok_dash, why_dash = ec._validate_feishu_open_id("ou_aB3-d_9xZ")
    assert ok_dash is True
    assert why_dash == ""

    # 空串允许（跳过 IM 推送语义）→ (True, "")
    ok_empty, why_empty = ec._validate_feishu_open_id("")
    assert ok_empty is True
    assert why_empty == ""


# ──────────────────────────────────────────────────────────────────────────
# AC4 — _validate_feishu_open_id 非法值（非 ou_ / 主体不足 6 / 含非法字符 / 超长）
# ──────────────────────────────────────────────────────────────────────────
def test_p2b_s5_validate_feishu_open_id_invalid_cases():
    # 非 ou_ 前缀 → (False, reason 含格式串 ^ou_)
    ok_noprefix, why_noprefix = ec._validate_feishu_open_id("abc123456")
    assert ok_noprefix is False
    assert "^ou_" in why_noprefix

    # 前缀对但主体不足 6 位（"ou_abc" 主体 "abc"=3 位 < 6）→ (False, 非空 reason)
    ok_short, why_short = ec._validate_feishu_open_id("ou_abc")
    assert ok_short is False
    assert why_short != ""
    assert "^ou_" in why_short

    # 含非法字符 @（不在 [a-zA-Z0-9_-]）→ (False, 非空 reason)
    ok_at, why_at = ec._validate_feishu_open_id("ou_abc@123")
    assert ok_at is False
    assert why_at != ""
    assert "^ou_" in why_at

    # 超长：主体 65 位（> 64 上限）→ (False, 非空 reason)
    open_id_over = "ou_" + "a" * 65
    ok_over, why_over = ec._validate_feishu_open_id(open_id_over)
    assert ok_over is False
    assert why_over != ""
    assert "^ou_" in why_over

    # 前缀大小写敏感：大写 OU_ 不匹配（正则锚定小写 ou_）→ (False, 非空 reason)
    ok_upper, why_upper = ec._validate_feishu_open_id("OU_abc123def")
    assert ok_upper is False
    assert why_upper != ""
    assert "^ou_" in why_upper
