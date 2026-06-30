"""W-user-identity-global-l2 · 身份登记升级用户级（L2 全局 + L3 项目覆盖）。

锚 RFC docs/rfc/用户身份升级用户级登记RFC.md §4 契约 AC1-AC6。
被测：source/qiyi-aicoder-env/skills/qiyi-aicoder-env/checks/qiyi_env_check.py。

隔离：每个测试 monkeypatch HOME → tmp，使 global.yaml 落隔离目录
（_home() 运行时解析 HOME，不在 import 期冻结，故可被改写）。
"""
import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，直接把 checks 目录加入 sys.path 后 import 模块
CHECKS_DIR = Path(__file__).resolve().parent.parent / "checks"
sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    """把 HOME 指向 tmp，使 ~/.claude/qiyi-aicoder-env/global.yaml 落隔离目录。"""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    # 清掉可能干扰的 env 注入
    for k in ("SKY_USER_DISPLAY_NAME", "SKY_USER_OPEN_ID",
              "SKY_USER_PREFERRED_CHANNEL"):
        monkeypatch.delenv(k, raising=False)
    return home


def _write_global_yaml(home: Path, body: str) -> Path:
    p = home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return p


def _write_project_user_yaml(project_root: Path, body: str) -> Path:
    p = project_root / ".sky" / "user.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return p


# ── AC1：全局有身份、项目无 → resolve 返回全局值 ─────────────────────────────
def test_resolve_falls_back_to_global(isolated_home, tmp_path):
    _write_global_yaml(isolated_home,
                        "display_name: 全局人\n"
                        "feishu_open_id: ou_globalaaaaaaaa\n"
                        "preferred_channel: feishu_im\n")
    proj = tmp_path / "proj"
    proj.mkdir()
    ident = sec.resolve_user_identity(proj)
    assert ident["display_name"] == "全局人"
    assert ident["feishu_open_id"] == "ou_globalaaaaaaaa"
    assert ident["preferred_channel"] == "feishu_im"


# ── AC2：项目与全局同字段冲突 → 项目级逐字段覆盖 ──────────────────────────────
def test_project_overrides_global_per_field(isolated_home, tmp_path):
    _write_global_yaml(isolated_home,
                        "display_name: 全局人\n"
                        "feishu_open_id: ou_globalaaaaaaaa\n"
                        "preferred_channel: feishu_im\n")
    proj = tmp_path / "proj"
    proj.mkdir()
    # 项目只覆盖 display_name，其余字段缺 → 回落全局
    _write_project_user_yaml(proj,
                             "display_name: 项目人\n"
                             "registered_at: 2026-05-27T00:00:00+08:00\n")
    ident = sec.resolve_user_identity(proj)
    assert ident["display_name"] == "项目人"               # 项目覆盖
    assert ident["feishu_open_id"] == "ou_globalaaaaaaaa"  # 回落全局
    assert ident["preferred_channel"] == "feishu_im"       # 回落全局


# ── AC3：establish 全局缺身份且项目无 → 交互问一次并写全局 ─────────────────────
def test_establish_writes_global_identity(isolated_home, tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    answers = iter(["审核人", "ou_registeredxxx", ""])  # name / open_id / channel(默认)
    r = sec.register_global_identity(
        input_provider=lambda prompt: next(answers),
        confirm_provider=lambda info: True,
    )
    assert r["registered"] is True
    gy = isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    assert gy.exists()
    # 写全局后 resolve 能读到
    ident = sec.resolve_user_identity(proj)
    assert ident["display_name"] == "审核人"
    assert ident["feishu_open_id"] == "ou_registeredxxx"
    assert ident["preferred_channel"] == "feishu_im"
    # 不应在项目下落 user.yaml
    assert not (proj / ".sky" / "user.yaml").exists()


# ── AC4：SKY_USER_* env 注入 → 写全局 global.yaml（不写项目）────────────────────
def test_env_injection_writes_global(isolated_home, tmp_path, monkeypatch):
    monkeypatch.setenv("SKY_USER_DISPLAY_NAME", "环境人")
    monkeypatch.setenv("SKY_USER_OPEN_ID", "ou_envinjectaa")
    proj = tmp_path / "proj"
    proj.mkdir()
    r = sec.register_global_identity()  # 无 provider，走 env 注入路径
    assert r["registered"] is True
    gy = isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    assert gy.exists()
    text = gy.read_text(encoding="utf-8")
    assert "环境人" in text
    assert "ou_envinjectaa" in text
    assert not (proj / ".sky" / "user.yaml").exists()


# ── AC5：存量项目级 .sky/user.yaml 仍生效（向后兼容，作 L3 覆盖）──────────────
def test_existing_project_yaml_still_works(isolated_home, tmp_path):
    # 无全局身份，仅项目级（模拟 AmadeusCode 存量登记）
    proj = tmp_path / "proj"
    proj.mkdir()
    _write_project_user_yaml(proj,
                             "display_name: 晚荣\n"
                             "feishu_open_id: ou_04862a150def8723\n"
                             "preferred_channel: feishu_im\n"
                             "registered_at: 2026-05-25T00:00:00+08:00\n")
    ident = sec.resolve_user_identity(proj)
    assert ident["display_name"] == "晚荣"
    assert ident["feishu_open_id"] == "ou_04862a150def8723"
    assert ident["preferred_channel"] == "feishu_im"


# ── AC6：NFR17 不硬编码 display_name=sky/ceo，仍由用户输入 ─────────────────────
def test_no_hardcoded_identity(isolated_home, tmp_path):
    # ① 用户输入什么就写什么，绝不被 sky/ceo 替换
    answers = iter(["张三", "ou_zhangsanxxx", ""])
    sec.register_global_identity(
        input_provider=lambda prompt: next(answers),
        confirm_provider=lambda info: True,
    )
    gy = isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    text = gy.read_text(encoding="utf-8")
    assert "张三" in text
    assert "sky" not in text.lower()
    assert "ceo" not in text.lower()
    # ② 源码层不得出现硬编码 sky/ceo 作为 display_name 默认值
    src = (CHECKS_DIR / "qiyi_env_check.py").read_text(encoding="utf-8")
    assert 'display_name = "sky"' not in src
    assert 'display_name = "ceo"' not in src


# ── D5：解析后完整判定（全局+项目合并 display_name+open_id 齐）──────────────────
def test_identity_resolved_complete(isolated_home, tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    assert sec._identity_resolved_complete(proj) is False  # 全空
    _write_global_yaml(isolated_home,
                        "display_name: 全局人\n"
                        "feishu_open_id: ou_globalaaaaaaaa\n"
                        "preferred_channel: feishu_im\n")
    assert sec._identity_resolved_complete(proj) is True


# ── 集成：run_repair 走全局登记（env 注入 → 写全局，不写项目）─────────────────
def test_run_repair_registers_global_not_project(isolated_home, tmp_path, monkeypatch):
    monkeypatch.setenv("SKY_USER_DISPLAY_NAME", "集成人")
    monkeypatch.setenv("SKY_USER_OPEN_ID", "ou_integrateee")
    proj = tmp_path / "proj"
    proj.mkdir()
    results = sec.run_repair(proj)
    by_item = {r["item"]: r for r in results}
    # run_repair 结果含 global_identity 项（不再是项目级 user.yaml）
    assert "global_identity" in by_item
    assert by_item["global_identity"]["registered"] is True
    # 写全局，不在项目下落 user.yaml（T1 只写全局）
    assert (isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml").exists()
    assert not (proj / ".sky" / "user.yaml").exists()


# ── 健壮性：isatty 误报 True 但 stdin 实际 EOF → 软跳过不崩溃 ────────────────────
def test_register_global_eof_soft_skips(isolated_home, monkeypatch):
    import builtins

    class _FakeTTY:
        def isatty(self):
            return True  # 模拟 MSYS /dev/null 误报 isatty=True

    monkeypatch.setattr(sec.sys, "stdin", _FakeTTY())

    def _raise_eof(*a, **k):
        raise EOFError("EOF when reading a line")

    monkeypatch.setattr(builtins, "input", _raise_eof)
    # 无 provider、无 env、isatty 误报 True → 进交互分支但 input() EOF → 应软跳过
    r = sec.register_global_identity()
    assert r["registered"] is False
    assert r["status"] == "ok"
    assert not (isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml").exists()


# ── stdout 纯净：交互 prompt 必须写 stderr，不污染 stdout 的 JSON ──────────────
def test_prompt_input_writes_to_stderr(monkeypatch, capsys):
    import builtins
    monkeypatch.setattr(builtins, "input", lambda: "答案")
    val = sec._prompt_input("问题: ")
    captured = capsys.readouterr()
    assert val == "答案"
    assert "问题:" in captured.err   # prompt 落 stderr
    assert "问题:" not in captured.out  # stdout 不被污染（保 CLI JSON 纯净）


# ── AC10：写全局保留已有 project_kind/orchestration_override 与注释，损坏不清空 ──
def test_write_global_preserves_other_keys(isolated_home):
    gy = _write_global_yaml(isolated_home,
                            "# 我的全局配置（注释应保留）\n"
                            "project_kind: java_backend\n"
                            "orchestration_override:\n"
                            "  reviewer_paths:\n"
                            "    path_2_adversarial: false\n"
                            "一行没有冒号的怪内容也要保留\n")
    import os
    os.environ["SKY_USER_DISPLAY_NAME"] = "甲"  # 触发 env 写全局
    os.environ["SKY_USER_OPEN_ID"] = "ou_preservexx"
    try:
        sec.register_global_identity()
    finally:
        del os.environ["SKY_USER_DISPLAY_NAME"]
        del os.environ["SKY_USER_OPEN_ID"]
    text = gy.read_text(encoding="utf-8")
    assert "project_kind: java_backend" in text          # 其他键保留
    assert "path_2_adversarial: false" in text           # 嵌套键保留
    assert "# 我的全局配置（注释应保留）" in text          # 注释保留
    assert "一行没有冒号的怪内容也要保留" in text          # 损坏行不被清空
    assert "ou_preservexx" in text                        # 身份字段写入


# ── AC11：只填 display_name（open_id 空）→ 视为已登记、幂等不重复询问 ──────────
def test_display_name_only_is_registered(isolated_home, tmp_path):
    # 第一次：交互只填 display_name，open_id 留空（合法 = 跳过 IM 推送）
    answers = iter(["独行侠", "", ""])
    r1 = sec.register_global_identity(
        input_provider=lambda p: next(answers),
        confirm_provider=lambda info: True,
    )
    assert r1["registered"] is True
    proj = tmp_path / "proj"
    proj.mkdir()
    assert sec._identity_resolved_complete(proj) is True   # display_name 齐即完整
    # 第二次：幂等——不应再询问（provider 不被调用即证明）
    def _should_not_be_called(p):
        raise AssertionError("幂等被破坏：又来询问了")
    r2 = sec.register_global_identity(
        input_provider=_should_not_be_called,
        confirm_provider=_should_not_be_called,
    )
    assert r2["registered"] is False  # 已登记，幂等跳过


# ── 健壮性：写全局时 OSError（父路径被占为文件）→ 软失败不崩溃 ────────────────
def test_write_global_oserror_soft_fails(isolated_home, monkeypatch):
    # 把 ~/.claude/qiyi-aicoder-env 占成文件 → global.yaml 父目录 mkdir 必失败
    occupied = isolated_home / ".claude" / "qiyi-aicoder-env"
    occupied.write_text("我是文件不是目录", encoding="utf-8")
    monkeypatch.setenv("SKY_USER_DISPLAY_NAME", "乙")
    monkeypatch.setenv("SKY_USER_OPEN_ID", "ou_oserrorxx")
    r = sec.register_global_identity()  # 不应抛异常
    assert r["registered"] is False
    assert r["status"] in ("missing", "broken")  # 软失败回执，非崩溃


# ── registered_at 保留首次（不被后续写覆盖）──────────────────────────────────
def test_registered_at_preserved_first(isolated_home):
    gy = _write_global_yaml(isolated_home,
                            "display_name: 老用户\n"
                            "feishu_open_id: ou_firsttimexx\n"
                            "preferred_channel: feishu_im\n"
                            "registered_at: 2020-01-01T00:00:00+08:00\n")
    # 幂等已登记，直接构造一次写入验证 registered_at 不变
    sec._write_global_identity(gy, {
        "display_name": "老用户", "feishu_open_id": "ou_firsttimexx",
        "preferred_channel": "feishu_im", "registered_at": "2099-12-31T00:00:00+08:00",
    })
    text = gy.read_text(encoding="utf-8")
    assert "2020-01-01T00:00:00+08:00" in text   # 首次时间保留
    assert "2099-12-31" not in text              # 新时间不覆盖


# ── P1-4：check 模式也含 global_identity 只读项（与 repair 对称）──────────────
def test_run_check_includes_global_identity(isolated_home, tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    checks = sec.run_check(proj)
    items = [c["item"] for c in checks]
    assert "global_identity" in items


# ── round2 N2：env 只设 display_name（open_id 空）也应登记（与 AC11 一致）──────
def test_env_display_name_only_registers(isolated_home, monkeypatch):
    monkeypatch.setenv("SKY_USER_DISPLAY_NAME", "仅称呼")
    monkeypatch.delenv("SKY_USER_OPEN_ID", raising=False)
    r = sec.register_global_identity()
    assert r["registered"] is True
    text = (isolated_home / ".claude" / "qiyi-aicoder-env" / "global.yaml").read_text(encoding="utf-8")
    assert "仅称呼" in text


# ── round2 NEW-03：写身份保留同行的行内注释 ──────────────────────────────────
def test_write_global_preserves_inline_comment(isolated_home):
    gy = _write_global_yaml(isolated_home, "display_name: 旧名  # 这是我的行内注释\n")
    sec._write_global_identity(gy, {
        "display_name": "新名", "feishu_open_id": "", "preferred_channel": "feishu_im",
    })
    text = gy.read_text(encoding="utf-8")
    assert "新名" in text
    assert "这是我的行内注释" in text  # 行内注释保留


# ── round2 tmp 竞态/残留：os.replace 失败不残留 .tmp ──────────────────────────
def test_write_global_no_tmp_orphan_on_replace_failure(isolated_home, monkeypatch):
    import os as _os
    gy = sec._global_yaml_path()
    gy.parent.mkdir(parents=True, exist_ok=True)
    def _boom(src, dst):
        raise OSError("replace failed")
    monkeypatch.setattr(_os, "replace", _boom)
    r = sec._write_global_identity(gy, {
        "display_name": "甲", "feishu_open_id": "ou_orphantest", "preferred_channel": "feishu_im",
    })
    assert r["registered"] is False
    # 目录下不应残留任何 .tmp 文件
    leftover = list(gy.parent.glob("*.tmp"))
    assert leftover == [], f"残留 tmp: {leftover}"
