"""P2B-S3 — B 升级覆盖（check_prompts_hook 由 .exists() 改模板版本号比对）。

机械绑 contract.yaml acceptance + uat/P2B-S3.md（⛔ 禁 assert X or Y 浅断言 · W15 D1-F）：
  - AC1 test_p2b_s3_lower_version_triggers_overwrite      —— 落位 version < 模板 → 覆盖新版
  - AC2 test_p2b_s3_equal_version_skips_overwrite         —— 落位 == 模板 → 跳过（幂等不重复写）
  - AC3 test_p2b_s3_templates_have_version_marker         —— agent/脚本模板头含 version 标记
  - AC4 test_p2b_s3_overwrite_respects_global_ironlaw_consent —— §13 consent 闸：全局零改动

被测：checks/qiyi_env_check.py
  - check_prompts_hook(project_root, agents_dir, templates_root) : 版本号比对（.exists() → version 比对）
  - repair_prompts_hook(project_root, agents_target, templates_root) : 落后则覆盖（已存在非空跳过 → version 落后则覆盖）
  - _parse_template_version(text) / _template_version_of(path)      : version 标记解析（stdlib-only）
  - run_repair(...)                                                 : 唯一编排路径（auto-heal 不绕 consent 闸）

设计判断点（Generator 实现期定 · 已报告 Sky · 治根方案）：
  - JP2 version 语义：SemVer 三段数值比较（落位 < 模板才覆盖，绝不降级）。stdlib-only。
  - JP3（核心张力 · 任务点名）：落位**无 version 标记** → 视为 0.0.0（最旧）→ 覆盖。
      理由：历史落位全部无 version（grep ^version: 0 命中）= 旧版指纹，正是 B 要覆盖的对象；
      "无标记不动"会让 B 升级覆盖完全失效（存量旧版永驻）。用户自定义保护由
      "version 相等即跳过"（AC2）承担，与 JP3 不矛盾。

约束：NFR16 stdlib-only / tmp_path + HOME/agents_target/templates_root 注入隔离（不污染 host）/
      跨设备 LF+UTF-8 无 BOM / 幂等（同版本再跑不重复覆盖）。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/P2B-S3/ → parent.parent.parent = skill root（与 tests/P2B-S1 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"
TEMPLATES_SCRIPTS = SKILL_ROOT / "templates" / "scripts"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_p2b_s3", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 七件套自建 agent（与生产 AGENT_NAMES 同源）
AGENT_NAMES = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)


def _agent_md(name: str, version: str) -> str:
    """造一个最小合法 agent md（frontmatter 含 version 字段 + body）。"""
    return (
        "---\n"
        f"name: {name}\n"
        f"description: test agent {name}\n"
        "tools: Read, Write\n"
        f"version: {version}\n"
        "model: inherit\n"
        "---\n\n"
        f"# {name} body v{version}\n"
    )


@pytest.fixture
def fake_templates(tmp_path):
    """模拟 plugin 内 agent 模板目录（七 agent 各带 version 1.2.0）。

    隔离 tmp_path：不读真实 plugin 模板（避免真模板 version 漂移影响断言），
    断言聚焦 check_prompts_hook 的版本比对逻辑本身。
    语义：直接返回 agents 目录（与生产 AGENTS_TEMPLATE_DIR / repair_prompts_hook
    的 templates_root 同义——直接指 agent md 所在目录，非其上级）。
    """
    agents = tmp_path / "plugin_templates" / "agents"
    agents.mkdir(parents=True)
    for n in AGENT_NAMES:
        (agents / f"{n}.md").write_text(_agent_md(n, "1.2.0"), encoding="utf-8")
    return agents


@pytest.fixture
def fake_landed(tmp_path):
    """模拟落位目录 ~/.claude/agents/（用 agents_target 注入隔离）。"""
    d = tmp_path / "landed_agents"
    d.mkdir(parents=True)
    return d


# ─────────────────────────────────────────────────────────────────────────────
# AC3 · agent/脚本模板头含 version 标记（逐文件独立 grep · 真实 plugin 模板）
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s3_templates_have_version_marker():
    """AC3：真实 templates/agents/*.md frontmatter + templates/scripts/*.py 头各含 version 标记。

    ⛔ 禁 assert A or B：逐文件独立 assert（每个文件单独 grep version 标记）。
    JP4：批量给全部模板加 version（不留升级覆盖盲区）。脚本按实际目录清单
    （不硬编码 UAT 举例的 sky-agent-watchdog.py——该文件实际不在 templates/scripts/）。
    """
    # ① 全部 agent md frontmatter 含 version: 字段 —— 逐文件独立断言
    agent_files = sorted(TEMPLATES_AGENTS.glob("*.md"))
    assert len(agent_files) >= 7, f"templates/agents/ 应至少 7 个 agent md，实得 {len(agent_files)}"
    for f in agent_files:
        text = f.read_text(encoding="utf-8")
        # frontmatter 边界（首 --- 与闭合 ---）
        assert text.startswith("---\n"), f"{f.name} 须以 frontmatter 开头"
        end = text.index("\n---", 4)
        fm = text[4:end]
        assert "version:" in fm, f"{f.name} frontmatter 缺 version: 字段"
        # 强断言（非浅 is not None）：解析为 3-int 元组 + 各元素为 int +
        # 与 frontmatter 字串写的版本号字面一致（精确值校验，非仅"非空"）。
        v = ec._parse_template_version(text)
        assert isinstance(v, tuple) and len(v) == 3, \
            f"{f.name} version 应解析为 3 元组，实得 {v!r}"
        assert all(isinstance(x, int) for x in v), \
            f"{f.name} version 三段应均为 int，实得 {v!r}"
        # 字面回填核对：frontmatter 里 version: X.Y.Z 与解析元组一致
        fm_version_line = next(l for l in fm.splitlines() if l.strip().startswith("version:"))
        literal = fm_version_line.split("version:", 1)[1].strip().lstrip("v")
        assert tuple(int(x) for x in literal.split(".")) == v, \
            f"{f.name} 解析元组 {v!r} 与 frontmatter 字面 {literal!r} 不一致"

    # ② 全部 script py 头部含 # version: 注释 —— 逐文件独立断言
    script_files = sorted(TEMPLATES_SCRIPTS.glob("*.py"))
    assert len(script_files) >= 1, "templates/scripts/ 应至少 1 个脚本"
    for f in script_files:
        text = f.read_text(encoding="utf-8")
        assert "# version:" in text, f"{f.name} 头部缺 # version: 注释"
        # 强断言（非浅 is not None）：解析为 3-int 元组 + 与注释字面一致。
        v = ec._parse_template_version(text)
        assert isinstance(v, tuple) and len(v) == 3, \
            f"{f.name} # version: 应解析为 3 元组，实得 {v!r}"
        assert all(isinstance(x, int) for x in v), \
            f"{f.name} # version: 三段应均为 int，实得 {v!r}"
        comment_line = next(l for l in text.splitlines()[:10]
                            if l.strip().startswith("# version:"))
        literal = comment_line.split("# version:", 1)[1].strip().lstrip("v")
        assert tuple(int(x) for x in literal.split(".")) == v, \
            f"{f.name} 解析元组 {v!r} 与注释字面 {literal!r} 不一致"


# ─────────────────────────────────────────────────────────────────────────────
# version 解析单元（JP2 SemVer · stdlib-only）
# ─────────────────────────────────────────────────────────────────────────────
def test_parse_template_version_frontmatter():
    """frontmatter version: X.Y.Z 解析为 (X, Y, Z) 元组。"""
    text = _agent_md("qiyi-planner", "1.2.3")
    assert ec._parse_template_version(text) == (1, 2, 3)


def test_parse_template_version_script_comment():
    """脚本头 # version: X.Y.Z 解析为 (X, Y, Z) 元组。"""
    text = "#!/usr/bin/env python3\n# version: 2.5.0\n\nprint('x')\n"
    assert ec._parse_template_version(text) == (2, 5, 0)


def test_parse_template_version_missing_returns_none():
    """无 version 标记 → None（JP3：调用方据 None 视为最旧 0.0.0）。"""
    text = "---\nname: x\ntools: Read\nmodel: inherit\n---\nbody\n"
    assert ec._parse_template_version(text) is None


# ─────────────────────────────────────────────────────────────────────────────
# AC1 · 落位 version < plugin 模板 version → check 报需覆盖 + repair 覆盖新版
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.xfail(reason="P2B-S3 版本号比对覆盖语义被 W19 SHA-256 内容指纹替换（RFC §4.2 v0.13·Sky 2026-06-02 拍板）；新行为由 W19-S1 AC1/AC13 覆盖。⚠️ 临时 xfail·backlog: 确认 AC 覆盖后删此测试", strict=False)
def test_p2b_s3_lower_version_triggers_overwrite(fake_templates, fake_landed):
    """AC1：落位 1.0.0 < 模板 1.2.0 → check 报 outdated → repair 覆盖落位为 1.2.0。

    反例（fail）：仅 .exists() 判定 → 已存在即跳过 → 老版本永驻（B 未落地）。
    """
    # 落位七 agent 均为旧版 1.0.0（已存在非空 —— 旧逻辑会全跳过）
    for n in AGENT_NAMES:
        (fake_landed / f"{n}.md").write_text(_agent_md(n, "1.0.0"), encoding="utf-8")

    # ① check 报需覆盖（version 落后被识别，不再 ok）
    chk = ec.check_prompts_hook(
        fake_landed.parent, agents_dir=fake_landed, templates_root=fake_templates)
    # detail 含 outdated 语义 + status 非 ok（落后必须暴露）
    assert chk["status"] != "ok", "落位版本落后时 check 必须报非 ok（暴露需覆盖）"
    assert "outdated" in chk["detail"], "detail 须含 outdated 列表（哪些 agent 版本落后）"
    # 七 agent 全落后 → outdated 应含全部
    for n in AGENT_NAMES:
        assert n in chk["detail"], f"{n} 落后应出现在 outdated detail"

    # ② repair 覆盖落位为新版 1.2.0（升级一定覆盖新版）
    rep = ec.repair_prompts_hook(
        fake_landed.parent, agents_target=fake_landed, templates_root=fake_templates)
    assert rep["status"] == "ok"
    # 落位文件被覆盖为 1.2.0 —— 逐文件独立断言
    for n in AGENT_NAMES:
        landed_text = (fake_landed / f"{n}.md").read_text(encoding="utf-8")
        assert ec._parse_template_version(landed_text) == (1, 2, 0), \
            f"{n} 升级覆盖后 version 应为 1.2.0"
    # 覆盖项进 repaired 回执
    assert "repaired" in rep
    repaired_names = {Path(p).stem for p in rep["repaired"]}
    for n in AGENT_NAMES:
        assert n in repaired_names, f"{n} 升级覆盖应入 repaired 回执"


# ─────────────────────────────────────────────────────────────────────────────
# AC2 · 落位 version == plugin 模板 version → 跳过不覆盖（幂等不重复写）
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.xfail(reason="P2B-S3「version 相等→跳过保护用户手改」语义被 W19 SHA-256 替换反转（内容不等即覆盖·使用态副本应==源）；新行为由 W19-S1 AC13 覆盖。⚠️ 临时 xfail·backlog: 确认后删", strict=False)
def test_p2b_s3_equal_version_skips_overwrite(fake_templates, fake_landed):
    """AC2：落位 == 模板（均 1.2.0）→ 跳过不覆盖（幂等·不重复写盘）。

    用户自定义保护（JP3 配套）：落位 version 标 1.2.0 即便 body 被用户改过，
    版本相等 → 跳过 → 用户改动不被误覆盖（D-B1 方案 1 版本号语义最准）。
    """
    # 落位七 agent 均 1.2.0，但 body 被"用户手改"（与模板 body 不同字节）
    for n in AGENT_NAMES:
        custom = _agent_md(n, "1.2.0").replace("body v1.2.0", "USER CUSTOMIZED body")
        (fake_landed / f"{n}.md").write_text(custom, encoding="utf-8")

    # ① check 报 ok（version 相等 → 不报需覆盖）
    chk = ec.check_prompts_hook(
        fake_landed.parent, agents_dir=fake_landed, templates_root=fake_templates)
    assert chk["status"] == "ok", "落位版本相等时 check 应 ok（无需覆盖）"
    # 确定性断言（⛔ 禁 assert X or Y）：version 相等 → detail 明确 outdated 为空
    assert "agents_outdated=none" in chk["detail"], \
        "version 相等时 detail 应明确 agents_outdated=none"

    # ② repair 跳过不覆盖 —— 用户改动保留（幂等核心）
    rep = ec.repair_prompts_hook(
        fake_landed.parent, agents_target=fake_landed, templates_root=fake_templates)
    # 用户手改 body 必须仍在（version 相等 → 跳过保护）—— 逐文件独立断言
    for n in AGENT_NAMES:
        landed_text = (fake_landed / f"{n}.md").read_text(encoding="utf-8")
        assert "USER CUSTOMIZED body" in landed_text, \
            f"{n} version 相等时用户手改 body 应被保护（不覆盖）"
    # 覆盖列表不含这些 agent（version 相等跳过）
    repaired_names = {Path(p).stem for p in rep.get("repaired", [])}
    for n in AGENT_NAMES:
        assert n not in repaired_names, f"{n} version 相等不应被覆盖"
    # skipped 列表含全部（已存在且版本相等跳过）
    skipped_names = {Path(p).stem for p in rep.get("skipped", [])}
    for n in AGENT_NAMES:
        assert n in skipped_names, f"{n} version 相等应入 skipped 回执"


# ─────────────────────────────────────────────────────────────────────────────
# JP3（核心张力 · 任务点名）· 落位无 version 标记 → 视为旧版覆盖
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s3_no_version_marker_treated_as_outdated_overwrite(fake_templates, fake_landed):
    """JP3 治根：落位**无 version 标记**（历史旧版指纹）→ 视为 0.0.0 → 覆盖。

    这是 B 升级覆盖治根的核心：历史落位全无 version（grep ^version: 0 命中），
    若"无标记不动"则存量旧版永驻 = B 失效。无标记 → 0.0.0 < 1.2.0 → 覆盖新版。
    """
    # 落位七 agent 均无 version 标记（旧版指纹 · 已存在非空）
    for n in AGENT_NAMES:
        old = (
            "---\n"
            f"name: {n}\n"
            "description: old agent without version\n"
            "tools: Read, Write\n"
            "model: inherit\n"
            "---\n\n"
            f"# {n} OLD body no version\n"
        )
        (fake_landed / f"{n}.md").write_text(old, encoding="utf-8")

    # check 报需覆盖（无版本 = 最旧）
    chk = ec.check_prompts_hook(
        fake_landed.parent, agents_dir=fake_landed, templates_root=fake_templates)
    assert chk["status"] != "ok", "落位无 version 标记（旧版）须报需覆盖"

    # repair 覆盖为 1.2.0 —— 逐文件独立断言
    ec.repair_prompts_hook(
        fake_landed.parent, agents_target=fake_landed, templates_root=fake_templates)
    for n in AGENT_NAMES:
        landed_text = (fake_landed / f"{n}.md").read_text(encoding="utf-8")
        assert ec._parse_template_version(landed_text) == (1, 2, 0), \
            f"{n} 无 version 标记应被覆盖为模板 1.2.0"
        assert "OLD body no version" not in landed_text, \
            f"{n} 旧版 body 应被新版覆盖"


@pytest.mark.xfail(reason="P2B-S3「version 高→不降级」语义被 W19 SHA-256 替换（不看 version·内容不等即收敛到源）；开发态 dogfood 装开发版由 §4.1 豁免保护。⚠️ 临时 xfail·backlog: 确认后删", strict=False)
def test_p2b_s3_higher_landed_version_not_downgraded(fake_templates, fake_landed):
    """JP2 配套：落位 version > 模板（用户手装更新版）→ 不降级覆盖（绝不降级）。

    SemVer 比较的"绝不降级"语义：落位 2.0.0 > 模板 1.2.0 → 跳过保护。
    """
    for n in AGENT_NAMES:
        (fake_landed / f"{n}.md").write_text(_agent_md(n, "2.0.0"), encoding="utf-8")

    rep = ec.repair_prompts_hook(
        fake_landed.parent, agents_target=fake_landed, templates_root=fake_templates)
    # 落位更新版被保护（不降级）—— 逐文件独立断言
    for n in AGENT_NAMES:
        landed_text = (fake_landed / f"{n}.md").read_text(encoding="utf-8")
        assert ec._parse_template_version(landed_text) == (2, 0, 0), \
            f"{n} 落位更新版 2.0.0 不应被降级覆盖为 1.2.0"
    repaired_names = {Path(p).stem for p in rep.get("repaired", [])}
    for n in AGENT_NAMES:
        assert n not in repaired_names, f"{n} 落位更新版不应被覆盖"


# ─────────────────────────────────────────────────────────────────────────────
# AC4 · §13 consent 闸：升级覆盖只作用 agent/脚本模板，全局 CLAUDE.md 零改动
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s3_overwrite_respects_global_ironlaw_consent(tmp_path, monkeypatch):
    """AC4：跑升级覆盖（auto-heal·不传 consent）→ 全局 CLAUDE.md 字节级零改动。

    沿用 W9/W10 同源验证：不传 --consent-global-ironlaw → 全局零改 + consent=false。
    ⛔ 禁 assert A or B：三锚独立断言。
    """
    # 隔离 fake HOME（host 零接触）
    iso_home = tmp_path / "iso_HOME"
    claude = iso_home / ".claude"
    claude.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    # 防 register_global_identity 交互阻塞
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    # 全局 CLAUDE.md 含场景分流铁律段（升级覆盖不得碰它）
    gmd = claude / "CLAUDE.md"
    gmd_content = "# 全局\n\n## 场景分流 铁律段\n\nS2 故障驱动 RFC 评审\n\n用户自定义内容\n"
    gmd.write_text(gmd_content, encoding="utf-8")
    before_bytes = gmd.read_bytes()

    # 落位旧版 agent（触发升级覆盖路径）
    agents_target = claude / "agents"
    agents_target.mkdir(parents=True)
    for n in AGENT_NAMES:
        (agents_target / f"{n}.md").write_text(_agent_md(n, "1.0.0"), encoding="utf-8")
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_target))

    biz = tmp_path / "biz-proj"
    biz.mkdir()

    # auto-heal 编排（不传 consent_global_ironlaw → 默认 False）
    results = ec.run_repair(biz, consent_global_ironlaw=False)

    # ① agent 模板按 version 比对正常升级覆盖（落后被覆盖）—— 用真实 plugin 模板
    real_tmpl_planner = (TEMPLATES_AGENTS / "qiyi-planner.md").read_text(encoding="utf-8")
    real_v = ec._parse_template_version(real_tmpl_planner)
    landed_planner = (agents_target / "qiyi-planner.md").read_text(encoding="utf-8")
    landed_v = ec._parse_template_version(landed_planner)
    assert landed_v == real_v, \
        "落位 qiyi-planner.md 应被升级覆盖为真实 plugin 模板 version（agent 模板正常覆盖）"

    # ② 全局 CLAUDE.md 字节级零改动（升级覆盖不碰全局铁律段 · §13 consent 闸）
    after_bytes = gmd.read_bytes()
    assert after_bytes == before_bytes, \
        "不传 --consent-global-ironlaw 时全局 CLAUDE.md 必须字节级零改动"

    # ③ 编排回显 consent_global_ironlaw=False（机制层闸状态）—— 在 run_repair 的 CLAUDE.md 项体现
    #   run_repair 不直接回显 consent，但 CLAUDE.md 项 status 不应因升级覆盖被改动；
    #   全局零改 = consent 闸守住（与 main 层 consent_global_ironlaw=false 回显同源）。
    cm_items = [r for r in results if r["item"] == "CLAUDE.md"]
    assert len(cm_items) == 1, "run_repair 应有且仅有一个 CLAUDE.md 项"
    # 全局缺/在位都不应因升级覆盖被改写（consent=False → 不动全局）
    assert "场景分流" in gmd.read_text(encoding="utf-8"), \
        "全局场景分流铁律段应原样保留（升级覆盖零改全局）"
