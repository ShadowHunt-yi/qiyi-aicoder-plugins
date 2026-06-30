#!/usr/bin/env python3
"""qiyi-aicoder-env 结构自检。只校验不实跑产生真实产物（feedback_skill_build_only）。
输出 JSON {checks:[{name,pass,detail}], all_pass}；exit 0 全过 / 1 有失败。
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path(os.path.expanduser("~"))
SHIP_GATE = HOME / ".claude" / "scripts" / "qiyi-ship-gate.py"
AGENTS = ["qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
          "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase"]
PACK = ["scenario-routing.md", "rfc-approved.tmpl.ini", "contract.tmpl.yaml",
        "flag.tmpl.yaml", "uat.tmpl.md", "skill-map.md", "feishu-sync.md",
        "standard-docs.md", "architecture-patterns.md", "api-design.md",
        "database-design.md", "security-architecture.md"]

# W19-S2（§4.1）：plugin agent 形态两阶段「正确状态」相反。
#   Step1 使用态 copy 模式（plugin 无原生 agents/）：正确状态 = 存在且 == 源；
#   Step2 原生（plugin 有原生 agents/）：正确状态 = 不存在（残留→删除解遮蔽·W20-S3 转真验证）。
_STAGE_USAGE_STEP1 = "usage_step1"
_STAGE_NATIVE_STEP2 = "native_step2"

# W20-S3 AC4（§4.3/§4.6.1·决策 #11）：双位置指纹校验的两位置。
#   plugin 根 = code-root 上一级 = source/qiyi-aicoder-env/（W20-S1 agent 迁入位·plugin 原生）。
#   ROOT = source/qiyi-aicoder-env/skills/qiyi-aicoder-env → 上两级 = plugin 根。
PLUGIN_ROOT = ROOT.parent.parent
# 受管 agent 绝对名单（与 qiyi_env_check MANAGED_AGENT_NAMES 同源镜像·双位置指纹逐文件
#   校验清单·禁泛 glob 漏一个）。selftest AGENTS（7 核心·W10 既有）不含 extra
#   （qiyi-orchestrator + qiyi-planner-reviewer）→ 双位置校验须用 MANAGED 全清单（非 7）。
# W27-S4：W12 RFC 评估族两 agent 整族删（旧名收编 qiyi_env_check orphan denylist·
#   存量残留 auto-heal 清）→ 名单 = 7 核心 + 2 extra 共 9（原名 AGENTS_TEN 改名对齐实数）。
AGENTS_MANAGED = AGENTS + ["qiyi-orchestrator", "qiyi-planner-reviewer"]


def _load_qiyi_env_check():
    """W19-S2：按文件路径加载 checks/qiyi_env_check.py（复用 W19-S1 收敛引擎·不重造）。

    selftest 单文件分发不引 package import；importlib.spec_from_file_location 与
    tests/W19-S1 同模式加载，供 c_three_drift_types_converge 调 converge_agents。
    """
    spec = importlib.util.spec_from_file_location(
        "qiyi_env_check_selftest", ROOT / "checks" / "qiyi_env_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha256_of(path: Path) -> str:
    """W19-S2（§4.2）：算文件字节 SHA-256 十六进制摘要（stdlib·与收敛同口径）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _frontmatter(text: str) -> dict:
    """解析 YAML frontmatter。闭合分隔符必须是独立行首 ---（防值内 '---' 子串截断）。
    剥 BOM/CRLF 保跨平台健壮。"""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}
    fm = {}
    for line in lines[1:end]:
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip()
    return fm


def c_skillmd():
    t = _read(ROOT / "SKILL.md")
    fm = _frontmatter(t)
    ok = fm.get("name") == "qiyi-aicoder-env" and bool(fm.get("description"))
    ok2 = "建立/初始化环境" in t and "不做流程编排" in t
    return _c("skillmd_frontmatter", ok and ok2,
              f"name={fm.get('name')} desc={'set' if fm.get('description') else 'EMPTY'} menu&handoff={ok2}")


def c_seven_agents():
    """W26-S2（P9·RFC §1.4）：校验 agent 全集（术语对齐实际 agent 数）。

    现状（W25 实证·根因 D 文档同步债）：c_seven_agents 名「seven」+ 只校 AGENTS(7 核心)·与实际
    agent 全集脱节——「只校 7」漏校 extra agent 的 frontmatter（缺/坏不被抓）。
    P9 改为校 AGENTS_MANAGED（与 qiyi_env_check MANAGED_AGENT_NAMES 同源镜像），覆盖
    templates/agents/ 实际全集（项名仍叫 seven_agents 保 selftest 项名稳定·语义已升全集校验）。
    W27-S4：W12 族删 2 个后全集 = 9（7 核心 + orchestrator + planner-reviewer）。
    """
    d = ROOT / "templates" / "agents"
    # 校验全集 = AGENTS_MANAGED（templates/agents/ 下实际 9 个 agent md·W27-S4 删除态）。
    full_agents = AGENTS_MANAGED
    miss, bad = [], []
    for n in full_agents:
        f = d / f"{n}.md"
        if not f.exists():
            miss.append(n); continue
        fm = _frontmatter(_read(f))
        if not fm.get("name") or not fm.get("description"):
            bad.append(n)
    return _c("seven_agents", not miss and not bad,
              f"checked={len(full_agents)} missing={miss or 'none'} bad_frontmatter={bad or 'none'}")


def c_three_drift_types_converge(agents_target=None, src_agents=None):
    """W19-S2 AC3（§7）：三类漂移态（缺/篡改/废弃）→ 调收敛 → 验逐文件 SHA-256 == 源。

    扩展非重写 c_seven_agents（现状仅「模板文件存在 + 非空」），升级为 §4.2 指纹校验：
    在隔离 fake HOME 造三类漂移（缺一个 agent / 篡改一个 / 造废弃 qiyi-x.md）→ 调
    W19-S1 converge_agents 收敛 → 验缺件装回==源 + 篡改件覆盖==源 + 废弃件被清理。

    参数（测试可注入隔离·默认 None 时自建 tmp 隔离环境·host 零接触）：
      agents_target：~/.claude/agents/ 收敛目标（注入隔离目录）
      src_agents   ：发布包/plugin 源 templates/agents/（收敛权威源）

    返回 _c 结构 {name, pass, detail}。⛔ 三类独立判据（缺/篡改/废弃）AND 收敛全成功。
    """
    import tempfile

    ec = _load_qiyi_env_check()

    def _run(agents_target: Path, src_agents: Path) -> dict:
        agents_target = Path(agents_target)
        src_agents = Path(src_agents)
        # 三类漂移基线：先装齐（== 源），再造缺/篡改/多
        missing_name = "qiyi-evaluator"
        tampered_name = "qiyi-planner"
        orphan_name = "qiyi-agent-watchdog"  # denylist 内本 skill 历史废弃 agent
        # 收敛后逐文件比对（缺件装回 + 篡改覆盖 → SHA-256 == 源）
        ec.converge_agents(agents_target=agents_target, src_agents=src_agents)
        # 判据 1：缺件收敛后装回且 SHA-256 == 源
        missing_ok = (
            (agents_target / f"{missing_name}.md").exists()
            and _sha256_of(agents_target / f"{missing_name}.md")
            == _sha256_of(src_agents / f"{missing_name}.md"))
        # 判据 2：篡改件收敛后覆盖且 SHA-256 == 源
        tampered_ok = (
            _sha256_of(agents_target / f"{tampered_name}.md")
            == _sha256_of(src_agents / f"{tampered_name}.md"))
        # 判据 3：废弃 qiyi-x.md 被清理（不再存在）
        orphan_cleaned = not (agents_target / f"{orphan_name}.md").exists()
        ok = missing_ok and tampered_ok and orphan_cleaned
        return _c("three_drift_types_converge", ok,
                  f"missing_back_eq_src={missing_ok} tampered_overwrite_eq_src={tampered_ok} "
                  f"orphan_cleaned={orphan_cleaned}")

    # 注入态（测试已造好三类漂移）：直接收敛 + 校验
    if agents_target is not None and src_agents is not None:
        return _run(agents_target, src_agents)

    # 默认态（main() 自检调用）：tmp 隔离自建三类漂移 → 收敛 → 校验（host 零接触）
    with tempfile.TemporaryDirectory(prefix="qiyi_aicoder_env_w19s2_drift_") as td:
        td_path = Path(td)
        src = td_path / "plugin_src" / "templates" / "agents"
        src.mkdir(parents=True)
        real_src = ROOT / "templates" / "agents"
        for n in AGENTS:
            (src / f"{n}.md").write_text(
                (real_src / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
        target = td_path / "iso_HOME" / ".claude" / "agents"
        target.mkdir(parents=True)
        # 装齐基线
        for n in AGENTS:
            (target / f"{n}.md").write_text(
                (src / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
        # 造三类漂移
        (target / "qiyi-evaluator.md").unlink()                       # 缺
        (target / "qiyi-planner.md").write_text(                      # 篡改
            (src / "qiyi-planner.md").read_text(encoding="utf-8") + "\nDRIFT\n",
            encoding="utf-8")
        (target / "qiyi-agent-watchdog.md").write_text(               # 多（废弃）
            "# deprecated orphan", encoding="utf-8")
        return _run(target, src)


def c_stage_judgement(release_pkg=None, agents_target=None):
    """W19-S2 AC4 / W20-S3 AC3（§7/§4.1）：阶段判定 + Step2 真删除验证。

    §4.1 使用态两阶段「正确状态」相反，校验前先识别阶段（判 plugin 原生 agents/）：
      - 无原生 agents/ → Step1 使用态 copy 模式（正确状态 = 存在且 == 源）；
      - 有原生 agents/ → Step2 治根（正确状态 = 不存在·残留→删除解遮蔽）。

    W20-S3 AC3 真差量（contract W20-S3-D3）：W19-S2「删除动作明确留 Step2 不实现」→ 转**真删除
    验证**——当注入 agents_target（使用态 ~/.claude/agents/）且 plugin 有原生 agents/（Step2 形态）
    时，调生产 _delete_residual_managed_agents（W20-S2 收敛引擎·精确 §12.1 10 名单·非泛删 qiyi-*·
    复用不重造）真删使用态本 skill 管理残留解遮蔽。删除走 MANAGED_AGENT_NAMES 精确白名单
    （C3 约束 1：别 skill / 用户自建 qiyi-* 一律保留·spared）。

    参数：
      release_pkg：mock plugin 根（注入·判 <pkg>/agents/ 是否含原生 qiyi-*.md）。默认 None → 本 skill ROOT。
      agents_target：使用态 ~/.claude/agents/（注入隔离·Step2 形态时真删本 skill 管理残留；
        None 时仅识别不删·沿用 W19-S2 纯识别语义·向后兼容）。
    返回 dict：stage（usage_step1 / native_step2）+ correct_state（exists_and_equals_source / absent）。
      Step2 + agents_target 注入态另带 deleted（被删残留路径回执·可观测·与生产 _delete 回执同口径）。
    """
    pkg = Path(release_pkg) if release_pkg is not None else ROOT
    if (pkg / "agents").is_dir():
        # 有原生 agents/ → Step2 治根（正确状态=不存在·残留→删除解遮蔽·W20-S3 转真删除验证）
        result = {"stage": _STAGE_NATIVE_STEP2, "correct_state": "absent"}
        if agents_target is not None:
            # W20-S3 AC3：复用生产 _delete_residual_managed_agents 真删使用态本 skill 管理残留
            #   （精确 §12.1 10 名单·非泛删 qiyi-*·C3 约束 1·删除引擎不重造）。
            # W20-round2 簇 D（HIGH-2·半迁移误删护栏）：传 plugin_root=pkg（mock plugin 根·已判含
            #   原生 agents/）→ 与生产 repair_prompts_hook 同口径逐 agent 配对（有替身才删）。pkg 含全
            #   10 原生时全删不变（零破坏）；半迁移 pkg 只删有替身者（防未迁 agent 全局副本消失）。
            ec = _load_qiyi_env_check()
            result["deleted"] = ec._delete_residual_managed_agents(
                Path(agents_target), plugin_root=pkg)
        return result
    # 无原生 agents/ → Step1 使用态 copy 模式（正确状态=存在且==源·不进 Step2 删残留·向后兼容）
    return {"stage": _STAGE_USAGE_STEP1, "correct_state": "exists_and_equals_source"}


def c_dual_location_fingerprint():
    """W20-S3 AC4（§4.3/§4.6.1·决策 #11）：校验 plugin 根 agents/ 与保留 templates/agents/ 双位置指纹。

    W20-S1 把 10 agent 迁入 plugin 根 source/qiyi-aicoder-env/agents/（plugin 原生·CC 跟随版本加载），
    skill 内 templates/agents/ 保留一份作 selftest 指纹基线（决策 #11·非删 templates）。本检查防：
      - plugin 根迁移漂移（迁入位某 agent 缺/被改 → 与 templates 指纹不符）；
      - templates 指纹失效（保留位某 agent 缺/漂移 → 指纹基线不可信）。

    三判据（⛔ 各独立·AND·禁 or 二选一）：
      ① plugin 根 agents/qiyi-*.md 全 MANAGED 在位（AGENTS_MANAGED·迁入位校验）；
      ② templates/agents/qiyi-*.md 全 MANAGED 在位（保留指纹基线·决策 #11）；
      ③ 双位置同名 agent SHA-256 一致（plugin 根 == templates 指纹·逐文件·非抽样）。

    跨平台：Path API 不写 "/" 字面拼接·SHA-256 按字节摘要（不受换行/编码影响）。
    返回 _c 结构 {name, pass, detail}。
    """
    plugin_agents = PLUGIN_ROOT / "agents"
    templates_agents = ROOT / "templates" / "agents"
    plugin_missing, templates_missing, drifted = [], [], []
    for n in AGENTS_MANAGED:
        p_file = plugin_agents / f"{n}.md"
        t_file = templates_agents / f"{n}.md"
        p_exists = p_file.is_file()
        t_exists = t_file.is_file()
        if not p_exists:
            plugin_missing.append(n)
        if not t_exists:
            templates_missing.append(n)
        # 双位置都在才比对 SHA-256（任一缺已计入 missing·不再重复计漂移）
        if p_exists and t_exists and _sha256_of(p_file) != _sha256_of(t_file):
            drifted.append(n)
    ok = not plugin_missing and not templates_missing and not drifted
    return _c("dual_location_fingerprint", ok,
              f"plugin_root_missing={plugin_missing or 'none'} "
              f"templates_missing={templates_missing or 'none'} "
              f"sha256_drifted={drifted or 'none'} "
              f"(plugin_root={plugin_agents})")


def c_generator_tdd():
    t = _read(ROOT / "templates" / "agents" / "qiyi-generator.md")
    ok = "superpowers:test-driven-development" in t
    return _c("generator_tdd_source", ok,
              "qiyi-generator.md body 含 superpowers:test-driven-development" if ok
              else "缺 TDD 纪律权威源标注")


def c_pack():
    d = ROOT / "templates" / "pack"
    miss = [n for n in PACK if not (d / n).exists()]
    blk = (ROOT / "templates" / "claude-md-block.md").exists()
    return _c("pack_complete", not miss and blk,
              f"pack_missing={miss or 'none'} claude_md_block={blk}")


def c_shipgate():
    if not SHIP_GATE.exists():
        return _c("shipgate_printprompt", False, f"{SHIP_GATE} 不存在（复用既有 hook，不重造）")
    try:
        r = subprocess.run([sys.executable, str(SHIP_GATE), "__selftest__",
                            "--project-root", str(ROOT), "--print-prompt"],
                           capture_output=True, timeout=20)
        stdout = r.stdout.decode("utf-8", errors="replace") if r.stdout else ""
        ok = r.returncode == 0 and bool(stdout.strip())
        return _c("shipgate_printprompt", ok,
                  f"qiyi-ship-gate.py --print-prompt rc={r.returncode} out={'set' if stdout.strip() else 'EMPTY'}")
    except Exception as e:
        return _c("shipgate_printprompt", False, f"qiyi-ship-gate.py 探测异常: {e}")


def c_env_check():
    f = ROOT / "checks" / "qiyi_env_check.py"
    if not f.exists():
        return _c("env_check_present", False, "checks/qiyi_env_check.py 不存在")
    try:
        r = subprocess.run([sys.executable, str(f), "--check-only", "--project-root", str(ROOT)],
                           capture_output=True, text=True, timeout=30)
        json.loads(r.stdout)  # 合法 JSON（rc 0/1 均合法：1=有缺需关注，非脚本错误）
        return _c("env_check_present", True,
                  f"qiyi_env_check.py 可运行且产合法 JSON（rc={r.returncode}，1=有缺属正常语义）")
    except Exception as e:
        return _c("env_check_present", False, f"qiyi_env_check.py 运行异常: {e}")


def c_auto_heal_closure():
    """W10/T3=B（D24 锚 auto_heal）+ W20-S3 AC5（triage round3 Step2 适配）：
    覆盖『缺件态 → 调 auto-heal → 验闭环达成』（RFC §14.5 影响范围第三条）。tmp_path 隔离不污染 host：
      ① 模拟缺件态（fake HOME，全局 agents/ship-gate 缺；pack 等环境产物缺）
      ② 调 auto-heal（subprocess 真跑生产 qiyi_env_check.py --mode auto-heal，HOME 注入 fake）
      ③ 按 plugin 形态分阶段验闭环（W20-S3 AC5·Step2-aware）。

    ⚠️ W20-S3 AC5（triage round3·与 check_prompts_hook round3 对称）——现状 ok_agents =
    all((agents_target/f"{n}.md").exists()) 是 **Step1 闭环语义**（期望 auto-heal cp 装齐 agent 到
    ~/.claude/agents/）。但 W20-S1 把 agent 迁 plugin 根后，生产 main 传真实 plugin 根
    （SKILL_ROOT.parent.parent·已含原生 agents/）→ 走 STAGE_NATIVE_STEP2（plugin 级生效·不 cp·
    删残留）→ agents_target 留空 + ship-gate 不重装（prompts_hook 早 ok）→ ok_agents/ok_gate 落空 →
    c_auto_heal_closure pass=False（**功能正常**·agent 走 plugin 级·仅这条 Step1 断言没适配 Step2）。

    Step2-aware 分阶段闭环（据真实 plugin 根是否含原生 agents/ 分流·复用生产 _plugin_has_native_agents）：
      - Step2（plugin 有原生·开发仓现状/安装位 ship 后）：闭环 = ① agents_target 无 qiyi-* 残留
        （不再 cp·非 ok_agents 期望装齐）+ ② plugin 根原生 agents/qiyi-*.md 在位（agent 走 plugin 级可用）；
        ⛔ 不验 ok_agents（cp 装齐）/ ok_gate（ship-gate 重装）——Step2 形态二者本就不发生（非缺陷）。
      - Step1（plugin 无原生·向后兼容）：仍验 copy 闭环（ok_agents 装齐 + ok_gate·W19/W10 语义不变）。
    两阶段共同验：ok_mode + ok_pack + ok_s3 + ok_dev + all_ok=True（与 plugin 形态无关·恒验）。

    扩展既有 selftest.py 不新建同名 stub；本函数构造 → 自检 → 清理一气呵成。"""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="qiyi_aicoder_env_self_") as td:
        td_path = Path(td)
        # ① 构造缺件态——隔离 fake HOME（host 零接触）
        iso_home = td_path / "iso_HOME"
        iso_home.mkdir()
        # 全局 CLAUDE.md 仅含『场景分流』骨架（避免被 broken 阻断；
        # consent 闸默认 False，auto-heal 不动全局，沿用 W10-AC4 语义）
        (iso_home / ".claude").mkdir()
        (iso_home / ".claude" / "CLAUDE.md").write_text(
            "# 全局\n## 代码变更场景分流\nS1/S2/S3\n", encoding="utf-8")
        # 全局 agents/ + scripts/ 故意缺（待 auto-heal 自愈）
        # ADV-W10-01（Round 2）：stage fake bmad-* skill 让 check_bmad 通过——
        # BMAD 是第三方 skill 不自动装（§7.1），本闭环测仅验 W10 自愈范围内
        # 环境产物全装齐 + all_ok=True 收敛。fake skill 仅供单测模拟『用户已装 BMAD』。
        fake_bmad = iso_home / ".claude" / "skills" / "bmad-create-prd"
        fake_bmad.mkdir(parents=True)
        (fake_bmad / "SKILL.md").write_text("# fake bmad skill", encoding="utf-8")
        # 项目 root 全空（缺 pack 产物 + §3）
        proj = td_path / "fake_proj"
        proj.mkdir()
        agents_target = iso_home / ".claude" / "agents"
        # ② 调 auto-heal（核心闭环——auto_heal_from_missing_to_complete）
        env = {**os.environ, "HOME": str(iso_home),
               "QIYI_AGENTS_TARGET": str(agents_target),
               "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run(
            [sys.executable, str(ROOT / "checks" / "qiyi_env_check.py"),
             "--mode", "auto-heal", "--project-root", str(proj)],
            capture_output=True, env=env, timeout=60,
        )
        try:
            stdout = r.stdout.decode("utf-8", errors="replace") if r.stdout else ""
            data = json.loads(stdout)
        except Exception as e:
            return _c("auto_heal_closure", False,
                      f"auto-heal stdout 非合法 JSON: {e}; rc={r.returncode} "
                      f"stderr={r.stderr[:200]}")
        # ③ 验闭环：mode=auto-heal + 关键产物落位 + all_ok（与 plugin 形态无关·恒验）
        ok_mode = data.get("mode") == "auto-heal"
        # W26-S1 P25/DR1 退役：业务项目 auto-heal 闭环正确态 = **无 .qiyi/pack/ 副本**（读 plugin
        #   正本·副本零消费方）。退役前验「逐件装齐 .qiyi/pack」·退役后验「无 .qiyi/pack 副本」。
        ok_pack = not (proj / ".qiyi" / "pack").exists()
        ok_s3 = (proj / "CLAUDE.md").exists() and "研发流程" in (
            proj / "CLAUDE.md").read_text(encoding="utf-8")
        # W17-S1（真集成 guard）：业务项目跑 auto-heal 后 dev/ 根真建出。
        # W26-S2 DR15 退役顶层骨架：原验 dev/ + staging/rfc-preview/subagent-share 三子目录·
        #   该顶层骨架已退役（无消费方·per-W 子结构由 repair_per_w_skeleton 建）→ 改只验 dev/ 根。
        ok_dev = (proj / "dev").is_dir()
        # ADV-W10-01（Round 2）：all_ok 收紧——auto-heal 闭环必须 all_ok=True
        # （fake BMAD 已 stage 让 check_bmad 通过 → 全 ok 收敛可达）
        ok_all_ok = data.get("all_ok") is True
        # 与 plugin 形态无关的共同闭环判据（恒验·两阶段一致）
        ok_common = ok_mode and ok_pack and ok_s3 and ok_dev and ok_all_ok

        # W20-S3 AC5：据真实 plugin 根形态分阶段验 agent 闭环（生产 main 传真实 plugin 根
        #   SKILL_ROOT.parent.parent → subprocess auto-heal 据其原生形态走 Step1/Step2）。
        #   复用生产 _plugin_has_native_agents（与 main 同口径·不重造形态判定）。
        ec = _load_qiyi_env_check()
        is_native_step2 = ec._plugin_has_native_agents(PLUGIN_ROOT)
        if is_native_step2:
            # Step2 闭环：agents_target 无 qiyi-* 残留（不再 cp·解遮蔽）+ plugin 根原生在位（agent 走 plugin 级）。
            #   ⛔ 不验 ok_agents（cp 装齐）/ ok_gate（ship-gate 重装）——Step2 形态二者本不发生（非缺陷）。
            residual = sorted(p.name for p in agents_target.glob("qiyi-*.md")) \
                if agents_target.is_dir() else []
            ok_agents_step2 = (not residual)  # 无 qiyi-* 残留 = Step2 正确状态（不再 cp）
            ok_plugin_native = (PLUGIN_ROOT / "agents").is_dir() and all(
                (PLUGIN_ROOT / "agents" / f"{n}.md").is_file() for n in AGENTS_MANAGED)
            ok = ok_common and ok_agents_step2 and ok_plugin_native
            return _c("auto_heal_closure", ok,
                      f"stage={_STAGE_NATIVE_STEP2} mode={data.get('mode')} "
                      f"residual_empty={ok_agents_step2}(residual={residual or 'none'}) "
                      f"plugin_native_present={ok_plugin_native} "
                      f"pack={ok_pack} s3={ok_s3} dev_skeleton={ok_dev} "
                      f"all_ok={data.get('all_ok')} "
                      f"repaired={[r.get('item') for r in data.get('repaired', [])]}")
        # Step1 闭环（plugin 无原生·向后兼容·W19/W10 语义不变）：cp 装齐 + ship-gate 重装。
        ok_agents = all((agents_target / f"{n}.md").exists() for n in AGENTS)
        ok_gate = (iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py").exists()
        ok = ok_common and ok_agents and ok_gate
        return _c("auto_heal_closure", ok,
                  f"stage={_STAGE_USAGE_STEP1} mode={data.get('mode')} agents={ok_agents} "
                  f"gate={ok_gate} pack={ok_pack} s3={ok_s3} dev_skeleton={ok_dev} "
                  f"all_ok={data.get('all_ok')} "
                  f"repaired={[r.get('item') for r in data.get('repaired', [])]}")


def c_v2_surface():
    """W7：v2/v2.1/v2.2 新增能力结构面在位（W2 --check-only 真分离 / W3 --mode 三态 /
    W4 重启提示 / W6 Planner 校验模式 / W9 分发自包含 / W10 auto-heal 自愈链路），
    纯文本结构校验，零副作用。"""
    envc = _read(ROOT / "checks" / "qiyi_env_check.py")
    evalmd = _read(ROOT / "templates" / "agents" / "qiyi-evaluator.md")
    skill = _read(ROOT / "SKILL.md")
    w2 = "def run_check(" in envc                                  # W2 只读编排
    w3 = '"--mode"' in envc and "establish" in envc and "repair" in envc  # W3 三态
    w4 = "RESTART_NOTICE" in envc and "重启" in skill              # W4 重启三处
    w6 = "Planner 产物校验模式" in evalmd                          # W6 并列模式
    # W9 分发自包含：repair_ship_gate + repair_global_ironlaw + consent CLI 闸
    # + 发布集随附精简版 ship-gate（脱敏：无飞书内部 wiki URL）
    sg_tmpl = _read(ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py")
    w9 = ("def repair_ship_gate(" in envc and "def repair_global_ironlaw(" in envc
          and "consent-global-ironlaw" in envc
          and bool(sg_tmpl) and "feishu.cn" not in sg_tmpl)
    # W10 用户安装自愈执行链路（§14）：
    #   D22 qiyi_env_check.py argparse choices 含 auto-heal
    #   D23 SKILL.md 入口含『selftest + auto-fix』
    #   D24 selftest.py 含 auto_heal 闭环（本函数同文件即满足，文件内 grep）
    self_txt = _read(ROOT / "selftest.py")
    w10 = ('"auto-heal"' in envc and "selftest + auto-fix" in skill
           and "auto_heal" in self_txt)
    ok = w2 and w3 and w4 and w6 and w9 and w10
    return _c("v2_surface", ok,
              f"W2_run_check={w2} W3_mode={w3} W4_restart={w4} "
              f"W6_planner_mode={w6} W9_self_contained={w9} W10_auto_heal={w10}")


def _c_stage_judgement_default():
    """W19-S2 AC4 默认态自检：本 skill ROOT 无原生 agents/（agent 在 templates/agents/）
    → 应判 Step1 使用态 copy 模式。把 c_stage_judgement 的 stage dict 包成 _c 结构供 main。

    同时 mock 一个有原生 agents/ 的临时 plugin 验 Step2 分支识别（两分支均走对·AC4 双判据）。"""
    import tempfile

    step1 = c_stage_judgement(ROOT)  # 本仓无原生 agents/ → usage_step1
    step1_ok = (step1["stage"] == _STAGE_USAGE_STEP1
                and step1["correct_state"] == "exists_and_equals_source")
    with tempfile.TemporaryDirectory(prefix="qiyi_aicoder_env_w19s2_stage_") as td:
        native_pkg = Path(td) / "plugin_native"
        (native_pkg / "agents").mkdir(parents=True)  # mock 有原生 agents/
        step2 = c_stage_judgement(native_pkg)
    step2_ok = (step2["stage"] == _STAGE_NATIVE_STEP2
                and step2["correct_state"] == "absent")
    return _c("stage_judgement", step1_ok and step2_ok,
              f"no_native_to_step1={step1_ok} has_native_to_step2={step2_ok}")


def c_schema_single_source():
    """W24-S1（D1/D3）：contract design_point 字段「单一正本」一致性 —— 与
    tests/W24-S1/test_schema_single_source.py::test_schema_single_source 同语义内联进常驻回归集。

    ⚠️ 不 subprocess 跑 tests/ 下文件（W17-S3 铁律：selftest 零 tests/ 路径依赖·tests/ 已移出
    成品边界·发布包不含 tests/）。改为纯文本结构断言（同 c_v2_surface/c_pack 风格·零副作用·
    自包含随发布包可跑）。任一漂移即此项 fail —— 把 W22/W23 契约断裂复盘钉成命门：
      planner 措辞分叉（token 字段名复活）/ 正本字段集偏离 / 门禁 check_a 消费字段缺失。"""
    planner = _read(ROOT / "templates" / "agents" / "qiyi-planner.md")
    tmpl = _read(ROOT / "templates" / "pack" / "contract.tmpl.yaml")
    gate = _read(ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py")
    # 黑名单：planner 不得有 token 作 design_point 字段名（各字段名形式·逐项独立）。
    no_token_field = ("design_points(token)" not in planner
                      and "(token)" not in planner
                      and "token:" not in planner)
    # 白名单：planner 含正本必填字段 id/grep + 显式禁用声明。
    planner_whitelist = ("design_points(id + grep + 可选 file)" in planner
                         and "禁用 token" in planner)
    # 正本字段集：contract.tmpl.yaml 声明 id + grep。
    tmpl_fields = ("id:" in tmpl and "grep:" in tmpl)
    # 正本字段集 == 门禁 check_a 消费字段（id/grep/file/story 均在 gate 出现·逐项）。
    gate_fields = all(f'"{f}"' in gate for f in ("id", "grep", "file", "story"))
    ok = no_token_field and planner_whitelist and tmpl_fields and gate_fields
    return _c("schema_single_source", ok,
              f"no_token_field={no_token_field} planner_whitelist={planner_whitelist} "
              f"tmpl_fields={tmpl_fields} gate_fields={gate_fields}")


def c_verdict_severity_single_source():
    """W24-S2（D2/D7/D6）：reviewer verdict / severity 词表「单一正本」+ check_d 动态阈值
    一致性 —— 与 tests/W24-S1/test_schema_single_source.py（test_verdict_vocab_single_source /
    test_severity_vocab_single_source）+ tests/W24-S2/test_check_d_dynamic_threshold.py 同语义
    内联进常驻回归集。

    ⚠️ 不 subprocess 跑 tests/（W17-S3 铁律：selftest 零 tests/ 路径依赖·发布包不含 tests/）。
    纯文本结构断言（同 c_schema_single_source 风格·零副作用）。把 W23 verdict 假 fail 复盘钉成命门：
      - 门禁 VALID_VERDICTS == 正本（approved / changes_requested·无 approved_with_findings）；
      - 三路 reviewer 模板各声明 verdict 词表 + severity 正本 critical/high/medium/low + 归一线；
      - orchestrator triage 含覆写 verdict 最终值措辞（D5=B 权责链）；
      - 门禁 check_d 含动态阈值（启用路数）+ skip 路（skipped）不计分母标识（D6）。"""
    reviewer_mds = [ROOT / "templates" / "agents" / f"qiyi-reviewer-{r}.md"
                    for r in ("codereview", "adversarial", "edgecase")]
    orchestrator = _read(ROOT / "templates" / "agents" / "qiyi-orchestrator.md")
    gate = _read(ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py")
    verdict_vocab = ("approved", "changes_requested")
    severity_vocab = ("critical", "high", "medium", "low")

    # 门禁 VALID_VERDICTS 定义行 == 正本（逐 verdict 命中 + 词表外 approved_with_findings 绝迹）。
    gate_verdicts = []
    for line in gate.splitlines():
        if "VALID_VERDICTS" in line and "=" in line and "(" in line:
            gate_verdicts = [v for v in verdict_vocab if f'"{v}"' in line]
            break
    gate_vocab_ok = (set(gate_verdicts) == set(verdict_vocab)
                     and "approved_with_findings" not in gate)
    # 门禁仍含 verdict/status 别名读取（DP9 显式覆盖点·向后兼容）。
    gate_alias_ok = ('data.get("verdict")' in gate and 'data.get("status")' in gate)

    # 三路 reviewer 模板：各声明 verdict 词表 + severity 正本 + 归一线 + skip 落盘 + 无词表外 verdict。
    reviewers_ok = True
    for md in reviewer_mds:
        text = _read(md)
        ok = (all(v in text for v in verdict_vocab)
              and all(s in text for s in severity_vocab)
              and "critical / high / medium / low" in text          # severity 正本显式声明（DP4 锚）
              and "changes_requested" in text                        # 归一线目标 verdict
              and '"decision":"skipped"' in text                     # skip 落盘（DP5 锚）
              and "approved_with_findings" not in text)              # 词表外 verdict 绝迹
        reviewers_ok = reviewers_ok and ok

    # orchestrator triage 覆写权责链（DP6·D5=B）。
    orch_ok = ("覆写" in orchestrator and "verdict" in orchestrator and "最终值" in orchestrator)

    # 门禁 check_d 动态阈值 + skip 不计分母（D6·DP7/DP8）。
    gate_dyn_ok = ("启用路数" in gate and "enabled_paths" in gate and "skipped" in gate)

    ok = (gate_vocab_ok and gate_alias_ok and reviewers_ok and orch_ok and gate_dyn_ok)
    return _c("verdict_severity_single_source", ok,
              f"gate_vocab={gate_vocab_ok} gate_alias={gate_alias_ok} "
              f"reviewers={reviewers_ok} orch_triage={orch_ok} gate_dynamic={gate_dyn_ok}")


def c_rename_anchor_delivered_state():
    """W24-S3（D4/D8）：改名/删除类 Story 锚指交付态新名 + 改名类自检校验命名一致（不验存在）
    —— 与 tests/W24-S3/test_rename_anchor_naming.py 同语义内联进常驻回归集。

    ⚠️ 不 subprocess 跑 tests/（W17-S3 铁律：selftest 零 tests/ 路径依赖·发布包不含 tests/）。
    纯文本结构断言（同 c_schema_single_source 风格·零副作用）。把 W23 改名锚假 fail 复盘钉成命门：
      - planner file 纪律段含第 5 条「改名/删除类锚指交付态存在物（新名）」+ 禁旧名 + W23 file_missing 理由；
      - 改名类左移自检改写「校验锚名 == 交付态新名」（不验文件存在·解鸡生蛋）；
      - 文件存在性真验证由 Evaluator 阶段 check_a 兜底措辞。"""
    planner = _read(ROOT / "templates" / "agents" / "qiyi-planner.md")
    # 截「file 字段纪律」段（标题到下一 # 一级标题）。
    lines = planner.splitlines()
    start = next((i for i, ln in enumerate(lines)
                  if ln.startswith("# ") and "file 字段纪律" in ln), None)
    if start is None:
        return _c("rename_anchor_delivered_state", False, "no file_discipline section")
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("# ")), len(lines))
    section = "\n".join(lines[start:end])
    # DP1：第 5 条锚 + 禁旧名 + W23 理由 + 5 条指令引子（消除「4 条」自相矛盾）。
    dp1_ok = ("改名/删除类锚指交付态存在物（新名）" in section
              and "5." in section and "旧名" in section and "file_missing" in section
              and "5 条指令" in section and "4 条指令" not in section)
    # DP2：改名类自检「校验锚名 == 交付态新名」+ 不验文件存在 + Evaluator check_a 兜底。
    dp2_ok = ("校验锚名 == " in section and "交付态新名" in section
              and "不验文件存在" in section
              and "Evaluator" in section and "check_a" in section and "兜底" in section)
    ok = dp1_ok and dp2_ok
    return _c("rename_anchor_delivered_state", ok, f"dp1={dp1_ok} dp2={dp2_ok}")


def c_planner_double_layer_gate():
    """W24-S4（需求1·D10=C/D11=A/D12=A）：Planner 产出双层评估关 —— 机制层
    qiyi-planner-check.py（6 项静态校验）+ 语义层 qiyi-planner-reviewer.md（5 维度评·不自动 BLOCK）
    + orchestrator 接线 —— 与 tests/W24-S4/test_planner_check.py + tests/W24-S4/test_planner_reviewer_agent.py
    同语义内联进常驻回归集。

    ⚠️ 不 subprocess 跑 tests/（W17-S3 铁律：selftest 零 tests/ 路径依赖·发布包不含 tests/）。
    纯文本结构断言（同 c_schema_single_source 风格·零副作用）。把双层评估关钉成命门：
      - 机制层脚本含入口 check_planner_output + GENERIC 泛词黑名单 + 复用 parse_design_points +
        exit 三态（0 pass / 1 BLOCK / 2 输入错误）；
      - 语义层 agent frontmatter name + 5 维度 + 4 档评分 + 前置机制层 pass 才 dispatch + 不自动 BLOCK；
      - orchestrator 接线 qiyi-planner-check → qiyi-planner-reviewer → triage → 写 planner-done.ini
        （顺序·W27-S5 去点改名）。"""
    pc = _read(ROOT / "templates" / "ship-gate" / "qiyi-planner-check.py")
    rv = _read(ROOT / "templates" / "agents" / "qiyi-planner-reviewer.md")
    orch = _read(ROOT / "templates" / "agents" / "qiyi-orchestrator.md")

    # 机制层：入口 + 泛词黑名单 + 复用单一正本 parser + exit 三态。
    mech_ok = ("def check_planner_output" in pc
               and "GENERIC" in pc
               and "parse_design_points" in pc          # 复用 qiyi-ship-gate 单一正本
               and "return 0" in pc and "return 1" in pc and "return 2" in pc)

    # 语义层：frontmatter + 5 维度 + 4 档评分 + 前置 + 不自动 BLOCK + 零污染。
    five_dims = all(d in rv for d in ("拆分粒度", "AC 可测性", "依赖顺序", "RFC 一致性", "漏 Story"))
    four_grades = all(g in rv for g in ("✅", "⚠️", "🟡", "🔴"))
    sem_ok = ("name: qiyi-planner-reviewer" in rv
              and "tools: Read, Write" in rv
              and "5 维度语义评" in rv
              and five_dims and four_grades
              and "pass 才 dispatch" in rv
              and "不自动 BLOCK" in rv
              and "不改 Planner 产出" in rv)

    # orchestrator 接线：机制 → 语义 → triage → 写 planner-done.ini（顺序在 planner-done.ini 前·
    # W27-S5 去点改名后消费新名）。
    wire_ok = ("qiyi-planner-check" in orch
               and "qiyi-planner-reviewer" in orch
               and "planner-done.ini" in orch
               and "BLOCK" in orch and "重产" in orch
               and orch.index("qiyi-planner-check") < orch.index("planner-done.ini"))

    ok = mech_ok and sem_ok and wire_ok
    return _c("planner_double_layer_gate", ok,
              f"mech={mech_ok} sem={sem_ok} wire={wire_ok}")


def _c(name, ok, detail):
    return {"name": name, "pass": bool(ok), "detail": detail}


def main() -> int:
    checks = [c_skillmd(), c_seven_agents(), c_generator_tdd(),
              c_pack(), c_shipgate(), c_env_check(),
              c_auto_heal_closure(), c_v2_surface(),
              # W19-S2（§4.2/§4.1）：三类漂移收敛指纹校验 + 阶段判定（默认态 tmp 隔离·host 零接触）
              c_three_drift_types_converge(), _c_stage_judgement_default(),
              # W20-S3 AC4（§4.3/§4.6.1·决策 #11）：plugin 根 agents/ + 保留 templates/agents/ 双位置指纹
              c_dual_location_fingerprint(),
              # W24-S1（D1/D3）：contract design_point 字段单一正本一致性（planner 措辞 == 正本 == 门禁·漂移即红）
              c_schema_single_source(),
              # W24-S2（D2/D7/D6）：reviewer verdict/severity 词表单一正本 + check_d 动态阈值（漂移即红）
              c_verdict_severity_single_source(),
              # W24-S3（D4/D8）：改名/删除类锚指交付态新名 + 改名类自检校验命名一致（不验存在·漂移即红）
              c_rename_anchor_delivered_state(),
              # W24-S4（需求1·D10/D11/D12）：Planner 产出双层评估关（机制层 6 校验 + 语义层 5 维度 + 接线·漂移即红）
              c_planner_double_layer_gate()]
    all_pass = all(c["pass"] for c in checks)
    print(json.dumps({"checks": checks, "all_pass": all_pass},
                      ensure_ascii=False, indent=2))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())



