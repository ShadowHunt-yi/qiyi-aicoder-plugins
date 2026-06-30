#!/usr/bin/env python3
"""qiyi-aicoder-env 环境检查与修复（RFC §7.1 三项 + §13 分发自包含 + §14 自愈链路）。
检查项：CLAUDE.md / BMAD / prompts_hook。能修自动修，不可修停报 Qiyi 不静默吞。
用法：qiyi_env_check.py [--mode {check,repair,establish,auto-heal}] [--check-only]
                       [--consent-global-ironlaw] [--project-root PATH]
  --mode check     §8 选项2 检查环境：只检不改（== --check-only 向后兼容别名）
  --mode repair    §8 选项3 修复环境：按检查结果补缺/修坏（默认，不带任何模式参数时）
  --mode establish §8 选项1 建立环境：幂等装齐（缺则装=建立，与 repair 同一 W1 能力）
  --mode auto-heal §14 自愈链路（W10/T2=B）：等价 check + 缺则装（幂等；全环境产物
                   都自愈：CLAUDE.md §3 + MANAGED agent 全集 + ship-gate + pack
                   通用规则/项目模板；全局铁律段仍守 §13 T1=B consent 闸不绕过）。
exit 0 = 全 ok / 1 = 有缺需关注。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent

# W4：装/修 agent 后须重启 Claude Code 方可识别新 agent（RFC §7.1）。
# 单一文案常量，三处落点（SKILL.md / 检查输出 repair_action / 修复完成
# detail + 顶层 restart_hint）复用，杜绝多处文案漂移。
RESTART_NOTICE = "装/修 agent 后须重启 Claude Code 方可识别新 agent"

# CHORE-1（CONVERGE-CS1 移植）：开发仓自指识别 exempt 文字常量（RFC §2.4 推荐 a ·
# 治根 2026-05-27 23:29 误装 .qiyi/pack/ 事故的脚本根因）。仅 pack item 在
# is_self_repo()=True 时用此 status 枚举（向后兼容 append · 不破历史枚举 ok/missing/broken）。
SELF_REPO_EXEMPT_MSG = "self-repo exempt"

# W21-S1（D-E · RFC v0.7 §3.3）：开发仓明牌哨兵暗号（is_self_repo 判据 #3 校验目标）。
# 明牌文件 DEV-REPO-MARKER.md frontmatter 首块须含本行；光有同名空壳 / 伪牌对不上即不认。
MARKER_DEV_REPO_TOKEN = "marker: qiyi-aicoder-env-self-repo"


def is_self_repo(root: Path) -> bool:
    """W21-S1（D-E · RFC v0.7 §3.3 · 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb · 评审通过 2026-06-05）：
    qiyi-aicoder-env 开发仓自指识别（明牌哨兵三判据 AND）。

    判 self-repo 的充要条件（任一为假即 False）：
      #1 项目根目录名 == "qiyi-aicoder-env"（或符号链接终点 basename == "qiyi-aicoder-env"）
      #2 项目根存在 DEV-REPO-MARKER.md 明牌文件
      #3 该文件 frontmatter 首块含暗号 marker: qiyi-aicoder-env-self-repo（只校 frontmatter·
         不解析正文——正文可自由编辑、引用暗号也不误判）

    W21-S1 关键变化（RFC v0.7 §3.3 方案 B「挂明牌」）：
      判据 #2/#3 由旧「认两样会搬家的家具」（templates/agents/qiyi-generator.md +
      templates/pack/）改为「认一块永不搬家的明牌 + 对暗号」。
      治根：旧家具 5/28 搬进 skills/qiyi-aicoder-env/templates/、开发仓根原位成空壳 →
      旧判据 #2/#3 永久 False → is_self_repo 永远把开发仓误判成业务项目 → auto-heal
      误删开发机 10 个全局 qiyi-* agent。明牌专设、随仓走（进 git）、不进发布白名单，
      永不搬家也永不被业务项目误认（业务项目 /plugin install 不带这块牌）。

    返回 True 时，pack auto-heal 路径加 guard skip（不装 .qiyi/pack/）；
    其他 check 项（CLAUDE.md / BMAD / prompts_hook 等）一律正常跑（D2 a 核心契约：只跳 pack）。

    跨平台：Path API 不写 "/" 字面拼接；symlink 解析用 resolve()。
    """
    root = Path(root)

    # 判据 #1：basename 或 symlink 终点 basename == qiyi-aicoder-env
    name_ok = (root.name == "qiyi-aicoder-env")
    if not name_ok:
        # symlink 终点 basename 子句
        try:
            resolved_name = root.resolve().name
            name_ok = (resolved_name == "qiyi-aicoder-env")
        except OSError:
            name_ok = False
    if not name_ok:
        return False

    # 判据 #2 (W21-S1)：明牌文件 DEV-REPO-MARKER.md 存在
    # （取代旧 templates/agents/qiyi-generator.md 家具指纹 · 业务项目无此牌）
    marker_file = root / "DEV-REPO-MARKER.md"
    if not marker_file.is_file():
        return False

    # 判据 #3 (W21-S1·round2 Reviewer 健壮化)：明牌 frontmatter 首块含暗号 MARKER_DEV_REPO_TOKEN。
    # round2 治三脆弱点（路2 ADV-1/ADV-2 + Evaluator INFO-1）：
    #   ADV-1 BOM → read_text(utf-8-sig) 剥 BOM（Windows 编辑器存 BOM·否则 startswith 失败误判
    #               业务项目 → 删全局 agent = 5/28 雷复发路径）；
    #   ADV-2 行锚定 → frontmatter 边界用独占 "---" 行（非 find 子串·防字段值含 --- 提前截断）；
    #   INFO-1 暗号精确 → 逐行 strip 精确 ==（非子串 in·防 "# marker: ..." 注释前缀误认 True）。
    try:
        marker_text = marker_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return False
    lines = marker_text.splitlines()
    # frontmatter 必须是文件首块：跳过前导空白行后·首个非空行须是独占 "---"
    start = None
    for i, ln in enumerate(lines):
        if ln.strip() == "":
            continue
        if ln.strip() == "---":
            start = i
        break
    if start is None:
        return False
    # 起点后到下一个独占 "---" 行（闭合）之间·逐行精确匹配暗号
    found_marker = False
    closed = False
    for ln in lines[start + 1:]:
        if ln.strip() == "---":
            closed = True
            break
        if ln.strip() == MARKER_DEV_REPO_TOKEN:
            found_marker = True
    if not (closed and found_marker):
        return False

    return True


def _home() -> Path:
    """运行时解析 HOME（不在 import 期冻结）。
    使 monkeypatch HOME/Path.home() 能真实改写默认全局路径行为，
    生产默认即真实 ~/.claude（RFC §4.1：agent 必须装全局，cwd/worktree 无关）。"""
    return Path(os.environ.get("HOME") or os.path.expanduser("~"))


def _global_claude_md() -> Path:
    return _home() / ".claude" / "CLAUDE.md"


def _ship_gate() -> Path:
    return _global_scripts_dir() / "qiyi-ship-gate.py"


def _global_scripts_dir() -> Path:
    """全局脚本目录 ~/.claude/scripts/ 单一解析点（走 _home()·monkeypatch 可隔离）。

    W27-S4：原经 _rfc_quality_check_target().parent 间接解析（W12 脚本落位的父目录）——
    W12 族整删后该 helper 退役，scripts 目录解析收敛到本函数（语义直白·与
    _global_agents_dir 对称）。消费方：ship-gate 落位 / 脚本类漂移扫描 / scripts orphan 清理。
    """
    return _home() / ".claude" / "scripts"


def _global_agents_dir() -> Path:
    """RFC §4.1：自建 qiyi-* agent 唯一安装/检查目标 = 全局 ~/.claude/agents/。
    check 与 repair **共用此单一解析点**（消除『检查读 A 修复写 B → 修了还报缺』根因）。
    QIYI_AGENTS_TARGET 注入时 check 与 repair 一并改向同一隔离目录（测试/CI 隔离用，
    保证『检查目标 == 修复目标』在注入态仍恒等）。"""
    env_t = os.environ.get("QIYI_AGENTS_TARGET")
    if env_t:
        return Path(env_t)
    return _home() / ".claude" / "agents"


AGENT_NAMES = [
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
]

# P2B-S3（B 升级覆盖 · RFC v0.4 §1.3 · D-B1 方案 1 版本号比对 · Qiyi 2026-06-01 评审通过）：
#   现状 check_prompts_hook 只判 .exists() 不比版本 → 老版本永驻（升级缺口·治
#   generator 17-fail「手动 cp 才到货」根因）。B 改为模板版本号比对——落位文件
#   version < plugin 内模板 version → 触发覆盖；落位 == 模板 → 跳过（幂等）。
#
# version 标记格式（contract.yaml api_schemas.template_version_marker · 权威）：
#   - agent md：frontmatter 加 version: 字段（如 version: 1.2.0），name/tools/model 同级
#   - script py：脚本头部加 # version: 注释（如 # version: 1.2.0）
#
# D-B1 方案 1（版本号比对·非字节 hash）：用 version 标记比对——用户自定义改了
#   内容但 version 不变时不误覆盖（版本号语义最准）；落位 version == 模板 → 跳过
#   保护用户手改（与 repair_prompts_hook 已存在非空跳过纪律叠加，version 落后才覆盖）。
#
# JP3（核心张力 · 已报告 Qiyi · 治根方案）：落位**无 version 标记** → 视为 0.0.0（最旧）
#   → 触发覆盖。理由：历史落位全部无 version（旧版指纹），「无标记不动」会让 B 升级
#   覆盖完全失效（存量旧版永驻）；用户自定义保护由「version 相等即跳过」承担，不矛盾。
#
# NFR16 stdlib-only：SemVer 仅用 re + tuple(int) 解析，不引第三方 SemVer 库。
_VERSION_RE = re.compile(
    r"^\s*(?:#\s*)?version:\s*v?(\d+)\.(\d+)\.(\d+)\s*$", re.MULTILINE)
# JP3：无 version 标记 → 视为最旧（0,0,0）→ 比模板任意正版本都旧 → 触发覆盖。
_NO_VERSION_SENTINEL = (0, 0, 0)


def _parse_template_version(text: str):
    """解析 agent md frontmatter version: 或脚本头 # version: → (major, minor, patch) 元组。

    匹配两种标记（contract.template_version_marker）：
      - agent md   ：`version: 1.2.0`（frontmatter 行，行首可有空白）
      - script py  ：`# version: 1.2.0`（注释行）
    兼容可选 v 前缀（version: v1.2.0）。仅取首个命中（frontmatter/头部唯一标记）。

    返回 (X, Y, Z) 三元组；无标记/格式非法 → None（调用方据 None 走 JP3
    _NO_VERSION_SENTINEL 视为最旧）。NFR16 stdlib-only（re + int）。
    """
    if not text:
        return None
    m = _VERSION_RE.search(text)
    if not m:
        return None
    try:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except (ValueError, TypeError):
        return None


def _template_version_of(path: Path):
    """读文件并解析 version 标记 → (X,Y,Z) 或 None（文件不存在/不可读 → None）。"""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    return _parse_template_version(text)


def _landed_version_outdated(landed_path: Path, template_path: Path) -> bool:
    """P2B-S3 升级覆盖判定：落位文件 version 是否落后于 plugin 内模板 version。

    比对语义（contract.compare_semantics · JP2 SemVer 三段数值比较）：
      - 落位 version < 模板 version → True（需覆盖·升级一定覆盖新版）
      - 落位 version == 模板 version → False（跳过·幂等不重复写）
      - 落位 version > 模板 version → False（绝不降级·保护用户手装更新版）
    JP3：落位/模板**无 version 标记** → 视为 _NO_VERSION_SENTINEL=(0,0,0)：
      - 落位无标记（旧版指纹）+ 模板有正版本 → (0,0,0) < 模板 → True（覆盖治根）
      - 模板无标记（理论不该发生·plugin 模板已批量加 version）→ 退化为相等比较，
        保守不覆盖（避免拿 (0,0,0) 误判落位有版本号的为"更新"乱覆盖）。
    """
    tv = _template_version_of(template_path)
    if tv is None:
        # 模板侧无 version（异常态）：无升级基准 → 保守不判落后（不覆盖）。
        return False
    lv = _template_version_of(landed_path)
    if lv is None:
        lv = _NO_VERSION_SENTINEL  # JP3：落位无标记视为最旧
    return lv < tv


# ═════════════════════════════════════════════════════════════════════════════
# W19-S1 核心收敛引擎（SHA-256 内容指纹收敛 + is_self_repo 阶段判定 + 遮蔽清理）
#   锚 飞书 RFC v0.12《使用态漂移收敛》Step 1
#     https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
#     §4.1 自愈分流 + §4.2 内容指纹判定 + §4.3 权威源定位 + §4.5 开发态/使用态语义。
#
# 【2026-06-02 拍板 · RFC §4.2 v0.13】SHA-256 内容指纹**替换** P2B-S3 版本号比对：
#   check_prompts_hook / repair_prompts_hook 废 _landed_version_outdated 改 _content_drifted
#   （SHA-256 判定）。理由：SHA-256 语义覆盖且强于版本号比对——后者漏「version 没变但内容被
#   改」「version 高但内容错」两类（AC13 专验前者）；且通用覆盖 pack / CLAUDE.md §3 段。
#   开发态 dogfood 由 §4.1 is_self_repo 豁免保护（收敛从不写 templates 源）。
#
# 幂等语义（§4.2）：从「存在即跳过」升级为「收敛到使用态==源」（类比 rsync/git status：
#   不问在不在，问和源一不一样）。已一致（SHA-256 相等）→ no-op 不写盘。
# ═════════════════════════════════════════════════════════════════════════════


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """原子写字节（mkstemp 唯一 tmp + os.replace·进程中断/磁盘满不留半截损坏）。

    round2 簇E（round1 路2 med）：收敛写入点统一原子写，复用 _write_global_identity 已有
      模式（消 EC-01 非原子）。唯一 tmp 名避免并发互相覆盖；失败清理 tmp 不残留；
      OSError 上抛由调用方据 fail-safe 处置（_converge_file_to_source 等已 try 兜底）。
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_name, path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _atomic_write_text(path: Path, text: str) -> None:
    """原子写文本（UTF-8 字节·复用 _atomic_write_bytes·round2 簇E）。"""
    _atomic_write_bytes(path, text.encode("utf-8"))


def _sha256_of(path: Path) -> "str | None":
    """§4.2 SHA-256 内容指纹：算文件字节摘要的十六进制串。

    文件不存在 / 不可读（OSError）→ None（调用方据 None 判「缺/源解析异常」走对应分支：
    缺件→装入；源异常→fail-safe 不覆盖）。stdlib-only（hashlib·NFR16 沿用）。
    跨平台：read_bytes() 按字节摘要，不受换行符 / 编码解码差异影响。
    """
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _content_drifted(landed_path: Path, src_path: Path) -> bool:
    """§4.2 内容指纹漂移判定（**替换** _landed_version_outdated 版本号比对）。

    使用态文件 SHA-256 != plugin 源文件 SHA-256 → 漂移（True·需收敛覆盖）。
    语义（content_fingerprint_converge.drift_rule）：
      - 源不可读（_sha256_of(src)=None）→ False（fail-safe：源解析异常不判漂移、上层不覆盖）；
      - 落位缺失（_sha256_of(landed)=None）但源在 → True（缺件视为漂移·待装入）；
      - 两者皆在且摘要不等 → True（旧/篡改→覆盖）；摘要相等 → False（no-op 幂等）。

    AC13 核心：version 相同但 body 篡改时，版本号比对判「相等→跳过」漏检，
      SHA-256 摘要不等 → True 被收敛（消除版本号比对漏检缺口）。
    """
    src_digest = _sha256_of(src_path)
    if src_digest is None:
        # 源不可读 → fail-safe：不判漂移（保护 > 修漂移·不拿坏源覆盖好副本）
        return False
    landed_digest = _sha256_of(landed_path)
    if landed_digest is None:
        # 落位缺失但源在 → 缺件漂移（待装入）
        return True
    return landed_digest != src_digest


def _src_file_is_empty(src_path: Path) -> bool:
    """W21-S7 收编-A（ADV-3 空源护栏）：源文件是否 0 字节（视同坏源·不可信）。

    缺口（ADV-3）：converge_*_to_project/global 的 dir-level fail-safe 只判 `not src.is_dir()`
      （源目录整体缺）；源目录在但某源文件 0 字节（部分 checkout / 编辑失误 / 落盘截断）→
      _content_drifted 把空源当「可读的不同 hash」→ True → _converge_file_to_source 用空内容
      覆盖好的落位副本（数据丢失·D-C 写全局单点时影响全机）。本谓词在**调用层**给收敛逐文件
      循环加「源 0 字节 → 视同坏源 → 跳过」护栏（与 dir-level fail-safe 同精神·保护 > 修漂移）。

    ⛔ 不动 W19 _content_drifted/_converge_file_to_source 谓词（被 W19/P2B 多处复用·改谓词要全
      调用点 sweep）；护栏只加在 S6 调用层（converge_agents_to_project / converge_common_rules_global）。

    返回 bool：True=源文件 0 字节（坏源·跳过不覆盖）；False=非空（正常·或读不到 size 时保守判
      非空交 _content_drifted/_sha256_of 走既有 fail-safe·不在此重复拦）。
    跨平台：Path.stat().st_size 字节数；OSError（读不到 size）→ False（不在此拦·交既有 fail-safe）。
    """
    try:
        return Path(src_path).stat().st_size == 0
    except OSError:
        return False  # size 读不到 → 不在此拦（交 _sha256_of/_content_drifted 既有 fail-safe）


def _is_usage_mode(project_root: Path) -> bool:
    """§4.1 阶段判定：使用态（is_self_repo=False）才进收敛 / 开发态（True）全面豁免。

    收敛最前置先判 is_self_repo 阶段（§4.1 自愈分流）：
      - 开发态（is_self_repo=True）→ False（豁免收敛·保护 templates 源·走 dogfood 装载）；
      - 使用态（is_self_repo=False·普通业务项目）→ True（进收敛·收敛已发布版到 == 源）。
    """
    return not is_self_repo(Path(project_root))


def converge_source_root() -> Path:
    """§4.3 权威源定位：收敛源 = SKILL_ROOT/templates/（相对脚本自身 __file__）。

    AC10：源相对运行脚本自身位置（SKILL_ROOT = Path(__file__).resolve().parent.parent），
      **不依赖 CLAUDE_PLUGIN_ROOT 环境变量**——plugin 触发则源 = 安装位已发布版，
      跑开发仓脚本则源 = 开发仓开发版（运行哪份脚本就用哪份源，天然对齐）。
    """
    return SKILL_ROOT / "templates"


def _converge_file_to_source(landed_path: Path, src_path: Path) -> bool:
    """单文件收敛到 == 源（SHA-256 内容指纹·三动作之 stale/missing 覆盖装入合并）。

    返回 True = 本次真写盘（旧→覆盖 或 缺→装入）；False = no-op（已一致·SHA-256 相等不写盘·幂等）。
    fail-safe：源不可读（_content_drifted 内 src_digest=None）→ 不写（保护 > 修漂移）。
    跨平台：write_bytes 按字节落盘（与 _sha256_of 字节摘要同口径·收敛后 SHA-256 必 == 源）。
    """
    if not _content_drifted(landed_path, src_path):
        return False  # 已一致或源不可读 → no-op（幂等 · fail-safe）
    try:
        data = Path(src_path).read_bytes()
    except OSError:
        return False  # 源解析异常 → fail-safe 不覆盖
    # round2 簇E：原子写（mkstemp+os.replace·进程中断/磁盘满不留半截损坏·替裸 write_bytes）
    _atomic_write_bytes(Path(landed_path), data)
    return True


def converge_agents(agents_target: Path = None, src_agents: Path = None) -> dict:
    """§4.2/§4.1 qiyi-* agent 内容指纹收敛（三动作：旧→覆盖 / 缺→装入 / 多→清理遮蔽）。

    ⚠️ Step2 预留引擎（round2 簇D 标注·消死代码歧义）：run_repair 主路径**当前不调本函数**——
      agent 收敛走 repair_prompts_hook（内嵌 _content_drifted SHA-256 + _cleanup_orphan_agents），
      本引擎待 Step2（agent 迁 plugin 原生 agents/）收编为统一主路径。当前由 converge_environment
      + 叶子测试（AC1-AC6）驱动。⛔ 改 agent 收敛逻辑须同步 repair_prompts_hook（双实现暂存）。

    收敛对象 = 全局 ~/.claude/agents/ 下 7 个 AGENT_NAMES（agents_target 可注入隔离）。
    源 = converge_source_root()/agents/（src_agents 可注入隔离·测试 fake 源）。

    三动作（content_fingerprint_converge.converge_actions）：
      - stale  ：使用态内容篡改 / 旧版漂移（SHA-256 != 源）→ 覆盖为源；
      - missing：使用态文件不存在 → 装入源；
      - orphan ：使用态有本 skill 历史废弃 agent（denylist 内·如 qiyi-agent-watchdog）→
                 清理删除（解遮蔽·round2 簇B 闭合删除·不误删未知 qiyi-*）。

    fail-safe（§4.5）：源目录不存在 / 源文件全不可读 → 不执行任何覆盖（保护 > 修漂移·
      failsafe=True 回执），使用态副本字节级不变（不拿坏源覆盖好副本）。

    回执 dict：item / repaired(旧→覆盖+缺→装入路径) / cleaned(orphan 清理路径) /
      failsafe(bool) / status。orphan 清理只在源可解析时执行（源异常时不删·避免误清）。
    """
    target = Path(agents_target) if agents_target is not None else _global_agents_dir()
    src = Path(src_agents) if src_agents is not None else (converge_source_root() / "agents")

    # fail-safe：源目录不可解析 → 不覆盖、不清理（保护 > 修漂移）。
    if not src.is_dir():
        r = _item("prompts_hook", "failsafe",
                  f"agent 收敛源目录不可解析 {src}（fail-safe：保护 > 修漂移·不覆盖）",
                  "模板源解析异常，收敛跳过（使用态副本保持不变）", False)
        r["repaired"] = []
        r["cleaned"] = []
        r["failsafe"] = True
        return r

    target.mkdir(parents=True, exist_ok=True)
    repaired = []
    # stale + missing：逐 agent 收敛到 == 源（SHA-256 指纹）
    for n in AGENT_NAMES:
        src_path = src / f"{n}.md"
        # 单 agent 源缺失 → 跳过该项（不误删落位·部分源缺不阻其余收敛）
        if not src_path.is_file():
            continue
        if _converge_file_to_source(target / f"{n}.md", src_path):
            repaired.append(str(target / f"{n}.md"))

    # orphan 清理（多→清理遮蔽·round2 簇B 闭合删除）：只删 denylist 内本 skill 历史废弃
    # agent（如 qiyi-agent-watchdog）；未知 qiyi-*（别 skill/用户自有）一律保留不误删。
    cleaned = _cleanup_orphan_agents(target)

    detail = (f"agent 收敛 → {target}（覆盖/装入 {len(repaired)} · 清理遮蔽 {len(cleaned)}）；"
              f"{RESTART_NOTICE}")
    r = _item("prompts_hook", "ok", detail,
              f"已收敛 agent 到 == 源（{len(repaired)} 覆盖/装入 + {len(cleaned)} 清理）；"
              f"{RESTART_NOTICE}", True)
    r["repaired"] = repaired
    r["cleaned"] = cleaned
    r["failsafe"] = False
    return r


# orphan 清理废弃名单（§4.1 多→清理·闭合删除 denylist·round2 簇B 治根）。
# round2 簇B（round1 路2 HIGH 真自伤）：清理范围从「开放删除」（删所有非 AGENT_NAMES
#   源清单的 qiyi-*）收窄为「闭合删除 denylist」（只删本 skill 历史分发过、现已废弃的 agent）。
# 病根：`qiyi-` 前缀是 Qiyi 全生态共享命名空间（qiyi-private-suite / 其他 qiyi- skill /
#   用户自有 qiyi- agent / qiyi-orchestrator），全局 ~/.claude/agents/ 是所有 skill 共享目录；
#   开放删除把别 skill 的合法 agent 当 orphan 静默 unlink（round1 抓 qiyi-orchestrator 被
#   auto-heal 删 = 真 prod 自伤·正是 W19 漂移治理反制造数据丢失）。
# 增量维护：本 skill 将来废弃某 agent（重命名 / 删除）时，把旧名加入本 denylist。
# 受管现役（AGENT_NAMES 7 核心 + MANAGED extra）天然不在 denylist → 自动保留（无需白名单）。
_CONVERGE_ORPHAN_DENYLIST = frozenset({
    "qiyi-agent-watchdog",     # v2.5.0(W11) 引入 · v3.2.0(P2-a) 删死链链路废弃
    "qiyi-reviewer",       # W12 D 层 RFC 语义评 agent · W27-S4 整族删（11 个 W 零真实使用·
    #                           被「Qiyi 评论循环+qiyi-feishu-comment」替代）·存量残留 auto-heal 清
    "qiyi-reviewer",   # W12 B 层风险评估 agent · W27-S4 整族删（同上·B 层零 dispatch）
})


# W21-FINISH-S6（scripts 类废弃残留·对称扩 agent orphan 到 ~/.claude/scripts/ ·
#   RFC §3.2 废弃残留 2·dogfood gap 闭环）：agent orphan 三件套只清 ~/.claude/agents/ 的
#   {name}.md；废弃**脚本**（qiyi-agent-watchdog.py / qiyi-planner-gate.py·源 templates/scripts/
#   已无·全仓 find 空·确认废弃）W21 清不掉。本常量是 scripts 类的闭合废弃名单（全文件名带 .py）。
# ⚠️ 防泛删铁律（与 _CONVERGE_ORPHAN_DENYLIST 同精神）：~/.claude/scripts/ 是**所有 skill /
#   用户自建脚本共享目录**——只删本名单内本 skill 历史分发过、现已废弃的脚本；denylist 外一律保留
#   （qiyi-version-check.py 开发仓自用·别 skill / 用户自建 qiyi-*.py
#   全保留·绝不泛删 qiyi-*.py）。增量维护：本 skill 将来废弃某分发脚本时把其全文件名加入本名单。
_SCRIPT_ORPHAN_DENYLIST = frozenset({
    "qiyi-agent-watchdog.py",      # v2.5.0(W11) 引入 · v3.2.0(P2-a) 删死链链路废弃·源已无
    "qiyi-planner-gate.py",        # 源最后见 v2.0.0(80ce4fc)·之后删·现源零引用·废弃
    "qiyi-planner-check.py",   # W12 A 层 RFC 确定性校验脚本 · W27-S4 整族删（源已删·
    #                               零真实使用）·全局 ~/.claude/scripts/ 存量副本 auto-heal 清
})


# ════════════════════════════════════════════════════════════════════════
# W20-S2（§4.1 stage_split_step2 + §4.4③ + C3 约束 1·RFC v0.13 Step2）：
#   agent 迁 plugin 原生 agents/ 后的生产收敛治根——plugin-native 阶段检测分流
#   + Step2 删 ~/.claude/agents/ 残留解遮蔽 + 精确 10 名单（非泛删 qiyi-*）+ fail-closed。
# ════════════════════════════════════════════════════════════════════════

# §4.1 自愈分流四态常量（stage_split_step2 三态 + fail-closed 哨兵·镜像
#   contract.api_schemas.qiyi_env_check_cli.stage_split_step2 + fail_closed）。
#   字符串值仅作回执可观测标签（调用方读 rep["stage"]）；四态互不相等（AC8 断言）。
STAGE_DEV = "dev"                     # is_self_repo=True → 全面豁免收敛（走 dogfood·§4.1 先判开发态）
# W26-S1（DR13=A·RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.10）：STEP1/STEP2 命名隐晦（看不出新旧/
#   迁移方向）→ 改名 STAGE_USAGE_OLD / STAGE_USAGE_NEW（语义直白：使用态-旧 plugin 无原生 / 使用态-新
#   plugin 有原生删残留）。字符串**值保持不变**（"usage_step1"/"native_step2"）——保护磁盘上已序列化
#   stage 值 + 历史测试断言 rep["stage"]=="usage_step1"（W19/W20/W21-FINISH 几十处）·名改值不改。
STAGE_USAGE_OLD = "usage_step1"       # 使用态-旧：plugin 无原生 agents/ → Step1 copy 模式（DR12 退役此中间态·保 fail-safe）
STAGE_USAGE_NEW = "native_step2"      # 使用态-新：plugin 有原生 agents/ → 删残留解遮蔽（DR12 业务仓目标态·统一走此）
STAGE_UNCERTAIN = "uncertain"         # plugin 路径解析失败 / 阶段不确定 → fail-closed 只报告不动手

# W26-S1（DR13 兼容期双认·W23 同款命名改造）：旧名别名——历史 import（测试 / selftest）
#   引用 STAGE_USAGE_OLD / STAGE_USAGE_NEW 旧常量名不断链（兼容期保留·新落地用新名）。
#   TODO 旧名别名退役版本待定（与 pack 旧名、flag 点前缀旧名同批·N 值 RFC 未定·本次只双认不移除）。
STAGE_USAGE_STEP1 = STAGE_USAGE_OLD   # 旧名别名（DR13 兼容期·= STAGE_USAGE_OLD）
STAGE_NATIVE_STEP2 = STAGE_USAGE_NEW  # 旧名别名（DR13 兼容期·= STAGE_USAGE_NEW）

# W26-S1（DP8·兼容期双认旧 stage 值映射·正本字典）：把任何「旧名常量名 / 旧 stage 字符串值」
#   归一到当前标准态常量值——本字典即双认**正本**（消费方按 STAGE_NAME_ALIASES.get(stage, stage)
#   直接归一·识别 STEP1/STEP2 旧 stage 值 + 旧名常量名字符串不断链·W23 同款命名改造）。
#   ⚠️ round2 修（medium·根因 E 自指）：原配套 normalize_stage(stage) 包装函数 = .get(s, s) 多余封装·
#     且注释曾称「gate（qiyi-ship-gate.py）经 normalize_stage 识别」——但 gate 无任何 stage 处理逻辑·
#     grep 全仓 normalize_stage 零调用 = 死 helper（W26 正治这类「注释说有人用实际没人用」死代码）。
#     已删 normalize_stage·双认职责全由本字典承担（需归一处直接查字典·未知/已标准态值取 .get 默认透传）。
STAGE_NAME_ALIASES = {
    # 旧 stage 字符串值 → 当前标准态常量值（值本就 == ·此映射作显式双认入口·未来值若变化亦不断链）
    "usage_step1": STAGE_USAGE_OLD,
    "native_step2": STAGE_USAGE_NEW,
    # 旧名常量名字符串（极少数序列化场景按常量名写盘）→ 标准态值
    "STAGE_USAGE_STEP1": STAGE_USAGE_OLD,
    "STAGE_NATIVE_STEP2": STAGE_USAGE_NEW,
}

# C3 约束 1（task W20 特定约束 1①·contract residual_delete_whitelist.basis）：
#   Step2 删残留用「本 skill 管理的精确绝对名单」非泛删 qiyi-* 前缀。
#   = AGENT_NAMES(7 核心) + qiyi-orchestrator
#     + qiyi-planner-reviewer（W27-S2 DP13 补——W24 新增 agent 漏管·SHA 收敛/
#       全局清理/删遮蔽对它全盲·与 5/28 误删事故同型·一行修）。
#   W27-S4：qiyi-reviewer / qiyi-reviewer 整族删除·从受管名单除名（11→9）·
#     旧名收编 _CONVERGE_ORPHAN_DENYLIST（受管=保护 vs denylist=清除 互斥·⛔ 禁双挂）。
#   ⛔ forbidden：禁泛删 qiyi-*（~/.claude/agents/ 是所有 skill 共享目录·泛删误伤别 skill /
#     用户自建 qiyi-foo / qiyi-myown）；spared：未知 qiyi-* / 别 skill / 用户自建一律保留不删。
#   现状 AGENT_NAMES 仅 7（_cleanup_orphan_agents 的 denylist 语义不同·此为 Step2 删残留白名单）。
MANAGED_AGENT_NAMES = tuple(AGENT_NAMES) + (
    "qiyi-orchestrator",
    "qiyi-planner-reviewer",
)


def _plugin_has_native_agents(plugin_root) -> bool:
    """D1：plugin 根 agents/ 含原生 qiyi-*.md 检测（Step2 后形态·plugin 根直挂 agents/qiyi-*.md）。

    判 True 充要：plugin_root/agents/ 是目录 且 至少一个 qiyi-*.md 在其中。
    plugin_root=None / 路径不存在 / agents 非目录 / 无 qiyi-*.md → False（不视为原生）。
    跨平台：Path.glob 不写 "/" 字面拼接；OSError（不可读）按 False 处理（保护）。
    """
    if plugin_root is None:
        return False
    native = Path(plugin_root) / "agents"
    if not native.is_dir():
        return False
    try:
        return any(p.is_file() for p in native.glob("qiyi-*.md"))
    except OSError:
        return False


def _detect_agent_stage(project_root, plugin_root=None) -> str:
    """D1/stage_split_step2 + fail-closed：据 is_self_repo + plugin 原生分流四态。

    §4.1 自愈分流（Step2 行）先判 is_self_repo 阶段，使用态再判 plugin 是否含原生 agents/：
      - 开发态（is_self_repo=True）→ STAGE_DEV（先判开发态·与 plugin 原生无关·全面豁免走 dogfood）；
      - 使用态 + plugin 有原生 agents/ → STAGE_USAGE_NEW（Step2 治根·残留→删除解遮蔽）；
      - 使用态 + plugin 无原生 agents/ → STAGE_USAGE_OLD（Step1 copy 模式·保留现状）；
      - plugin 路径解析失败 / 不确定（plugin_root 给定但不可定位·非 None）→ STAGE_UNCERTAIN
        （fail-closed：解析不到源则只报告不动手·保护 > 修漂移·§8 阶段误判守卫）。

    ⚠️ plugin_root=None 不进 fail-closed（向后兼容·生产 main + W19 既有测试默认不注入 plugin_root）：
      None → 视作「未声明 plugin 原生形态」→ 沿用 Step1 copy 模式（STAGE_USAGE_OLD）。
      只有显式给定 plugin_root 但路径解析失败（既无 agents/ 又非有效 plugin 根）才 fail-closed。

    跨平台：is_self_repo / _plugin_has_native_agents 均走 Path API；无硬编码 HOME（AC8 断言）。
    """
    pr = Path(project_root)
    # §4.1 先判开发态豁免（is_self_repo=True → DEV·与 plugin 原生无关·AC7）
    if is_self_repo(pr):
        return STAGE_DEV
    # 使用态：plugin_root=None → 未声明原生形态 → 沿用 Step1 copy 模式（向后兼容·AC3/AC8）
    if plugin_root is None:
        return STAGE_USAGE_OLD
    pr_plugin = Path(plugin_root)
    # plugin 有原生 agents/ → Step2 治根（AC1/AC2）
    if _plugin_has_native_agents(pr_plugin):
        return STAGE_USAGE_NEW
    # 显式给定 plugin_root 但无原生 agents/：区分「Step1 copy 模式根」vs「路径解析失败」。
    #   - plugin_root 本身是存在的目录（合法 plugin 根·只是尚未迁原生 agents/）→ STAGE_USAGE_OLD（AC3）；
    #   - plugin_root 不存在 / 无法定位（既无 agents/ 又非有效目录）→ STAGE_UNCERTAIN（fail-closed·AC6）。
    if pr_plugin.is_dir():
        return STAGE_USAGE_OLD
    return STAGE_UNCERTAIN


def _delete_residual_managed_agents(agents_target, plugin_root=None) -> list:
    """D2/D3·residual_delete_whitelist：Step2 删 ~/.claude/agents/ 本 skill 管理 agent 残留（解遮蔽）。

    plugin 原生后正确状态 = ~/.claude/agents/qiyi-*.md 不存在（全局副本遮蔽 plugin 级 → 删之解遮蔽）。
    只删 MANAGED_AGENT_NAMES 精确 10 名单（含 qiyi-orchestrator / qiyi-rfc-*·C3 约束 1）；
    ⛔ 非泛删 qiyi-*——未知 qiyi-* / 别 skill（qiyi-foo）/ 用户自建（qiyi-myown）一律保留不删
    （~/.claude/agents/ 是所有 skill 共享目录·泛删=数据丢失自伤·复用 _cleanup_orphan_agents 防误删精神）。

    W20-round2 簇 D（HIGH-2·半迁移误删护栏·逐 agent 配对校验）：加 plugin_root 参数——
      - plugin_root=None（默认·W19 零破坏）→ 删全 MANAGED 名单残留（旧行为·既有
        test_w20_s2_delete_residual_managed_agents_whitelist_precise + selftest 直调不传 → 全删不变）；
      - plugin_root 给定 → **只删「plugin/agents/{name}.md 存在」的 agent 全局残留**（有替身才删）。
        根因：_plugin_has_native_agents 用 any()（plugin 有任一 qiyi-*.md 即判 Step2），半迁移态
        （plugin/agents/ 只迁 5）若无条件删全 MANAGED → **未迁移的 5 个 agent 全局副本消失**（plugin 无原生
        + 全局被删 = agent 全没）。逐 agent 配对：未迁移 agent（plugin 无该原生副本）的全局残留**保留**
        （无替身保留防消失），只删有 plugin 替身的（删后 plugin 级版本仍生效·安全解遮蔽）。
      生产 repair_prompts_hook 调用点传 plugin_root → 半迁移护栏在生产真生效（既有 W20-S2 测试
      mock plugin 含全 MANAGED 原生 → 全部有替身 → 全删不变·零破坏）。

    返回 deleted: list[str]（被删文件路径回执·粒度可观测）。
    跨平台：逐名 unlink；OSError 单条跳过不崩溃；无硬编码 HOME（AC8 断言·走调用方注入的 target）。
    """
    target = Path(agents_target)
    if not target.is_dir():
        return []
    # 簇 D：plugin_root 给定时算「plugin 原生在位」名单（有替身集合·只删有替身者）。
    #   plugin_root=None → native_names=None 哨兵 → 跳过配对校验 = 全删（W19 零破坏旧行为）。
    native_dir = (Path(plugin_root) / "agents") if plugin_root is not None else None
    deleted = []
    for name in MANAGED_AGENT_NAMES:
        p = target / f"{name}.md"
        if not p.exists():
            continue
        # 簇 D 配对校验：plugin_root 给定且该 agent 无 plugin 原生副本 → 保留（无替身防消失）。
        if native_dir is not None and not (native_dir / f"{name}.md").is_file():
            continue
        try:
            p.unlink()
            deleted.append(str(p))
        except OSError:
            continue  # 删除失败单条跳过（权限/竞态），不阻其余删除
    return deleted


def _cleanup_orphan_agents(agents_target: Path) -> list:
    """§4.1 遮蔽清理（多→清理·闭合删除 denylist·round2 簇B 治根）。

    只删 _CONVERGE_ORPHAN_DENYLIST 内本 skill 历史废弃 agent（解遮蔽）；
    未知 qiyi-* agent（别 skill / 用户自有 / qiyi-orchestrator）一律保留·绝不误删
    （消 round1 路2 HIGH 真自伤：开放删除误删全局共享目录里别 skill 的 qiyi- agent）。
    返回 cleaned: list[str]（被删文件路径回执）。
    跨平台：denylist 逐名 unlink；OSError 单条跳过不崩溃。
    """
    target = Path(agents_target)
    if not target.is_dir():
        return []
    cleaned = []
    for name in sorted(_CONVERGE_ORPHAN_DENYLIST):
        p = target / f"{name}.md"
        if not p.exists():
            continue
        try:
            p.unlink()
            cleaned.append(str(p))
        except OSError:
            continue  # 删除失败单条跳过（权限/竞态），不阻其余清理
    return cleaned


def _cleanup_orphan_scripts(scripts_target) -> list:
    """scripts 类遮蔽清理（W21-FINISH-S6·对称扩 _cleanup_orphan_agents 到 ~/.claude/scripts/.py）。

    只删 _SCRIPT_ORPHAN_DENYLIST 内本 skill 历史废弃脚本（全文件名 .py）；
    denylist 外 qiyi-*.py（开发仓自用 qiyi-version-check.py /
    别 skill / 用户自建 qiyi-myown.py）一律保留·绝不误删（~/.claude/scripts/ 是所有 skill /
    用户脚本共享目录·泛删=数据丢失自伤·复用 _cleanup_orphan_agents 防误删精神）。
    与 _cleanup_orphan_agents 差异：denylist 元素即全文件名（带 .py·不拼 {name}.md）。
    返回 cleaned: list[str]（被删文件路径回执·粒度可观测）。
    跨平台：denylist 逐名 unlink；OSError 单条跳过不崩溃。
    """
    target = Path(scripts_target)
    if not target.is_dir():
        return []
    cleaned = []
    for fname in sorted(_SCRIPT_ORPHAN_DENYLIST):
        p = target / fname
        if not p.exists():
            continue
        try:
            p.unlink()
            cleaned.append(str(p))
        except OSError:
            continue  # 删除失败单条跳过（权限/竞态），不阻其余清理
    return cleaned


# ════════════════════════════════════════════════════════════════════════
# W21-S2（check 四病症扫描·只读诊断 · RFC v0.7 §1.6 四病症表 + §1.2 检测范围 +
#   §3.2 体检发现·飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 评审通过 2026-06-05）：
#   逐类产物查**项目级**（项目内 .claude/agents、.qiyi）+ **全局级**（~/.claude）两处，
#   对照基线诊断四病症（**只读不改**·处置归 W21-S3 repair）：
#     - 漂移（drift）     ：副本 SHA-256 != 源（复用 W19 _content_drifted 谓词）
#     - 废弃残留（orphan）：源已无、旧副本还赖着（按 denylist·复用 W19 _CONVERGE_ORPHAN_DENYLIST）
#     - 冗余（redundant）：同一份东西多处都有副本
#     - 堆积（pileup）   ：plugin cache 旧版本 + 残留 worktree（§3.2 实测：10 旧版 + 2 worktree）
#
#   只读铁律（AC6·S2 核心）：5 个 _detect_* + check_four_symptoms 全程零写入——
#     扫描前后产物文件字节级不变（绝不 unlink / write / replace·处置全留给 S3）。
# ════════════════════════════════════════════════════════════════════════


def _detect_drift(landed_dir, src_dir, names) -> list:
    """漂移诊断（只读）：逐名查使用态副本 SHA-256 是否与源不一致。

    复用 W19 _content_drifted 谓词（不重造 SHA-256 比对·§1.6 漂移行）：
      - 副本内容 != 源 → 漂移（旧/篡改·待覆盖）；
      - 副本缺失但源在 → 漂移（缺件视为待装·_content_drifted 语义）；
      - 源不可读 → _content_drifted 返回 False（fail-safe·不判漂移）→ 不入清单。
    只读：仅算指纹比对·不写任何文件（处置归 S3 _converge_file_to_source）。

    返回 list[str]：诊断为漂移的文件名（{name}.md·相对名·调用方据此聚合/处置）。
    跨平台：Path API·_content_drifted 内 read_bytes 字节摘要不受换行/编码影响。
    """
    landed = Path(landed_dir)
    src = Path(src_dir)
    drifted = []
    for n in names:
        fname = f"{n}.md"
        if _content_drifted(landed / fname, src / fname):
            drifted.append(fname)
    return drifted


# ════════════════════════════════════════════════════════════════════════
# W21-S8（漂移诊断 + 收敛 + 源缺失 fail-closed 扩展到脚本/memory 两类 ·
#   RFC v0.7 §1.4/§1.5「查全局副本跟源一不一样→不一样就用源覆盖」+ §1.2 基线矩阵 ·
#   飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 评审通过 2026-06-05）：
#   S2 check_four_symptoms / S3 repair_four_treatments 的「漂移」诊断+处置原**只覆盖 agent 类**。
#   本 Story **扩展**（非重造·复用 S2/S3/W19 框架）到工具类另两类——
#     - 脚本（~/.claude/scripts/ 下分发脚本·源 templates/scripts/·按 SCRIPT_DRIFT_NAMES）；
#     - memory（~/.claude/memory/feedback_rfc_traps.md·源 templates/memory/）。
#   收敛走 W19 _converge_file_to_source（SHA-256 != 源就用源覆盖）。
#
#   边界（RFC §1.2 划清·AC6）：脚本类**只认 SCRIPT_DRIFT_NAMES 名单内**——qiyi-version-check.py
#     是开发仓自用脚本（不分发·非自愈对象），即使全局副本与源不一致也不入诊断 / 不收敛 / 不碰。
# ════════════════════════════════════════════════════════════════════════

# 脚本类漂移诊断对象名单（AC1/AC6·全文件名带 .py·⛔ 排除开发仓自用 qiyi-version-check.py）。
# W27-S4：原唯一成员 qiyi-planner-check.py 整族删（源已删·无源可收敛）→ 名单清空；
#   其存量全局副本的处置走 _SCRIPT_ORPHAN_DENYLIST 清理（⛔ 与本名单互斥·禁同名双挂——
#   「收敛装回」vs「废弃清除」语义相反）。将来再分发脚本时把全文件名加回本名单。
SCRIPT_DRIFT_NAMES = ()
# memory 类内容漂移诊断对象名单（AC2·memory 基线恒 1 个·全文件名带 .md·区别于既有 redundant 两副本诊断）。
MEMORY_DRIFT_NAMES = ("feedback_rfc_traps.md",)


def _detect_drift_by_filename(landed_dir, src_dir, filenames) -> list:
    """漂移诊断（只读·按**全文件名**比对·W21-S8 脚本类 .py 适配）。

    ⚠️ 与 _detect_drift 的差异（脚本 .py 不能套 {name}.md 拼接·planner L40 标注）：
      _detect_drift 硬编码 `fname = f"{n}.md"`（只适配 agent .md）；本谓词接**全文件名**
      （含扩展名·如 feedback_rfc_traps.md / 任意 .py 分发脚本）·不再拼接 .md。
    复用 W19 _content_drifted 谓词（不重造 SHA-256 比对·与 agent 类同口径）：
      - 副本内容 != 源 → 漂移（旧/篡改·待覆盖）；
      - 副本缺失但源在 → 漂移（缺件视为待装·_content_drifted 语义）；
      - 源不可读 → _content_drifted 返回 False（fail-safe·不判漂移）→ 不入清单。
    只读：仅算指纹比对·不写任何文件（处置归 repair_four_treatments _converge_file_to_source）。

    参数 filenames：要查的全文件名序列（如 SCRIPT_DRIFT_NAMES / MEMORY_DRIFT_NAMES）。
    返回 list[str]：诊断为漂移的全文件名（原样·不拼接·调用方据此聚合/处置）。
    跨平台：Path API·_content_drifted 内 read_bytes 字节摘要不受换行/编码影响。
    """
    landed = Path(landed_dir)
    src = Path(src_dir)
    drifted = []
    for fname in filenames:
        if _content_drifted(landed / fname, src / fname):
            drifted.append(fname)
    return drifted


def _detect_orphan_residual(target_dir, denylist=None) -> list:
    """废弃残留诊断（只读）：查 denylist 内本 skill 历史废弃 agent 副本是否还赖着。

    §1.6 废弃残留行 + §1.7 denylist 白名单制（复用 W19 _CONVERGE_ORPHAN_DENYLIST·
    默认即 qiyi-agent-watchdog 等已废弃名单）：
      - denylist 内文件在 target 存在 → 废弃残留（源已无·旧副本赖着·待删）；
      - denylist **外** qiyi-*（别 skill / 用户自有 / qiyi-orchestrator）一律不报
        （绝不泛删 qiyi-*·W19 簇B 真自伤教训·共享命名空间保护）。
    只读：仅 .exists() 探测·不 unlink（处置归 S3 _cleanup_orphan_agents）。

    denylist=None → 默认复用 _CONVERGE_ORPHAN_DENYLIST（W19 既有闭合 denylist·增量维护单点）。
    返回 list[str]：诊断为废弃残留的文件名（{name}.md）。
    跨平台：Path API；OSError（不可读）按不存在处理（保护·不误报）。
    """
    target = Path(target_dir)
    names = _CONVERGE_ORPHAN_DENYLIST if denylist is None else denylist
    if not target.is_dir():
        return []
    residual = []
    for name in sorted(names):
        p = target / f"{name}.md"
        try:
            if p.is_file():
                residual.append(f"{name}.md")
        except OSError:
            continue  # 不可读按不存在处理（保护·不误报残留）
    return residual


def _detect_orphan_residual_scripts(target_dir, denylist=None) -> list:
    """废弃残留诊断·scripts 类（只读·W21-FINISH-S6·对称扩 _detect_orphan_residual 到 .py）。

    ⚠️ 与 _detect_orphan_residual 的差异（脚本 .py 不能套 {name}.md 拼接·类比 S8
      _detect_drift_by_filename 的全文件名模式）：_detect_orphan_residual 硬编 `f"{name}.md"`；
      本谓词的 denylist 元素**本身就是全文件名**（含 .py 扩展名·如 qiyi-agent-watchdog.py），
      直接 target/{全文件名} 探测·不拼接。
    §1.6 废弃残留行 + §1.7 denylist 白名单制（复用 _SCRIPT_ORPHAN_DENYLIST·闭合废弃名单）：
      - denylist 内文件在 target 存在 → 废弃残留（源已无·旧副本赖着·待删）；
      - denylist **外** qiyi-*.py（开发仓自用 qiyi-version-check.py /
        别 skill / 用户自建 qiyi-myown.py）一律不报（绝不泛删 qiyi-*.py·共享目录保护·W19 簇B 教训）。
    只读：仅 .is_file() 探测·不 unlink（处置归 _cleanup_orphan_scripts）。

    denylist=None → 默认 _SCRIPT_ORPHAN_DENYLIST（闭合废弃名单·增量维护单点）。
    返回 list[str]：诊断为废弃残留的全文件名（原样·不拼接·如 qiyi-agent-watchdog.py）。
    跨平台：Path API；OSError（不可读）按不存在处理（保护·不误报）。
    """
    target = Path(target_dir)
    names = _SCRIPT_ORPHAN_DENYLIST if denylist is None else denylist
    if not target.is_dir():
        return []
    residual = []
    for fname in sorted(names):
        p = target / fname
        try:
            if p.is_file():
                residual.append(fname)
        except OSError:
            continue  # 不可读按不存在处理（保护·不误报残留）
    return residual


def _detect_redundant(name, dirs) -> list:
    """冗余诊断（只读）：查同一份东西（文件名 name）在多个位置是否都有副本。

    §1.6 冗余行：同一份东西在多处都有副本 → 冗余（应只留权威源一份·其余 S3 删）。
      - 返回含该文件的全部目录里的副本路径（len > 1 即冗余·调用方据此判定）；
      - 只 1 处或 0 处 → 非冗余（单源是健康状态·空清单/单元素不误报）。
    只读：仅 .is_file() 探测·不删任何副本（处置归 S3 收敛单源）。

    dirs：要查的目录序列（如 [项目级目录, 全局级目录]·跨项目级+全局级两处）。
    返回 list[Path]：实际含该文件副本的位置路径（每处一个 dir/name）。
    跨平台：Path API；OSError（不可读）按无副本处理（保护）。
    """
    copies = []
    for d in dirs:
        p = Path(d) / name
        try:
            if p.is_file():
                copies.append(p)
        except OSError:
            continue  # 不可读按无副本处理（保护·不误报冗余）
    return copies


def _plugin_cache_root_default() -> Path:
    """§3.2 plugin cache 默认根：~/.claude/plugins/cache/qiyi-open/qiyi-aicoder-env/。

    实测形态：该目录下挂多个版本号子目录（2.5.0.2 ~ 3.5.0 等·当前安装版外皆旧版堆积）。
    走 _home()（运行时解析·可 monkeypatch 隔离·⛔ 不硬编码绝对家目录前缀）·跨平台 Path API。
    """
    return (_home() / ".claude" / "plugins" / "cache"
            / "qiyi-open" / "qiyi-aicoder-env")


def _detect_pileup(plugin_cache_root=None, worktrees_root=None,
                   current_version=None) -> dict:
    """堆积诊断（只读·全新逻辑·§1.6 堆积行 + §3.2 实测）：plugin cache 旧版本 + 残留 worktree。

    两类堆积（§3.2 实测：10 个旧版本 cache + 2 个 .claude/worktrees/agent-*）：
      - cache_old：plugin cache 下的版本号子目录里·非 current_version 的旧版本目录
        （current_version=None → 全部版本目录都算候选堆积·S2 只诊断·当前版保护交 S3）；
      - worktrees：<project>/.claude/worktrees/ 下的 agent-* 残留 worktree 目录。
    只读：仅遍历目录探测·绝不 rmtree / unlink（清理归 S3 _clean_plugin_cache /
      _clean_residual_worktrees）。

    参数（均可注入隔离·测试 tmp_path·⛔ 默认走 _home()/project 不硬编码路径）：
      - plugin_cache_root=None → 默认 _plugin_cache_root_default()（~/.claude/plugins/cache/...）；
      - worktrees_root=None    → 调用方须显式给（与 project_root 绑定·见 check_four_symptoms）；
      - current_version        → 当前安装版（如 "3.5.0"）·该版本目录排除出 cache_old（保护）。
    fail-safe：目录不存在 / 不可读 → 该类返回空·不崩溃（保护 > 报告·§1.7）。

    返回 dict：{"cache_old": list[Path], "worktrees": list[Path]}（堆积物路径·可观测）。
    跨平台：Path.iterdir / glob 不写 "/" 字面拼接；OSError 按空处理。
    """
    cache_old = []
    cache_root = (Path(plugin_cache_root) if plugin_cache_root is not None
                  else _plugin_cache_root_default())
    if cache_root.is_dir():
        try:
            for child in sorted(cache_root.iterdir()):
                # W21-FINISH-S5 收编-F（broken symlink 漏检）：is_dir() 对 broken symlink（指向
                #   不存在目标）返 False → 旧版 broken-symlink 版本目录漏列 → 永远清不掉（静默堆积）。
                #   改判 = 真实目录 **或** symlink（含 broken·lexists 语义）。清理原语 _remove_pile_path
                #   已会 unlink 链接本身（收编-D）·诊断列出后即可清。
                if not (child.is_dir() or child.is_symlink()):
                    continue
                # 当前安装版目录排除（保护·S3 清理不删当前版）；其余版本目录算旧版堆积。
                if current_version is not None and child.name == current_version:
                    continue
                cache_old.append(child)
        except OSError:
            cache_old = []  # 不可读 → fail-safe 空（保护）

    worktrees = []
    if worktrees_root is not None:
        wt_root = Path(worktrees_root)
        if wt_root.is_dir():
            try:
                # 残留 worktree 命名形态 = agent-*（CC subagent worktree·§3.2 实测）。
                # W21-FINISH-S5 收编-F（broken symlink 漏检）：原 `if p.is_dir()` 对 broken
                #   symlink agent-*（异常 worktree / 手工 ln -s 留下·指向已删目标）返 False → 漏列
                #   → 残留 worktree 永远清不掉（静默堆积）。改判 = 真实目录 **或** symlink（含 broken）。
                worktrees = sorted(
                    p for p in wt_root.glob("agent-*")
                    if p.is_dir() or p.is_symlink())
            except OSError:
                worktrees = []  # 不可读 → fail-safe 空（保护）

    return {"cache_old": cache_old, "worktrees": worktrees}


def check_four_symptoms(project_root, src_agents=None,
                        agents_target=None, current_version=None,
                        src_scripts=None, src_memory=None,
                        scripts_target=None, memory_target=None) -> dict:
    """W21-S2 四病症扫描编排（**只读诊断**·RFC §1.6 + §1.2）。

    逐类产物查**项目级**（项目内 .claude/agents、.qiyi）+ **全局级**（~/.claude：agents /
    memory）两处（§1.2 检测范围）·对照基线诊断四病症·**全程零写入**（AC6 只读铁律）：
      - 漂移：全局 agent 副本 SHA-256 != 源（_detect_drift·复用 _content_drifted）；
      - 废弃残留：全局 + 项目 agent 目录里 denylist 内废弃 agent 副本（_detect_orphan_residual）；
      - 冗余：同名 memory 在项目级 + 全局级两处都有副本（_detect_redundant）；
      - 堆积：plugin cache 旧版本 + 项目 .claude/worktrees/ 残留（_detect_pileup）。

    源定位（§1.2 基线·复用 W21-S1 is_self_repo 决定基准）：
      - src_agents=None → converge_source_root()/agents（运行哪份脚本就用哪份源·
        开发仓=仓内 templates / 业务=plugin 安装位·天然对齐·W19 §4.3）。
      ⚠️ S2 只诊断·两条自愈流程（is_self_repo=True/False 分别编排）归 S4/S5。

    W21-S8 扩展（漂移诊断从 agent 类扩到脚本/memory 两类·扩展非破坏 agent 既有诊断）：
      - drift.scripts：~/.claude/scripts/ 下分发脚本副本 SHA-256 != 源
        （templates/scripts/）→ 漂移（_detect_drift_by_filename·按全文件名·只认 SCRIPT_DRIFT_NAMES·
        ⛔ 排除开发仓自用 qiyi-version-check.py·RFC §1.2 边界·AC6·W27-S4 后名单暂空）；
      - drift.memory：~/.claude/memory/feedback_rfc_traps.md 副本 SHA-256 != 源
        （templates/memory/）→ 内容漂移（区别于既有 redundant 两副本诊断·并存不互斥·AC2）。
      drift.global_agents（agent 类既有诊断）保持原样·新增 scripts/memory 两键并列加入（additive·AC1/AC2）。

    参数（均可注入隔离·测试 tmp_path）：
      - project_root：被检项目根（项目级扫描位 + worktree 根的锚）；
      - src_agents=None → converge_source_root()/agents；
      - agents_target=None → _global_agents_dir()（全局 agent 扫描位·QIYI_AGENTS_TARGET 可注入）；
      - current_version → 当前 plugin 版本（传给 _detect_pileup 排除当前版·None 时全版本算候选）；
      - src_scripts=None → converge_source_root()/scripts（脚本类漂移诊断源·W21-S8）；
      - src_memory=None  → converge_source_root()/memory（memory 类漂移诊断源·W21-S8）；
      - scripts_target=None → _global_scripts_dir()（~/.claude/scripts/·脚本全局扫描位·走 _home 可隔离）；
      - memory_target=None  → _rfc_traps_memory_target().parent（~/.claude/memory/·memory 全局扫描位·走 _home 可隔离）。

    返回 dict（只读诊断回执·可观测·**无任何 repaired/cleaned 写盘字段**）：
      - scanned_scopes      : ["project", "global"]（两处覆盖标记·AC1）；
      - project_scanned_paths / global_scanned_paths : 各处实际扫描位路径清单（AC1 路径核验）；
      - drift / orphan_residual / redundant / pileup : 四病症诊断结果（病症→明细）；
        drift 区含 global_agents（agent）+ scripts（W21-S8）+ memory（W21-S8）三子类。
    跨平台：全程 Path API·HOME 走 _home()·⛔ 不硬编码绝对家目录前缀。
    """
    pr = Path(project_root)
    src = Path(src_agents) if src_agents is not None else (converge_source_root() / "agents")
    glob_agents = Path(agents_target) if agents_target is not None else _global_agents_dir()
    # W21-S8 脚本/memory 源 + 全局扫描位（均可注入隔离·默认走 §4.3 源根 + 全局落点目录·走 _home 可隔离）
    src_scripts_dir = (Path(src_scripts) if src_scripts is not None
                       else (converge_source_root() / "scripts"))
    src_memory_dir = (Path(src_memory) if src_memory is not None
                      else (converge_source_root() / "memory"))
    scripts_glob = (Path(scripts_target) if scripts_target is not None
                    else _global_scripts_dir())
    memory_glob = (Path(memory_target) if memory_target is not None
                   else _rfc_traps_memory_target().parent)

    # ── 扫描位（§1.2 两处覆盖·AC1）──────────────────────────────────────────
    proj_agents = pr / ".claude" / "agents"
    proj_qiyi = pr / ".qiyi"
    proj_memory = proj_qiyi / "memory"
    glob_home = _home() / ".claude"
    glob_memory = glob_home / "memory"
    worktrees_root = pr / ".claude" / "worktrees"

    project_scanned_paths = [proj_agents, proj_qiyi, proj_memory, worktrees_root]
    global_scanned_paths = [glob_agents, glob_memory]

    # ── 漂移诊断（全局 agent 副本 vs 源·SHA-256）──────────────────────────────
    drift_global = _detect_drift(glob_agents, src, AGENT_NAMES)

    # ── W21-S8 脚本/memory 内容漂移诊断（全局副本 vs 源·SHA-256·按全文件名比对）─────
    #   脚本：只认 SCRIPT_DRIFT_NAMES（⛔ 排除 qiyi-version-check.py·AC6 边界·W27-S4 后名单暂空）。
    #   memory：feedback_rfc_traps.md 内容漂移（区别于既有 redundant 两副本诊断·并存不互斥·AC2）。
    drift_scripts = _detect_drift_by_filename(scripts_glob, src_scripts_dir, SCRIPT_DRIFT_NAMES)
    drift_memory = _detect_drift_by_filename(memory_glob, src_memory_dir, MEMORY_DRIFT_NAMES)

    # ── 废弃残留诊断（项目级 + 全局级 agent 目录·denylist）─────────────────────
    orphan_global = _detect_orphan_residual(glob_agents)
    orphan_project = _detect_orphan_residual(proj_agents)

    # ── W21-FINISH-S6 scripts 类废弃残留诊断（~/.claude/scripts/·_SCRIPT_ORPHAN_DENYLIST）──
    #   对称扩 agent orphan 到脚本类：qiyi-agent-watchdog.py / qiyi-planner-gate.py（源已无·确认废弃）
    #   全局副本赖着 → 诊断为废弃残留（denylist 外 qiyi-*.py 一律不报·共享目录保护·additive 不破 agent 键）。
    orphan_scripts = _detect_orphan_residual_scripts(scripts_glob)

    # ── 冗余诊断（同名 memory 在全局 + 项目级两处·复用 W19 memory 单 feedback_rfc_traps）──
    #   ⚠️ 顺序契约（round2 ADV-1/CR-2 治删源方向反）：首 = 基线权威（全局 ~/.claude/memory/·
    #     RFC §1.2 memory 恒定落点）·其余 = 冗余副本。repair_four_treatments 保 copies[0] 删 copies[1:]·
    #     **方向恒定不靠 is_self_repo 重排**（memory 冗余方向恒定：全局权威·项目级副本才该删）。
    #     ⛔ 禁把 [glob_memory, proj_memory] 调回 [proj, glob]（会删全局基线权威·留项目级冗余·方向反）。
    redundant = {}
    redundant_copies = _detect_redundant("feedback_rfc_traps.md", [glob_memory, proj_memory])
    if len(redundant_copies) > 1:
        redundant["feedback_rfc_traps.md"] = [str(p) for p in redundant_copies]

    # ── 堆积诊断（plugin cache 旧版本 + 项目 worktree 残留）────────────────────
    pileup_raw = _detect_pileup(worktrees_root=worktrees_root,
                                current_version=current_version)

    return {
        "scanned_scopes": ["project", "global"],
        "project_scanned_paths": project_scanned_paths,
        "global_scanned_paths": global_scanned_paths,
        # drift 区：global_agents（agent 类·既有）+ scripts/memory（W21-S8·additive·不替换 agent 键）
        "drift": {"global_agents": drift_global,
                  "scripts": drift_scripts,
                  "memory": drift_memory},
        "orphan_residual": {"global_agents": orphan_global,
                            "project_agents": orphan_project,
                            # W21-FINISH-S6：scripts 类废弃残留（additive·~/.claude/scripts/·全文件名 .py）
                            "scripts": orphan_scripts},
        "redundant": redundant,
        "pileup": {"cache_old": [str(p) for p in pileup_raw["cache_old"]],
                   "worktrees": [str(p) for p in pileup_raw["worktrees"]]},
    }


# ════════════════════════════════════════════════════════════════════════
# W21-S3（repair 四处置·据 S2 诊断处置·真删/真改 · RFC v0.7 §1.6 自愈列 +
#   §1.7 安全护栏 + §3.2 实测脏数据·飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 评审通过 2026-06-05）：
#   据 check_four_symptoms 诊断结果逐病症处置（复用 W19 引擎·不重造删除/收敛逻辑）：
#     - 漂移（drift）     → _converge_file_to_source（SHA-256 内容指纹覆盖·W19 L329）
#     - 废弃残留（orphan）→ _cleanup_orphan_agents（denylist 白名单删·W19 L546·只删 denylist 内）
#     - 冗余（redundant）→ 留权威源一份·删其余副本（收敛单源）
#     - 堆积（pileup）    → _clean_plugin_cache（cache 旧版·带 ADV-MAIN-1 双保险）
#                          + _clean_residual_worktrees（残留 worktree）
#
#   ⚠️ ADV-MAIN-1 双保险（路2 对抗补遗·dev/subagent-share/W21-S2/reviewer-adversarial/findings.json）：
#     _clean_plugin_cache 删 cache 旧版前必须保护当前安装版（S2 _detect_pileup 用精确字符串
#     匹配·版本号格式不一致会把当前版误列 cache_old）——
#       ① 规范化版本号比较（_normalize_version·容忍 v 前缀 / 前导零·非裸字符串相等）；
#       ② 动态读 installed_plugins.json 确认当前安装版（_installed_plugin_version·走 _home() 可隔离·
#          ⛔ 绝不硬编码版本号·UAT 文案 4.0.0+ 但 installed 实际 3.5.0·必须动态读不假设）；
#       ③ fail-closed：installed 读不到 / 解析失败 → 不盲删（保护 > 清理·留 TODO 标 W21-S7 完整 fail-closed）。
# ════════════════════════════════════════════════════════════════════════


def _installed_plugins_json_path() -> Path:
    """installed_plugins.json 路径（走 _home() 运行时解析·可 monkeypatch 隔离·⛔ 不硬编码家目录）。

    实测形态：~/.claude/plugins/installed_plugins.json
      {"version":2,"plugins":{"<name>@<mkt>":[{"version":"x.y.z","installPath":"..."}]}}
    """
    return _home() / ".claude" / "plugins" / "installed_plugins.json"


def _installed_plugin_version(
        plugin_key: str = "qiyi-aicoder-env@qiyi-open") -> "str | None":
    """ADV-MAIN-1 双保险②：动态读 installed_plugins.json 拿本 skill 当前安装版。

    ⛔ 反硬编码：当前版从 installed 真实读出（UAT 文案写 4.0.0+ 但 installed 实际 3.5.0·
      硬编码必错·必须动态读不假设）。
    fail-closed 前置（双保险③）：以下情形均返回 None（交调用方据 None 不盲删）：
      - installed_plugins.json 文件缺失（OSError）；
      - 内容非法 JSON / 非法 UTF-8 字节（ValueError·json.JSONDecodeError 与
        UnicodeDecodeError 均 ⊂ ValueError·M2/W27-S2 DP7 捕获改 (OSError, ValueError)
        一行治根——原只捕 JSONDecodeError·损坏字节文件 UnicodeDecodeError 穿透炸 auto-heal）；
      - 结构异常 / 本 skill 无登记条目（KeyError/IndexError/TypeError·本 skill 未安装不假设版本）；
      - version 字段缺失 / 非字符串。
    跨平台：走 _home() Path API·读字节解码 UTF-8·无硬编码 HOME 前缀。
    """
    f = _installed_plugins_json_path()
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # 缺失 / 损坏（非法 JSON·非法 UTF-8）→ fail-closed（不假设版本）
    try:
        entries = data["plugins"][plugin_key]
        ver = entries[0]["version"]
    except (KeyError, IndexError, TypeError):
        return None  # 结构异常 / 本 skill 未登记 → fail-closed
    if not isinstance(ver, str) or not ver.strip():
        return None  # version 非字符串 / 空 → fail-closed
    return ver.strip()


def _normalize_version(ver: str) -> "tuple | None":
    """ADV-MAIN-1 双保险①：版本号规范化为可比较元组（容忍 v 前缀 / 前导零 / 位数差）。

    攻击场景（findings.json）：cache 目录名 'v3.5.0' / '3.05.0' 与 installed '3.5.0' 格式不一致，
      裸字符串相等（S2 L699 语义）会判不等 → 当前版误列 cache_old → S3 盲删误删当前版。
    规范化口径：
      - 去前导 'v' / 'V'；
      - 按 '.' 分段、逐段转 int（消前导零·'05' → 5·'3.05.0' == '3.5.0'）；
      - 真不同版本仍不等（'3.5.0' != '3.4.0'·别保护过头漏删旧版）。
    非法格式（空 / 含非数字段 / 含非 ASCII 数字 ²①③·解析失败）→ None（调用方据 None 走 fail-closed·
      不拿坏值当当前版比对）。⚠️ 非 ASCII 数字单列：`'²'.isdigit()`==True 但 `int('²')` 抛 ValueError·
      故判据须 `isdigit() and isascii()`（EDGE-4 round2·防 int(Unicode) 穿透崩）。
    跨平台：纯字符串处理·无路径 / HOME 依赖。
    """
    if ver is None:
        return None
    s = str(ver).strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    if not s:
        return None
    parts = s.split(".")
    out = []
    for p in parts:
        # EDGE-4（round2）：`'²'.isdigit()`==True 但 `int('²')` 抛 ValueError·只判 isdigit()
        #   会放行 Unicode 数字（²/③/①/全角）→ 下行 int() 穿透异常崩。加 `or not p.isascii()`
        #   把非 ASCII 数字段统一 fail-closed None（契约：非法格式 → None·不抛）。
        if not p.isdigit() or not p.isascii():
            return None  # 含非数字段 / 非 ASCII 数字（如 '3.5.0-rc1' / '3.²'）→ fail-closed
        out.append(int(p))
    return tuple(out)


def _same_version(a, b) -> bool:
    """ADV-MAIN-1 双保险①辅助：两版本号规范化后是否同版。

    任一规范化失败（None）→ False（不判同版·调用方据 fail-closed 决定不删·宁可不清也不误删当前版）。
    """
    na = _normalize_version(a)
    nb = _normalize_version(b)
    if na is None or nb is None:
        return False  # 解析不出 → 不判同版（保护 > 清理）
    return na == nb


def _remove_pile_path(path: Path, failed_out=None) -> bool:
    """W21-S7 堆积清理统一删除原语（symlink 分流 EDGE-2 + 半删可观测 EDGE-1）。

    收编-D（EDGE-2 symlink 残留）：path.is_symlink() 显式分流——
      - symlink（含 symlink-to-dir）→ path.unlink()：删链接本身·**绝不跟随删指向的真实目标数据**
        （safety 兜底·防误删 symlink 指向的真实数据）；旧 rmtree 对 symlink-to-dir 抛 OSError 被吞·
        symlink 永远清不掉（堆积清不掉·静默）。
      - 真实目录 → shutil.rmtree（onerror 回调收集半删失败明细）。

    收编-C（EDGE-1 rmtree 半删可观测）：rmtree 非原子·中途子文件抛 OSError → 已删不回滚·半截残留。
      旧 `except OSError: continue` 吞掉异常·该 path 既不计 cleaned 也无任何记录（回执与磁盘不一致）。
      本原语用 rmtree(onerror=...) 回调把首个失败明细 append 到 failed_out（可选收集器·调用方传 list）·
      让「部分删失败」可观测（partial_failed 清单）·与磁盘真实状态一致。

    返回 bool：True=该 path 已成功清掉（计入 cleaned）；False=删失败/竞态不存在（不计 cleaned·
      失败时 failed_out 已被填充·调用方据此暴露 partial_failed）。
    跨平台：Path API·is_symlink/unlink/rmtree 跨平台；Python 3.9 用 rmtree(onerror=)。
    """
    path = Path(path)
    # 竞态：诊断后被外部删 → 跳过不计回执（既非成功也非失败·不进 failed_out）。
    #   注：symlink 用 lexists 语义（is_symlink 对 broken symlink 仍 True·exists 跟随会 False）。
    if not path.exists() and not path.is_symlink():
        return False

    # 收编-D：symlink 形态 → unlink 链接本身（不碰目标真实数据·安全兜底）。
    if path.is_symlink():
        try:
            path.unlink()
            return True
        except OSError as e:
            if failed_out is not None:
                failed_out.append((str(path), f"unlink symlink 失败: {e}"))
            return False

    # 真实目录 → rmtree（收集半删失败明细·EDGE-1 可观测）。
    # W21-FINISH-S5 收编-G（onexc/onerror 3.12 弃用兼容）：Python 3.12+ `onerror=` 弃用（DeprecationWarning）·
    #   改 `onexc=`（回调签名 (func, path, exc)·非 (func, path, (type,val,tb))）。3.9-3.11 无 onexc → 仍 onerror。
    #   按运行时版本分流·两套回调都把首因填 errors（半删可观测语义不变·失败计 partial_failed）。
    errors = []

    if sys.version_info >= (3, 12):
        def _on_rm_exc(func, p, exc):
            # 3.12+ onexc 回调：exc 是异常实例本身（非 excinfo 三元组）。
            errors.append((str(p), exc))

        try:
            shutil.rmtree(path, onexc=_on_rm_exc)
        except OSError as e:
            errors.append((str(path), e))
    else:
        def _on_rm_error(func, p, excinfo):
            # 3.9-3.11 onerror 回调：excinfo 是 (type, value, tb) 三元组·取 value。
            errors.append((str(p), excinfo[1]))

        try:
            shutil.rmtree(path, onerror=_on_rm_error)
        except OSError as e:
            # rmtree 顶层抛（回调未拦的整体失败·如根目录不可 scandir）→ 也计 partial_failed
            #   （EDGE-1 旧实现这里 `except OSError: continue` 吞掉·回执与磁盘不一致·本 Story 治）。
            errors.append((str(path), e))
    if errors:
        # 半删发生：目录可能被删一半残留 → 计入 partial_failed（不计 cleaned·删失败≠成功）。
        if failed_out is not None:
            # 回执记被清目标 path（而非每个失败子项·调用方关注「这条没删干净」）+ 首因。
            failed_out.append((str(path), errors[0][1]))
        return False
    return True


def _clean_plugin_cache(cache_old_paths, failed_out=None) -> list:
    """堆积处置之 plugin cache 旧版本清理（⚠️ ADV-MAIN-1 双保险·删前保护当前安装版）。

    参数 cache_old_paths：S2 _detect_pileup 诊断出的 cache_old 路径清单（版本号子目录路径）。
      ⚠️ S2 用精确字符串匹配排除当前版·版本号格式不一致时当前版可能漏排进此清单
        → 本函数删前必须二次保护当前版（不信任 S2 已排干净·防御性双保险）。

    ADV-MAIN-1 双保险（findings.json s3_requirement·防 S3 盲删误删当前版）：
      ① 动态读 installed_plugins.json 拿当前安装版（_installed_plugin_version·⛔ 不硬编码版本号）；
      ② 规范化版本号比较（_same_version·容忍 v 前缀 / 前导零·非裸字符串相等）排除当前版；
      ③ fail-closed：当前版读不到（None）→ **不删任何 cache**（保护 > 清理·宁可不清也不误删当前版）。

    W21-S7 收编（统一走 _remove_pile_path 删除原语）：
      - 收编-D（EDGE-2 symlink）：cache 旧版若为 symlink 形态 → unlink 链接本身（不跟随删目标真实数据）·
        旧 rmtree 对 symlink-to-dir 抛 OSError 被吞·永远清不掉。
      - 收编-C（EDGE-1 半删可观测）：rmtree 半删失败 → 明细 append 到可选 failed_out 收集器（调用方传 list·
        暴露 partial_failed）·不再 silent 吞掉。

    参数 failed_out=None：可选失败收集器 list（EDGE-1·调用方传入则收集半删/删失败明细 (path, 原因)）。
    返回 cleaned: list[str]（被清旧版目录路径回执·可观测·不含当前版·不含删失败的）。
    跨平台：_remove_pile_path 内 symlink 分流 + rmtree(onerror)；从路径名取版本号比对。
    """
    # 双保险③ fail-closed：当前版无法确认 → 不删任何 cache（保护 > 清理）。
    # round2（probe T3 缺口加固）：current 读到但非规范版本（rc/beta/含非数字段·_normalize_version
    #   返 None）时·_same_version 对它永远 False → 当前版漏保护被删。故规范化失败也 fail-closed。
    current = _installed_plugin_version()
    if current is None or _normalize_version(current) is None:
        return []  # installed 缺失/损坏/未登记·或当前版非规范无法可靠比较 → 宁可不清也不误删当前版

    cleaned = []
    for p in cache_old_paths:
        if not isinstance(p, (str, os.PathLike)):
            continue  # EDGE-5：清单含 None / 非 str → Path(None) 抛 TypeError·跳过不崩
        path = Path(p)
        version_name = path.name  # cache 子目录名 == 版本号（如 '3.4.0' / 'v3.5.0'）
        # 双保险①+②：规范化比较排除当前版（容忍格式漂移·非裸字符串相等）。
        if _same_version(version_name, current):
            continue  # 当前安装版（含格式漂移形态）→ 保护·绝不删
        # W21-S7：统一删除原语（symlink 分流 EDGE-2 + 半删可观测 EDGE-1·竞态在原语内跳过）。
        if _remove_pile_path(path, failed_out=failed_out):
            cleaned.append(str(path))
    return cleaned


def _clean_residual_worktrees(worktree_paths, failed_out=None) -> list:
    """堆积处置之残留 worktree 清理（删 .claude/worktrees/agent-* 整目录·§3.2 实测 2 个）。

    参数 worktree_paths：S2 _detect_pileup 诊断出的 worktrees 路径清单（agent-* 目录路径）。
      ⛔ 只删传入的诊断清单·绝不自行扫描扩大范围（处置严格据 S2 诊断·不误删兄弟目录）。

    W21-S7 收编（统一走 _remove_pile_path 删除原语）：
      - 收编-D（EDGE-2 symlink）：worktree 若为 symlink 形态（手工 ln -s / 异常 worktree 留下）→
        unlink 链接本身（不跟随删指向的真实目录数据）·旧 rmtree 抛 OSError 被吞·symlink 永远清不掉。
      - 收编-C（EDGE-1 半删可观测）：rmtree 半删 → 明细 append 到可选 failed_out 收集器。

    参数 failed_out=None：可选失败收集器 list（EDGE-1·收集半删/删失败明细 (path, 原因)）。
    返回 cleaned: list[str]（被清 worktree 目录路径回执·可观测·不含删失败的）。
    fail-safe：路径不存在 → 跳过不计回执（竞态保护·原语内处理）。
    跨平台：_remove_pile_path 内 symlink 分流 + rmtree(onerror)；无硬编码路径。
    """
    cleaned = []
    for p in worktree_paths:
        if not isinstance(p, (str, os.PathLike)):
            continue  # EDGE-5：清单含 None / 非 str → Path(None) 抛 TypeError·跳过不崩
        path = Path(p)
        # W21-S7：统一删除原语（symlink 分流 EDGE-2 + 半删可观测 EDGE-1·竞态在原语内跳过）。
        if _remove_pile_path(path, failed_out=failed_out):
            cleaned.append(str(path))
    return cleaned


# ════════════════════════════════════════════════════════════════════════
# W26-S5 DP3（N4 · DR7=A · RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §1.7）：
#   扫 plugin cache 下**所有 qiyi-* skill** 版本目录数·>1 → 残留；DR7=A heal 自动清旧版
#   （只删 < marketplace 当前版·保留当前·删前 log 回执）。实证（2026-06-10）：qiyi-feishu-comment
#   现存 5 版本残留（0.9.8/0.9.15/0.9.16/0.9.17/0.10.0）·qiyi-aicoder-env 当前 1 版本（干净）。
#   范围：扩展到所有 qiyi-* skill（非仅 qiyi-aicoder-env·N4 全集）。
# ════════════════════════════════════════════════════════════════════════

DEFAULT_MARKETPLACE = "qiyi-open"


def _plugin_cache_marketplace_root(marketplace: str = DEFAULT_MARKETPLACE) -> Path:
    """plugin cache marketplace 根：~/.claude/plugins/cache/{marketplace}/（其下挂各 skill 子目录）。

    走 _home() 运行时解析·可 monkeypatch 隔离·不硬编码家目录前缀。跨平台 Path API。
    """
    return _home() / ".claude" / "plugins" / "cache" / marketplace


def scan_plugin_cache_versions(marketplace: str = DEFAULT_MARKETPLACE,
                               do_heal: bool = False,
                               cache_root=None,
                               failed_out=None) -> dict:
    """N4/DR7：扫 plugin cache 各 qiyi-* skill 版本目录数·>1 报残留·do_heal 清旧版（W26-S5-DP3）。

    业务逻辑（RFC §1.7·DR7=A）：
      - 扫 ~/.claude/plugins/cache/{marketplace}/ 下所有 qiyi-* skill 子目录；
      - 每个 skill 列版本目录（子目录名 = 版本号）·数 >1 → 残留（multiversion=True）；
      - 读该 skill installed 当前版（_installed_plugin_version("{skill}@{marketplace}")·动态·不硬编码）；
      - do_heal=True → 自动清旧版：**只删 < 当前版**（_normalize_version 严格小于·保留当前及更高）·
        删前把待清清单 log 进回执（可审计）·用 _remove_pile_path（symlink 分流 + 半删可观测）。
      - fail-closed（ADV-MAIN-1 同精神）：当前版读不到（None）/ 非规范 → **该 skill 一个都不删**
        （宁可不清也不误删·保护 > 清理）。

    W27-S1（DP2 顺手 A1-12）：清旧版传 failed_out——删失败明细 (path, 原因) 进可选收集器
    （半删可观测·与 _remove_pile_path EDGE-1 同精神·禁静默吞）；返回 dict 顶层加 clean_failed
    聚合回执（字符串化·JSON 可序列化·进 main stdout 报告）。

    返回 dict：{
      "marketplace": str,
      "skills": {skill_name: {"versions": [...], "current": str|None, "multiversion": bool,
                              "stale": [旧版目录路径...], "cleaned": [已清路径...]}},
      "clean_failed": [[path, 原因], ...],
    }
    只读模式（do_heal=False）：cleaned 恒空·只列 stale 残留清单（check 报告用）。
    fail-safe：cache 根不存在 / 不可读 → skills 空 dict·不崩溃（保护 > 报告）。
    跨平台：全程 Path API·走 _home() 可隔离·版本比较用 _normalize_version（容忍 v 前缀/前导零）。
    """
    root = (Path(cache_root) if cache_root is not None
            else _plugin_cache_marketplace_root(marketplace))
    _failed = failed_out if failed_out is not None else []
    out = {"marketplace": marketplace, "skills": {},
           "clean_failed": []}
    if not root.is_dir():
        return out  # cache 根不存在 → 空（fail-safe·业务项目可能没装任何 plugin）
    try:
        skill_dirs = sorted(p for p in root.iterdir()
                            if (p.is_dir() or p.is_symlink()) and p.name.startswith("qiyi-"))
    except OSError:
        return out  # 不可读 → fail-safe 空

    for skdir in skill_dirs:
        skill_name = skdir.name
        # 列版本目录（子目录名 = 版本号·含 symlink 形态·broken symlink lexists 语义）。
        try:
            version_dirs = sorted(v for v in skdir.iterdir()
                                  if v.is_dir() or v.is_symlink())
        except OSError:
            version_dirs = []
        versions = [v.name for v in version_dirs]
        current = _installed_plugin_version(f"{skill_name}@{marketplace}")
        entry = {
            "versions": versions,
            "current": current,
            "multiversion": len(version_dirs) > 1,
            "stale": [],
            "cleaned": [],
        }
        # 残留清单 = < 当前版的旧版目录（只在当前版可规范化时算·否则 fail-closed 不列待清）。
        cur_norm = _normalize_version(current) if current is not None else None
        if cur_norm is not None:
            for v in version_dirs:
                v_norm = _normalize_version(v.name)
                # 只把「能规范化且严格 < 当前版」的列为 stale（保留当前及更高·非规范跳过保护）。
                if v_norm is not None and v_norm < cur_norm:
                    entry["stale"].append(str(v))
        # DR7=A heal：清旧版（只删 stale 清单·删前已 log 进 entry["stale"]·可审计）。
        #   fail-closed：cur_norm is None（当前版读不到/非规范）→ stale 为空 → 一个都不删（保护）。
        #   W27-S1（A1-12）：传 failed_out（删失败明细进收集器·半删可观测·失败不计 cleaned）。
        if do_heal and entry["stale"]:
            for stale_path in entry["stale"]:
                if _remove_pile_path(Path(stale_path), failed_out=_failed):
                    entry["cleaned"].append(stale_path)
        out["skills"][skill_name] = entry
    # A1-12：失败明细字符串化聚合（原因可能是 Exception 实例·JSON 可序列化）。
    out["clean_failed"] = [[str(p), str(r)] for p, r in _failed]
    return out


def repair_four_treatments(diagnosis: dict,
                           global_agents_dir: Path = None,
                           src_agents_dir: Path = None,
                           src_scripts=None, src_memory=None,
                           scripts_target=None, memory_target=None) -> dict:
    """W21-S3 repair 四处置编排（据 S2 check_four_symptoms 诊断结果处置·复用 W19 引擎）。

    逐病症处置（RFC §1.6 自愈列·真删/真改·复用既有引擎不重造）：
      - 漂移 → _converge_file_to_source（SHA-256 内容指纹覆盖·处置后副本 SHA-256 == 源·W19 L329）；
      - 废弃残留 → _cleanup_orphan_agents（denylist 白名单删·只删 _CONVERGE_ORPHAN_DENYLIST 内·
        绝不泛删 qiyi-*·W19 L546 簇B 真自伤教训）；
      - 冗余 → 留 copies[0] 一份·删 copies[1:]（收敛单源·见下「冗余顺序契约」）；
      - 堆积 → _clean_plugin_cache（cache 旧版·ADV-MAIN-1 双保险保当前版）+ _clean_residual_worktrees。

    W21-S8 扩展（漂移收敛从 agent 类扩到脚本/memory 两类·扩展非破坏 agent 既有处置）：
      - drift.scripts → _converge_file_to_source（脚本全局副本 SHA-256 != 源 → 用源覆盖·
        处置后副本 == 源·复用 W19 引擎·⛔ 非 W12 install-if-missing 跳过本地改）；
      - drift.memory  → _converge_file_to_source（memory 全局副本同上覆盖）。
      agent 类漂移收敛（drift.global_agents → drift_converged）保持原样·新增
      script_drift_converged / memory_drift_converged 两回执键并列加入（additive·AC3）。

    ⚠️ 冗余顺序契约（round2 ADV-1/CR-2 治删源方向反·硬约束）：
      本函数信任 `diagnosis["redundant"][name]` 清单 **copies[0] = 基线权威（留）** · copies[1:] = 冗余副本（删）。
      调用方（check_four_symptoms）**必须把基线权威排首位**——memory（feedback_rfc_traps）基线恒为
        全局 ~/.claude/memory/（RFC §1.2），故 check_four_symptoms 用 _detect_redundant(name,
        [glob_memory, proj_memory]) 保证 copies[0]=全局权威。
      ⛔ 本函数**不靠 is_self_repo 重排** copies（generator 旧 §8 交棒「S4/S5 据 is_self_repo 重排」的
        理解已废止：memory 冗余方向恒定·全局权威·项目级副本才该删·与开发仓/业务无关）。

    ⚠️ 本 Story 只验四处置动作正确（AC1-AC5）·**不验流程编排「该用哪个源 / 该不该豁免」**
      （那属 S4 开发仓流程 / S5 业务项目流程）·也不验安全护栏边界（原子写 / fail-closed 全链属 S7）。
      调用方（S4/S5）据 is_self_repo 决定 src_agents_dir 来源后调本编排（但**冗余 copies 顺序方向恒定·
      不随 is_self_repo 变**·见上「冗余顺序契约」）。

    参数（均可注入隔离·测试 tmp_path）：
      - diagnosis：check_four_symptoms 返回的诊断 dict（drift/orphan_residual/redundant/pileup）；
      - global_agents_dir=None → _global_agents_dir()（漂移收敛 + 废弃残留删的全局 agent 目标）；
      - src_agents_dir=None → converge_source_root()/agents（漂移收敛的源·W19 §4.3）；
      - src_scripts=None → converge_source_root()/scripts（脚本类漂移收敛源·W21-S8）；
      - src_memory=None  → converge_source_root()/memory（memory 类漂移收敛源·W21-S8）；
      - scripts_target=None → _global_scripts_dir()（~/.claude/scripts/·脚本收敛目标·走 _home 可隔离）；
      - memory_target=None  → _rfc_traps_memory_target().parent（~/.claude/memory/·memory 收敛目标·走 _home 可隔离）。

    返回 dict（处置回执·可观测·粒度到文件路径）：
      - drift_converged    : list[str]（被收敛覆盖的漂移 agent 文件路径）；
      - script_drift_converged : list[str]（W21-S8·被收敛覆盖的脚本副本路径·SHA-256 == 源）；
      - memory_drift_converged : list[str]（W21-S8·被收敛覆盖的 memory 副本路径·SHA-256 == 源）；
      - orphan_deleted     : list[str]（被删的废弃残留路径·denylist 内）；
      - redundant_removed  : list[str]（被删的冗余副本路径·非权威源·删前 sha256 ==权威源）；
      - redundant_skipped  : list[str]（W21-S7 收编-E·内容!=权威源·保守保留的副本·可观测）；
      - cache_cleaned      : list[str]（被清的 cache 旧版路径·不含当前版）；
      - worktrees_cleaned  : list[str]（被清的残留 worktree 路径）；
      - cache_partial_failed     : list[str]（W21-S7 收编-C·cache rmtree 半删失败的 path·可观测）；
      - worktrees_partial_failed : list[str]（W21-S7 收编-C·worktree rmtree 半删失败的 path·可观测）。
    跨平台：全程 Path API·HOME 走 _home()·无硬编码绝对家目录前缀。
    """
    glob_agents = (Path(global_agents_dir) if global_agents_dir is not None
                   else _global_agents_dir())
    src = (Path(src_agents_dir) if src_agents_dir is not None
           else (converge_source_root() / "agents"))
    # W21-S8 脚本/memory 源 + 收敛目标（均可注入隔离·默认走 §4.3 源根 + W12 落点父目录·走 _home 可隔离）
    src_scripts_dir = (Path(src_scripts) if src_scripts is not None
                       else (converge_source_root() / "scripts"))
    src_memory_dir = (Path(src_memory) if src_memory is not None
                      else (converge_source_root() / "memory"))
    scripts_glob = (Path(scripts_target) if scripts_target is not None
                    else _global_scripts_dir())
    memory_glob = (Path(memory_target) if memory_target is not None
                   else _rfc_traps_memory_target().parent)

    # ── 漂移处置：用源覆盖（SHA-256 收敛·复用 W19 _converge_file_to_source）──────
    drift_converged = []
    for fname in diagnosis.get("drift", {}).get("global_agents", []):
        landed = glob_agents / fname
        if _converge_file_to_source(landed, src / fname):
            drift_converged.append(str(landed))

    # ── 废弃残留处置：denylist 白名单删（复用 W19 _cleanup_orphan_agents·只删 denylist 内）──
    #   _cleanup_orphan_agents 内部只删 _CONVERGE_ORPHAN_DENYLIST·denylist 外 qiyi-* 一律保留
    #   （绝不泛删·W19 簇B 真自伤教训）→ 处置严格收敛到白名单·诊断清单仅作触发不放宽删除范围。
    orphan_deleted = []
    orphan = diagnosis.get("orphan_residual", {})
    if orphan.get("global_agents"):
        orphan_deleted += _cleanup_orphan_agents(glob_agents)

    # ── W21-FINISH-S6 scripts 类废弃残留处置：denylist 白名单删（_cleanup_orphan_scripts）──
    #   只删 _SCRIPT_ORPHAN_DENYLIST 内废弃脚本·denylist 外 qiyi-*.py 一律保留（共享目录保护）。
    #   回执 orphan_scripts_deleted **独立** additive（⛔ 不并 agent orphan_deleted·粒度隔离·别破
    #   agent 既有断言）。诊断清单仅作触发·删除范围严格收敛到白名单（同 agent 处置精神）。
    orphan_scripts_deleted = []
    if orphan.get("scripts"):
        orphan_scripts_deleted += _cleanup_orphan_scripts(scripts_glob)

    # ── 冗余处置：留 copies[0] 基线权威·删 copies[1:] 冗余副本（收敛单源）──────────────
    #   ⚠️ 顺序契约（见 docstring「冗余顺序契约」·round2 ADV-1/CR-2）：copies[0]=基线权威（留·
    #     全局 ~/.claude/memory/·RFC §1.2 恒定落点）·copies[1:]=冗余副本（删）。调用方
    #     check_four_symptoms 已保证 copies[0]=权威·本函数信任该顺序·⛔ 不靠 is_self_repo 重排。
    #   ⚠️ W21-S7 收编-E（CR-3 删前内容校验·AC1/AC3 fail-closed）：删前 sha256 比对——只删
    #     「内容 == 权威源 copies[0]」的真冗余副本；内容已分叉（!=权威源）→ 保守不删 + 记
    #     redundant_skipped 报告暴露（防盲删删掉非预期的·与 §1.7「不确定不动手」一致）。
    redundant_removed = []
    redundant_skipped = []  # 收编-E：内容!=权威源·保守保留的副本（可观测·非盲删）
    for _name, copies in diagnosis.get("redundant", {}).items():
        if len(copies) <= 1:
            continue  # 单源非冗余（保护·不删唯一源）
        # copies[0] = 基线权威（保留·绝不删）；copies[1:] = 冗余副本（删·删前校验内容）。
        auth_digest = _sha256_of(Path(copies[0])) if isinstance(
            copies[0], (str, os.PathLike)) else None
        for dup in copies[1:]:
            if not isinstance(dup, (str, os.PathLike)):
                continue  # EDGE-5：清单含 None / 非 str → Path(None) 抛 TypeError·跳过不崩
            dup_path = Path(dup)
            if not dup_path.exists():
                continue
            # 收编-E 删前 sha256 比对：权威不可读 / 副本不可读 / 内容不等 → 保守不删（报告暴露）。
            dup_digest = _sha256_of(dup_path)
            if auth_digest is None or dup_digest is None or dup_digest != auth_digest:
                redundant_skipped.append(str(dup_path))
                continue  # 内容已分叉/无法核对 → 不盲删（保护 > 清理·防删掉非预期的）
            try:
                dup_path.unlink()
                redundant_removed.append(str(dup_path))
            except OSError:
                continue  # 删除失败单条跳过·不阻其余

    # ── 堆积处置：清 cache 旧版（ADV-MAIN-1 双保险）+ 清残留 worktree ───────────
    #   W21-S7 收编-C（EDGE-1 半删可观测）：传 failed_out 收集器·rmtree 半删失败 → partial_failed。
    pileup = diagnosis.get("pileup", {})
    cache_partial_failed = []
    worktrees_partial_failed = []
    cache_cleaned = _clean_plugin_cache(
        pileup.get("cache_old", []), failed_out=cache_partial_failed)
    worktrees_cleaned = _clean_residual_worktrees(
        pileup.get("worktrees", []), failed_out=worktrees_partial_failed)

    # ── W21-S8 脚本/memory 漂移收敛：用源覆盖（复用 W19 _converge_file_to_source·SHA-256 != 源就覆盖）──
    #   ⛔ 非 W12 install-if-missing 跳过本地改语义——漂移收敛 = 副本 != 源就用源覆盖（处置后副本 == 源）。
    #   按全文件名收敛（脚本 .py / memory .md·非 {name}.md 拼接）·诊断清单已只含 SCRIPT/MEMORY_DRIFT_NAMES
    #   （qiyi-version-check.py 不在 SCRIPT_DRIFT_NAMES·从不进 drift.scripts·此处自然不收敛·AC6 边界）。
    #   ⚠️ 顺序契约：脚本/memory 漂移收敛排**在冗余处置之后**——memory 冗余 copies[0]=全局权威·
    #     冗余处置先据「权威 vs 副本」sha256 比对去重（copies[0] 须为去重时的原始内容·不能被
    #     drift 收敛提前改写）；去重后存活的全局权威再收敛到源（两动作不互扰·W21-S8 守骨架）。
    script_drift_converged = []
    for fname in diagnosis.get("drift", {}).get("scripts", []):
        landed = scripts_glob / fname
        if _converge_file_to_source(landed, src_scripts_dir / fname):
            script_drift_converged.append(str(landed))
    memory_drift_converged = []
    for fname in diagnosis.get("drift", {}).get("memory", []):
        landed = memory_glob / fname
        if _converge_file_to_source(landed, src_memory_dir / fname):
            memory_drift_converged.append(str(landed))

    return {
        "drift_converged": drift_converged,
        # W21-S8：脚本/memory 漂移收敛回执（additive·与 agent drift_converged 并列·不替换）
        "script_drift_converged": script_drift_converged,
        "memory_drift_converged": memory_drift_converged,
        "orphan_deleted": orphan_deleted,
        # W21-FINISH-S6：scripts 类废弃残留删回执（additive·独立·⛔ 不并 agent orphan_deleted）
        "orphan_scripts_deleted": orphan_scripts_deleted,
        "redundant_removed": redundant_removed,
        "redundant_skipped": redundant_skipped,  # 收编-E：内容!=权威源·保守保留（可观测）
        "cache_cleaned": cache_cleaned,
        "worktrees_cleaned": worktrees_cleaned,
        # 收编-C（EDGE-1）：rmtree 半删失败明细 [(path, 原因)]·回执与磁盘一致（可观测）。
        "cache_partial_failed": [p for p, _ in cache_partial_failed],
        "worktrees_partial_failed": [p for p, _ in worktrees_partial_failed],
    }


# ════════════════════════════════════════════════════════════════════════
# W21-S4（开发仓自愈流程**骨架** · is_self_repo=True · 源=开发位 templates/ 最新 ·
#   RFC v0.7 §1.4 + 第 2 张图 · 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 评审通过 2026-06-05）：
#   把 S1（is_self_repo）+ S2（check_four_symptoms 只读诊断）+ S3（repair_four_treatments
#   处置）按 is_self_repo=True 串成一条**独立新编排**。检查驱动——逐类先查「实际==源」，
#   有病症才处置，相等就不动手；并守开发仓豁免（不装 .qiyi/pack/·不删自家项目级 agent）
#   与源缺失 fail-closed（开发仓源损坏不瞎补·健康报告标红）。
#
#   方案 1（2026-06-05 拍板）：**建编排骨架·暂不接主路径**。
#   ⛔ heal_self_repo 不接 run_repair / main 主路径——现有 STAGE_DEV「全面豁免」主路径
#     （converge_environment / repair_prompts_hook 的 STAGE_DEV 分支）保持原样，主路径
#     语义切换（由全面豁免改为开发仓自愈）归 W21 收尾。本骨架只验「编排 + 豁免 + fail-closed」框架。
#   ⛔ D-A/D-B/D-C 具体收敛动作（agent 同步项目级 / 清全局裸名 / 身份 / 通用规则）归 S6——
#     S4 骨架只验「不删自家项目级 agent」豁免成立·不实现「清全局裸名」具体清理动作。
#
#   源定位（§4.3·复用 converge_source_root）：开发仓跑脚本 → 源 = 仓内 templates/agents/
#     （运行哪份脚本就用哪份源·天然对齐·非 plugin 安装位）。src_agents 可注入隔离（测试 fake 源）。
# ════════════════════════════════════════════════════════════════════════


def _source_missing_failclosed(diagnosis: dict, src_dir: Path,
                               expected_names=None,
                               drift_key="global_agents",
                               names_are_filenames=False) -> dict:
    """W21-S4 源缺失 fail-closed（开发仓源损坏不瞎补·RFC v0.7 §1.4 + UAT AC3）。

    W21-S8 扩展（CR-1·覆盖脚本/memory 类源缺失·参数化 drift_key + names_are_filenames）：
      原默认只覆盖 agent 类（expected_names=AGENT_NAMES·drift_key="global_agents"·{name}.md 拼接）。
      S8 加两参数让同一 fail-closed 机制覆盖脚本/memory 类源缺失（CR-1 遗漏 memory 补齐）——
      **agent 默认行为字节级不变**（drift_key 默认 global_agents·names_are_filenames 默认 False·
      仍 {name}.md 拼接·expected_names 默认 AGENT_NAMES）。

    源缺失即源没了就没有更权威的可依：
      ① 跳过该项（不瞎补·不拿坏/无源覆盖好副本）→ filtered_drift 剔掉源缺失项；
      ② 健康报告标红「源缺失 XX·需人工补」→ report 文案 + red 标记。

    ⚠️ 源缺失是「源」的独立属性·不依赖漂移诊断（治根 AC3 集成失败教训）：
      _detect_drift / _detect_drift_by_filename 内 _content_drifted 对源不可读/缺失走 fail-safe
      返 False（不判漂移·保护 > 修漂移）→ 源缺失的项**不会**进 diagnosis.drift·只看 drift
      清单永远漏检源缺失。故本函数对 expected_names（该有的全集）**直接查源是否在**·与 drift 清单解耦：
        - missing = expected_names 里源文件缺失的 + drift 清单里源缺失的（并集去重·覆盖全部）；
        - filtered_drift = drift 清单里源**存在**的（交 repair 处置的只剩有源的）。

    输入：
      - diagnosis：check_four_symptoms 诊断 dict（取 drift.<drift_key> 漂移清单核源是否在）；
      - src_dir：源目录（agent=templates/agents/·脚本=templates/scripts/·memory=templates/memory/）；
      - expected_names=None → 默认 AGENT_NAMES（agent 全集）。脚本/memory 类显式注入
        SCRIPT_DRIFT_NAMES / MEMORY_DRIFT_NAMES（全文件名·配 names_are_filenames=True）；
      - drift_key="global_agents" → 读 diagnosis.drift 的哪个子类（agent=global_agents·
        脚本=scripts·memory=memory·W21-S8）；
      - names_are_filenames=False → expected_names 是否已为全文件名（agent 类 False·逐名拼 {name}.md；
        脚本/memory 类 True·expected_names 即全文件名·不拼接·W21-S8 脚本 .py 适配·CR-1）。

    返回 dict（可观测）：
      - missing        : list[str]（源缺失的文件名·源损坏·需人工补）；
      - filtered_drift : list[str]（过滤后的漂移清单·剔掉源缺失项·交 repair 的只剩有源的）；
      - report         : str（标红文案·含「源缺失 XX·需人工补」）；
      - red            : bool（有源缺失即 True·健康报告标红口径）。
    fail-safe：源文件 .is_file() 探测·OSError 按缺失处理（保护·不拿不可读源覆盖好副本）。
    跨平台：全程 Path API·无硬编码路径。
    """
    src = Path(src_dir)
    names = AGENT_NAMES if expected_names is None else expected_names
    drift = list(diagnosis.get("drift", {}).get(drift_key, []))

    def _src_present(fname: str) -> bool:
        try:
            return (src / fname).is_file()
        except OSError:
            return False  # 不可读按缺失处理（保护·不瞎补）

    # expected 全集对应的文件名：agent 类拼 {name}.md（默认）；脚本/memory 类 names 已是全文件名（不拼·CR-1）。
    expected_fnames = (list(names) if names_are_filenames
                       else [f"{n}.md" for n in names])

    # filtered_drift：drift 清单里源存在的（交 repair 的只剩有源的·源缺失项剔掉）
    filtered = [fname for fname in drift if _src_present(fname)]

    # missing：expected 全集源缺失 ∪ drift 清单里源缺失（并集·覆盖全部源缺失·去重保序）
    missing = []
    seen = set()
    for fname in expected_fnames + drift:
        if fname in seen:
            continue
        seen.add(fname)
        if not _src_present(fname):
            missing.append(fname)

    red = len(missing) > 0
    if red:
        report = ("开发仓源缺失 " + ", ".join(sorted(missing))
                  + "·需人工补（开发位 templates/ 是权威源·无更权威可依·已跳过不瞎补）")
    else:
        report = "开发仓源齐备（无源缺失）"
    return {
        "missing": missing,
        "filtered_drift": filtered,
        "report": report,
        "red": red,
    }


# ════════════════════════════════════════════════════════════════════════
# W27-S1（DP5/M4·DR11 advice 扩到 check 输出可见）：豁免建议文案共享 helper——
#   heal_self_repo（heal 路径·原有）与 main check 输出层（新接线）共用同一文案源（单源防漂移）。
# ════════════════════════════════════════════════════════════════════════

def _self_repo_claude_md_advice(project_root) -> tuple:
    """DR11 §3 豁免建议文案 (status, advice)——heal 路径与 check 输出层共用（W27-S1-DP5）。

    只读检查（check_claude_md 项目级·绝不改字节）：核实项目级 CLAUDE.md §3 现状·据现状给建议
    （齐→提示无需动·缺/漂移→提示缺什么 + 须用户手工确认后才执行收敛）。
    """
    _proj_cm = check_claude_md(Path(project_root))  # 只读 check·绝不改字节（DR11 暴露现状·守红线）
    _cm_status = _proj_cm.get("status", "unknown")
    if _cm_status == "ok":
        _cm_advice = ("开发仓项目级 CLAUDE.md §3 现状=ok（研发流程段齐全）·无需动手。"
                      "（DR11：开发仓豁免自动收敛·此为只读暴露·绝不自动改手写文件）")
    else:
        _cm_advice = (f"开发仓项目级 CLAUDE.md §3 现状={_cm_status}（{_proj_cm.get('detail', '')}）·"
                      f"建议：经用户手工确认后再补 §3 研发流程段（如需收敛跑 converge_claude_md_section）。"
                      f"⛔ skill 绝不自动改开发仓手写 CLAUDE.md——须用户手工确认后才动（守红线）。")
    return _cm_status, _cm_advice


_PACK_SELF_REPO_ADVICE = (
    "开发仓 pack 豁免（self-repo exempt）：pack 模板源在 templates/pack/（正本）·"
    "绝不装 .qiyi/pack/ 副本（装副本反成冗余漂移源·污染 git）。"
    "（DR11：开发仓豁免可见·此为只读暴露·业务仓才装/清 .qiyi/pack·开发仓无存量可清）")

_PACK_BIZ_ADVICE = (
    "业务项目 pack 退役态（P25/DR1）：读 plugin 正本 templates/pack/·不装 .qiyi/pack/ 副本·"
    "存量副本由 repair/auto-heal 的 repair_pack 主动清（W27-S1/DR11：check 模式只读可见·"
    "如有存量建议跑 auto-heal 收敛）")


def _pack_advice_text(project_root) -> str:
    """DR11 pack 豁免/退役态建议文案——heal 路径与 check 输出层共用（W27-S1-DP5）。"""
    if is_self_repo(Path(project_root)):
        return _PACK_SELF_REPO_ADVICE
    return _PACK_BIZ_ADVICE


def report_claude_md_exempt(project_root) -> dict:
    """W27-S1（DP5/M4）：claude_md_exempt 现状只读报告（DR11 advice 扩到 check 输出可见）。

    原 advice 仅 heal 路径有（heal_self_repo 回执·跑写模式才看得到）——本函数让 `--mode check`
    输出层同样可见豁免现状+建议（只读·绝不动手）：
      - 开发仓（is_self_repo=True）→ exempt=True + §3 豁免现状 advice（与 heal 同款文案·单源）；
      - 业务项目 → exempt=False + advice 说明 §3 走 usage 收敛非豁免（check 只读不动）。
    """
    pr = Path(project_root)
    if is_self_repo(pr):
        status, advice = _self_repo_claude_md_advice(pr)
        return {
            "exempt": True,
            "reason": ("is_self_repo=True 开发仓自指 → §3 段收敛豁免（不调 converge_claude_md_section·"
                       "开发仓 CLAUDE.md 是手写工作副本·收敛污染 dogfood·对齐 run_repair 开发态豁免）"),
            "advice": advice,
            "claude_md_status": status,
            "item": "CLAUDE.md",
            "status": "ok",
        }
    return {
        "exempt": False,
        "reason": "业务项目无开发仓豁免（is_self_repo=False）·§3 段走 usage 收敛非豁免",
        "advice": ("业务项目 §3 段由 repair/auto-heal 收敛（converge_claude_md_section·usage-mode "
                   "自动收敛）·check 模式只读不动·如 §3 缺/漂移建议跑 auto-heal 收敛"),
        "claude_md_status": check_claude_md(pr).get("status", "unknown"),
        "item": "CLAUDE.md",
        "status": "ok",
    }


def heal_self_repo(project_root, src_agents=None,
                   agents_target=None, current_version=None,
                   plugin_root=None,
                   src_scripts=None, src_memory=None,
                   scripts_target=None, memory_target=None,
                   global_yaml_target=None, global_yaml_tpl=None,
                   common_rules_target=None, src_common_rules=None) -> dict:
    """W21-S4 开发仓自愈编排（is_self_repo=True·源=开发位 templates/ 最新）。

    W21-FINISH-S1（收尾接线 Step1·补 S6 基线收敛·仍 leaf 不接 run_repair/main 主路径）：
      在 repair_four_treatments 之后、check_pack 之前·按顺序串入 S6 五函数 + §3 处置——
        S6-1 converge_agents_to_project（agent 同步到**项目级** .claude/agents/·CC 项目级优先）；
        S6-2 _clean_global_bare_agents（清**全局**裸名·⚠️ 顺序铁律：必在 S6-1 之后·先建项目级
             全 MANAGED 兜底再清全局·否则两头都没=5/28 雷；且与 S6-1 **src 同源**·否则前置②核实永不过）；
        S6-3 _clean_project_user_yaml（清项目级 .qiyi/user.yaml 身份残留·D-B）；
        S6-4 _ensure_global_yaml_single_point（全局 global.yaml 在则不动·缺则装·D-B 身份单点）；
        S6-5 converge_common_rules_global（3 通用规则收敛全局单点·D-C）；
        §3 开发仓豁免（盲区②·关键）：heal_self_repo 恒 is_self_repo=True →**绝不**收敛开发仓
             自己的项目 CLAUDE.md §3 段（开发仓 CLAUDE.md 是手写工作副本·收敛会污染 dogfood）。
             对齐 run_repair 的 `if _is_usage_mode(pr)` 才收敛 §3 的开发态豁免语义——本编排不调
             converge_claude_md_section·回执标 claude_md_exempt（可观测留痕）。

    串 S1+S2+S3（独立新编排·⛔ 不接 run_repair/main 主路径·见上模块注释）：
      1. is_self_repo guard（D-E 哨兵三判据·非开发仓直接 not_self_repo 不动手·保护）；
      2. check_four_symptoms 只读诊断（S2·逐类查实际==源·项目级 + 全局级两处）；
      3. _source_missing_failclosed（源缺失 fail-closed·剔掉源缺失项·标红需人工补）；
      4. repair_four_treatments 处置过滤后的诊断（S3·有病症才处置·相等即 no-op 幂等）；
      5. check_pack 豁免（复用 W19 report-only·is_self_repo=True → 不装 .qiyi/pack/·AC4）。

    豁免（开发仓自愈核心契约）：
      - 不装 .qiyi/pack/（AC4·走 check_pack 既有 SELF_REPO_EXEMPT_MSG report-only）；
      - 不删自家项目级 qiyi-* agent（AC5·repair_four_treatments 的废弃残留删只动**全局** denylist
        内副本·项目级自家 agent 不在删除目标·AC5「清全局裸名」具体清理归 S6·骨架只验豁免成立）。

    检查驱动幂等（AC2）：逐类先查实际==源（diagnosis 空）→ repair 无东西可改 → 无修复回执 →
      changed=False·重复跑全局副本字节级不变。

    参数（均可注入隔离·测试 tmp_path）：
      - project_root：被检开发仓根（is_self_repo 判定锚 + 项目级扫描位）；
      - src_agents=None → converge_source_root()/agents（开发仓=仓内 templates/agents·§4.3·
        运行哪份脚本就用哪份源·非 plugin 安装位·AC1）；
      - agents_target=None → _global_agents_dir()（全局 agent 扫描位 + 收敛目标·QIYI_AGENTS_TARGET 可注入）；
      - current_version → 当前 plugin 版本（传 check_four_symptoms 排当前版·堆积诊断保护）；
      - plugin_root → 透传（骨架预留·当前不参与 STAGE 分流·主路径切换归 W21 收尾）；
      - src_scripts=None → converge_source_root()/scripts（W21-FINISH-S0·脚本类漂移收敛源·
        开发仓=仓内 templates/scripts·透传 check/repair）；
      - src_memory=None  → converge_source_root()/memory（W21-FINISH-S0·memory 类漂移收敛源）；
      - scripts_target=None → _global_scripts_dir()（~/.claude/scripts/·脚本全局扫描/
        收敛位·走 _home 可隔离·测试注入 tmp_path）；
      - memory_target=None  → _rfc_traps_memory_target().parent（~/.claude/memory/·memory 全局扫描/
        收敛位·走 _home 可隔离·测试注入 tmp_path）；
      - global_yaml_target=None → _global_yaml_path()（~/.claude/qiyi-aicoder-env/global.yaml·S6-4
        身份单点目标·走 _home 可隔离·测试注入 tmp_path）；
      - global_yaml_tpl=None → converge_source_root()/global.tmpl.yaml（S6-4 身份单点 tpl 源·
        缺则装据此装·测试注入隔离 tpl）；
      - common_rules_target=None → _global_common_rules_dir()（~/.claude/qiyi-aicoder-env/common-rules/·
        S6-5 通用规则全局单点目标·走 _home 可隔离·测试注入 tmp_path）；
      - src_common_rules=None → converge_source_root()/pack（S6-5 通用规则源·3 规则与 pack
        模板同目录·测试注入隔离源）。

    W21-FINISH-S0（收尾接线 Step0·删 W12 install-if-missing 前置）：
      旧版构造 filtered_diagnosis 时把 drift **整个替换**成只剩 global_agents → check 已诊断的
      scripts/memory 漂移被丢 → repair 无 scripts/memory 诊断可处置 → scripts/memory 漂移永不收敛。
      本版透传 scripts/memory src/target 给 check（让漂移被诊断）+ 保留 scripts/memory 子键（各跑
      源缺失 fail-closed 剔源缺失项后放进 filtered_diagnosis.drift.scripts/memory）+ 透传给 repair
      （真收敛）。边界（_content_drifted L286「落位缺失但源在=漂移」）→ scripts/memory 全局副本缺失
      时·只要源在·走「缺→装」首装（删 W12 install-if-missing 不丢首装能力·测试钉死）。

    返回 dict（编排回执·可观测）：
      - is_self_repo  : bool（开发仓识别结果·False 时其余字段为骨架空壳·not_self_repo=True）；
      - source_root   : str（比对基准·开发位 templates/agents·AC1 核验非 plugin）；
      - diagnosis     : check_four_symptoms 原始诊断 dict（四病症·只读·AC1 据源判漂移）；
      - source_missing: agent 类 _source_missing_failclosed 回执（missing/report/red·AC3）；
      - source_missing_scripts : 脚本类源缺失回执（W21-FINISH-S0·missing/filtered_drift/report/red）；
      - source_missing_memory  : memory 类源缺失回执（W21-FINISH-S0）；
      - treatment     : repair_four_treatments 处置回执（过滤源缺失后处置·含 script_drift_converged/
        memory_drift_converged·AC2 no-op/AC3 跳过）；
      - pack       : check_pack 回执（AC4·SELF_REPO_EXEMPT_MSG report-only）；
      - agent_project_synced  : converge_agents_to_project 回执（S6-1·repaired/skipped/failsafe）；
      - global_bare_cleaned   : _clean_global_bare_agents 回执（S6-2·cleaned/gated/gate_reason·
        双前置 fail-closed 拦下即 gated=True·cleaned 空）；
      - user_yaml_cleaned     : _clean_project_user_yaml 回执（S6-3·cleaned）；
      - global_yaml_ensured   : _ensure_global_yaml_single_point 回执（S6-4·installed/failsafe）；
      - common_rules_converged: converge_common_rules_global 回执（S6-5·repaired/skipped/failsafe）；
      - claude_md_exempt      : §3 开发仓豁免留痕 {exempt:True, reason}（盲区②·恒豁免·不收敛
        开发仓自己 §3·对齐 run_repair 开发态豁免）；
      - health        : {"red": bool}（agent/scripts/memory 任一源缺失即标红·AC3 健康报告口径·
        S6 的 gated/failsafe 不进 health.red·沿用既有源缺失口径）；
      - changed       : bool（本次是否真处置·含 scripts/memory 收敛 + S6 真动手·检查驱动 no-op 口径）。
    跨平台：全程 Path API·HOME 走 _home()·无硬编码绝对家目录前缀。
    """
    pr = Path(project_root)
    src = (Path(src_agents) if src_agents is not None
           else (converge_source_root() / "agents"))
    glob_agents = (Path(agents_target) if agents_target is not None
                   else _global_agents_dir())
    # W21-FINISH-S0 脚本/memory 源 + 全局扫描位（均可注入隔离·默认透传 None → check/repair 走既有默认）。
    #   开发仓源 = 仓内 templates/scripts、templates/memory（运行哪份脚本就用哪份源·§4.3）。
    src_scripts_dir = (Path(src_scripts) if src_scripts is not None
                       else (converge_source_root() / "scripts"))
    src_memory_dir = (Path(src_memory) if src_memory is not None
                      else (converge_source_root() / "memory"))
    scripts_glob = (Path(scripts_target) if scripts_target is not None
                    else _global_scripts_dir())
    memory_glob = (Path(memory_target) if memory_target is not None
                   else _rfc_traps_memory_target().parent)
    # W21-FINISH-S1 S6 seams（身份 / 通用规则全局位 + 源·均可注入隔离·默认走既有默认·零破坏）：
    #   S6-1/S6-2 agent 项目级同步 / 清全局裸名复用上方 src（同源·顺序铁律）+ glob_agents；
    #   S6-3 项目级 user.yaml（_user_yaml_path(pr)·内部解析·无全局位参数）；
    #   S6-4/S6-5 身份单点 + 通用规则全局位/源（下方默认 None → 各函数走自身默认 _global_yaml_path /
    #     converge_source_root()/global.tmpl.yaml / _global_common_rules_dir / converge_source_root()/pack）。
    glob_yaml_tgt = global_yaml_target  # None → _ensure_global_yaml_single_point 走默认
    glob_yaml_tpl = global_yaml_tpl     # None → 默认 templates/global.tmpl.yaml
    common_rules_tgt = common_rules_target  # None → converge_common_rules_global 走默认
    src_common = src_common_rules           # None → 默认 templates/pack/

    # ── 1. is_self_repo guard（非开发仓不动手·保护·骨架前置）──────────────────────
    self_repo = is_self_repo(pr)
    if not self_repo:
        # 骨架保护：非开发仓走 not_self_repo 空壳（业务项目自愈归 S5·本编排不处置）
        _fc_empty = {"missing": [], "filtered_drift": [],
                     "report": "非开发仓·heal_self_repo 不处置（业务项目走 S5）",
                     "red": False}
        return {
            "is_self_repo": False,
            "not_self_repo": True,
            "source_root": str(src),
            "diagnosis": {},
            "source_missing": dict(_fc_empty),
            # W21-FINISH-S0：scripts/memory 源缺失回执（空壳·非开发仓不诊断）
            "source_missing_scripts": dict(_fc_empty),
            "source_missing_memory": dict(_fc_empty),
            # W21-FINISH-S1 S6 空壳（非开发仓不收敛·结构补全防 KeyError·零破坏）
            "agent_project_synced": {"repaired": [], "skipped": [], "failsafe": False},
            "global_bare_cleaned": {"cleaned": [], "gated": True,
                                    "gate_reason": "非开发仓·S6 不处置", "gate_level": "INFO"},
            "user_yaml_cleaned": {"cleaned": []},
            "global_yaml_ensured": {"installed": False, "failsafe": False},
            "common_rules_converged": {"repaired": [], "skipped": [], "failsafe": False},
            "claude_md_exempt": {"exempt": True,
                                 "reason": "非开发仓·heal_self_repo 不处置（§3 不触碰）"},
            "treatment": {"drift_converged": [], "script_drift_converged": [],
                          "memory_drift_converged": [], "orphan_deleted": [],
                          "redundant_removed": [], "cache_cleaned": [],
                          "worktrees_cleaned": []},
            "pack": check_pack(pr),
            "health": {"red": False},
            "changed": False,
        }

    # ── 2. S2 只读诊断（逐类查实际==源·项目级 + 全局级两处·透传 scripts/memory src/target）──
    #   W21-FINISH-S0：透传 scripts/memory 的 src/target → 让 scripts/memory 漂移也被诊断
    #   （否则 check 走默认真实 ~/.claude·测试无法隔离；生产默认即真实位·天然对齐）。
    diagnosis = check_four_symptoms(
        pr, src_agents=src, agents_target=glob_agents,
        current_version=current_version,
        src_scripts=src_scripts_dir, src_memory=src_memory_dir,
        scripts_target=scripts_glob, memory_target=memory_glob)

    # ── 3. 源缺失 fail-closed（开发仓源损坏不瞎补·剔掉源缺失项·标红·AC3）──────────
    #   agent 类（默认 expected_names=AGENT_NAMES·drift_key=global_agents·{name}.md 拼接）。
    fc = _source_missing_failclosed(diagnosis, src)
    # W21-FINISH-S0：scripts/memory 各跑一次源缺失 fail-closed（CR-1 参数化·全文件名模式）。
    fc_scripts = _source_missing_failclosed(
        diagnosis, src_scripts_dir, expected_names=SCRIPT_DRIFT_NAMES,
        drift_key="scripts", names_are_filenames=True)
    fc_memory = _source_missing_failclosed(
        diagnosis, src_memory_dir, expected_names=MEMORY_DRIFT_NAMES,
        drift_key="memory", names_are_filenames=True)

    # 过滤后的诊断：保留 scripts/memory 子键（W21-FINISH-S0·不再整个替换成只剩 global_agents）。
    #   各类漂移清单剔掉源缺失项（交 S3 处置的只剩有源的·不瞎补无源项·fail-closed）。
    filtered_diagnosis = dict(diagnosis)
    filtered_diagnosis["drift"] = {
        "global_agents": list(fc["filtered_drift"]),
        "scripts": list(fc_scripts["filtered_drift"]),
        "memory": list(fc_memory["filtered_drift"]),
    }

    # ── 4. S3 处置（有病症才处置·相等即 no-op 幂等·AC2·透传 scripts/memory src/target）──
    #   废弃残留删只动**全局** glob_agents 内 denylist 副本（项目级自家 agent 不在目标·AC5 豁免）。
    #   W21-FINISH-S0：透传 scripts/memory src/target → scripts/memory 漂移真收敛（缺→装 / 旧→覆盖）。
    treatment = repair_four_treatments(
        filtered_diagnosis, global_agents_dir=glob_agents, src_agents_dir=src,
        src_scripts=src_scripts_dir, src_memory=src_memory_dir,
        scripts_target=scripts_glob, memory_target=memory_glob)

    # ── 4.5 S6 基线收敛（W21-FINISH-S1·D-A/D-B/D-C·开发仓侧逐类·串在 four_treatments 后、
    #        pack 前·RFC §1.4）。复用 S6 五函数·⛔ 不重造收敛/删除/诊断逻辑。──────────────
    #
    #   ⚠️⚠️ 顺序铁律（5/28 误删雷核心·任务精确要求）：
    #     S6-1 converge_agents_to_project **先**（建项目级全 MANAGED 兜底）；
    #     S6-2 _clean_global_bare_agents **后**（再清全局裸名·内部双前置 fail-closed 守门）。
    #     且 S6-1/S6-2 **src 必须同源**（都用上方 `src` = converge_source_root()/agents·或注入值）——
    #     _clean 前置② `_project_agents_installed(pr, src)` 核实用的源·必须 == converge 装的源·
    #     否则核实门用的源和装的源不一致 → 永不放行清全局（或误删）。本编排两者同传 src·铁律满足。
    #   S6-2 内部已有双前置 fail-closed（is_self_repo + _project_agents_installed）——本编排是
    #     leaf·不在调用层重复守门（信任 S6-2 内部门）：双前置满足→清·不满足→gated 不清（保护>收敛）。
    agent_project_synced = converge_agents_to_project(pr, src_agents=src)
    global_bare_cleaned = _clean_global_bare_agents(
        pr, global_agents_dir=glob_agents, src_agents=src, plugin_root=plugin_root)
    # S6-3 清项目级 .qiyi/user.yaml 身份残留（D-B·身份只留全局一份）。
    user_yaml_cleaned = _clean_project_user_yaml(pr)
    # S6-4 全局 global.yaml 在则不动·缺则装（D-B 身份单点·可注入隔离 target/tpl）。
    global_yaml_ensured = _ensure_global_yaml_single_point(
        global_yaml=glob_yaml_tgt, tpl_src=glob_yaml_tpl)
    # S6-5 3 通用规则收敛全局单点（D-C·内容全项目相同·可注入隔离 target/src）。
    common_rules_converged = converge_common_rules_global(
        global_target=common_rules_tgt, src_rules=src_common)

    # ── §3 开发仓豁免（盲区②·关键）：heal_self_repo 恒 is_self_repo=True（已过 step1 guard）→
    #    **绝不**收敛开发仓自己的项目 CLAUDE.md §3 段（开发仓 CLAUDE.md 是手写工作副本·收敛会
    #    污染 dogfood）。对齐 run_repair 的 `if _is_usage_mode(pr)` 才收敛 §3 的开发态豁免语义——
    #    本编排**不调** converge_claude_md_section·仅留 exempt 回执（可观测·开发仓自己 §3 字节不变）。
    #
    #    W26-S5（DR11=A·RFC §1.6.3.2）：原静默 exempt 改「暴露现状 + 给自愈建议」——exempt 保持
    #      True（仍**绝不**自动收敛·守「skill 绝不自动改开发仓手写文件」红线）·但 advice 非空把
    #      「§3 段是否齐 / 缺什么 / 怎么补」暴露给用户·明文「用户手工确认后才动」（可见 ≠ 自动动手）。
    #    暴露用只读检查（check_claude_md 项目级·绝不改字节）：核实项目级 CLAUDE.md §3 现状·
    #      据现状给建议（齐→提示无需动·缺/漂移→提示缺什么 + 须用户手工确认后才执行收敛）。
    #    W27-S1（DP5/M4）：advice 文案抽共享 helper _self_repo_claude_md_advice——heal 路径与
    #      main check 输出层（report_claude_md_exempt）共用同一文案源（单源防漂移·文案不变）。
    _cm_status, _cm_advice = _self_repo_claude_md_advice(pr)
    claude_md_exempt = {
        "exempt": True,
        "reason": ("is_self_repo=True 开发仓自指 → §3 段收敛豁免（不调 converge_claude_md_section·"
                   "开发仓 CLAUDE.md 是手写工作副本·收敛污染 dogfood·对齐 run_repair 开发态豁免）"),
        # W26-S5 DR11：暴露现状 + 给建议（advice 非空·原静默→可见）·明文「用户手工确认后才动」。
        "advice": _cm_advice,
        "claude_md_status": _cm_status,
        "item": "CLAUDE.md",
        "status": "ok",
    }

    # ── 5. pack 豁免（复用 W19 check_pack report-only·不装 .qiyi/pack/·AC4）──
    #    W26-S5（DR11=A）：pack 豁免同改「暴露现状 + 给自愈建议」——check_pack 在开发仓 report-only
    #      exempt（不装 .qiyi/pack/·绝不碰 templates/pack/ 源）·此处补 advice 把豁免现状暴露可见·
    #      明文开发仓 pack 源在 templates/pack/、绝不装副本（可见 ≠ 自动动手·与 §3 对称）。
    #    W27-S1（DP5/M4）：advice 文案抽共享常量 _PACK_SELF_REPO_ADVICE（经 _pack_advice_text）——
    #      heal 路径与 main check 输出层共用同一文案源（单源防漂移·文案不变）。
    pack = check_pack(pr)
    pack = dict(pack)  # 不就地改 check_pack 返回（保 check 侧纯净）
    pack["advice"] = _pack_advice_text(pr)

    # changed 口径（检查驱动 no-op）：four_treatments 任一处置清单非空 **或** S6 真动手（任一收敛/
    #   清理动作非空）即本次真动手。
    #   W21-FINISH-S0：纳入 scripts/memory 收敛清单（缺→装 / 旧→覆盖也算真动手）。
    #   W21-FINISH-S1：纳入 S6 真动手——agent 项目级同步 / 清全局裸名 / 清项目级身份 / 装全局身份 /
    #     收敛通用规则 任一非空。§3 豁免是 skip·不算真动手（不进 changed）。
    changed = (
        any(bool(treatment.get(k)) for k in (
            "drift_converged", "script_drift_converged", "memory_drift_converged",
            "orphan_deleted", "redundant_removed", "cache_cleaned",
            "worktrees_cleaned"))
        or bool(agent_project_synced.get("repaired"))
        or bool(global_bare_cleaned.get("cleaned"))
        or bool(user_yaml_cleaned.get("cleaned"))
        or bool(global_yaml_ensured.get("installed"))
        or bool(common_rules_converged.get("repaired"))
    )

    # health.red 口径（AC3）：agent / scripts / memory 任一源缺失即标红（可观测·需人工补）。
    #   W21-FINISH-S1：health.red **沿用**既有源缺失口径——S6 的 gated/failsafe（保护性跳过·非
    #     源损坏）不进 health.red（gated 是「设计上安全跳过」·不是「源坏需人工」·语义不同）。
    health_red = bool(fc["red"] or fc_scripts["red"] or fc_memory["red"])

    # W21-FINISH-S3：合成 agent_hook 供主路径适配层（开发仓 agent 走**项目级**·STAGE_DEV 语义·
    #   全局 check 不适用——agent_project_synced 装项目级 + global_bare_cleaned 清全局裸名即正确态·
    #   stage=STAGE_DEV（适配层据此跳过「全局 check_prompts_hook 复检」下调·开发仓全局缺 agent 是
    #   正确态非缺陷·agents 在项目级）。repaired 并 agent_project_synced·cleaned 并清裸名）。
    #
    #   【F8 round2 修·MED·与 F3 同类「不静默吞 fail-closed」】原 status 硬编码 "ok"·吞两类信号：
    #     - converge_agents_to_project.failsafe（源目录不可解析·项目级 agent 没装上·**源坏**）→ 应升 status；
    #     - _clean_global_bare_agents 的 gate_level=="WARN"（源不全疑似 botched checkout·光跑 converge
    #       也建不出·得先修源·docstring L2236）→ 应 surface（维护者看 prompts_hook=ok 看不到 agent 源坏）。
    #   修：status 据 agent_project_synced.status（failsafe→_worst_status 当 broken 级·源坏升 status）+
    #     global_bare_cleaned.gate_level==WARN（botched checkout→broken·surface）。
    #     ⚠️ gated 但 gate_level=INFO（业务项目识别 / 项目级尚未 converge·**设计安全跳过**·非源坏）→
    #       **不升 status**（保持 ok·gated 是设计上安全跳过·与 health.red「源坏需人工」语义不同·
    #       与 W21-FINISH-S1 health.red 口径一致：gated/INFO 不进红·只 WARN/failsafe 这类「源坏」surface）。
    _aps_status = agent_project_synced.get("status")  # "failsafe"=源坏没装上（_worst_status 升）
    _gbc_level = global_bare_cleaned.get("gate_level", "OK")
    # WARN=源不全 botched checkout（源坏·需人工修源）→ 升 broken·surface；OK/INFO→不升（设计安全跳过）。
    _gbc_status = "broken" if _gbc_level == "WARN" else "ok"
    _agent_hook_status = _worst_status("ok", _aps_status, _gbc_status)
    _ah_detail = (f"开发仓 agent 走项目级（stage={STAGE_DEV}）：项目级同步 "
                  f"{len(agent_project_synced.get('repaired', []))}·清全局裸名 "
                  f"{len(global_bare_cleaned.get('cleaned', []))}（全局缺 agent 是开发仓正确态·"
                  f"agents 在项目级·CC 项目级优先）")
    # 源坏信号并入 detail（可观测·维护者看得到「agent 源坏 / 全局清理 WARN-gated」非沉默 ok）
    if _aps_status and _aps_status != "ok":
        _ah_detail += f"；⚠️ agent 项目级同步 {_aps_status}（源坏没装上·需人工补 templates/agents）"
    if _gbc_level == "WARN":
        _ah_detail += f"；⚠️ 全局裸名清理 WARN-gated：{global_bare_cleaned.get('gate_reason', '')}"
    agent_hook = {
        "item": "prompts_hook",
        "status": _agent_hook_status,
        "detail": _ah_detail,
        "fix": "",
        "repairable": _agent_hook_status == "ok",  # 源坏非自愈可修（需人工补源）
        "stage": STAGE_DEV,
        "deleted": list(global_bare_cleaned.get("cleaned", [])),  # 清全局裸名（解遮蔽）
        "cleaned": [],
        "repaired": (agent_project_synced.get("repaired") or [None])[0]
        if agent_project_synced.get("repaired") else None,
    }
    return {
        "is_self_repo": True,
        "not_self_repo": False,
        "source_root": str(src),
        "diagnosis": diagnosis,
        "source_missing": fc,
        # W21-FINISH-S0：scripts/memory 源缺失回执纳入（可观测·source_missing 三类并列）
        "source_missing_scripts": fc_scripts,
        "source_missing_memory": fc_memory,
        "treatment": treatment,
        # W21-FINISH-S3：agent_hook 合成回执（主路径适配层映射 prompts_hook·stage=DEV 跳过全局复检）
        "agent_hook": agent_hook,
        # W21-FINISH-S1 S6 基线收敛回执（可观测·别撞既有键）
        "agent_project_synced": agent_project_synced,
        "global_bare_cleaned": global_bare_cleaned,
        "user_yaml_cleaned": user_yaml_cleaned,
        "global_yaml_ensured": global_yaml_ensured,
        "common_rules_converged": common_rules_converged,
        "claude_md_exempt": claude_md_exempt,
        "pack": pack,
        "health": {"red": health_red},
        "changed": changed,
    }


# ════════════════════════════════════════════════════════════════════════
# W21-S5（业务项目自愈流程**骨架** · is_self_repo=False · 源=plugin 安装位 ·
#   RFC v0.7 §1.5 + 第 3 张图 · 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 评审通过 2026-06-05）：
#   与 heal_self_repo 对称（is_self_repo=False 分支）——把 S1（is_self_repo）+ S2
#   （check_four_symptoms 只读诊断）+ S3（repair_four_treatments 处置）按 is_self_repo=False
#   串成一条**独立新编排**，源=plugin 安装位（随版本），并做业务项目专属动作。
#
#   §1.5 业务项目逐类业务逻辑（plugin 安装位就是权威源）：
#     - agent：① 项目内 .claude/agents/ qiyi-* = 遮蔽残留 → 删（业务项目该走 plugin·AC2）；
#              ② 全局 ~/.claude/agents/ qiyi-* = 挡 plugin 的旧副本 → 删（回 plugin 原生·AC3）。
#       ⚠️ agent 类业务=**删**（回 plugin 原生）·非「漂移→覆盖」（覆盖是开发仓 / 脚本memory类语义）。
#       故本编排过滤掉 drift.global_agents 不交 repair_four_treatments 收敛（agent 走删除·AC2/AC3）。
#     - 脚本/memory/通用规则：SHA-256 != plugin 源 → 覆盖（走 repair_four_treatments 漂移/冗余处置·
#       但 agent 漂移已过滤·只剩非 agent 类）。⚠️ AC5（脚本/memory/规则漂移完整诊断）归 S8·骨架不做。
#     - 身份：查全局 global.yaml（骨架不做·归 S6/S8）。
#     - 项目模板：缺装 → 装项目实例（复用 converge_pack 使用态分支·AC4）。
#
#   方案 1（2026-06-05 拍板）：**建编排骨架·暂不接主路径**。
#   ⛔ heal_business_project 不接 run_repair / main 主路径——主路径语义切换归 W21 收尾。
#   ⛔ AC5（脚本/memory/规则漂移→需扩 S2 诊断）归 S8·骨架只做 AC1-AC4。
#
#   源定位（§1.2 / §4.3·复用 converge_source_root）：业务项目跑 plugin 安装位脚本 → 源 =
#     plugin 安装位 templates/agents/（运行哪份脚本就用哪份源·天然对齐·非开发位 templates）。
#     src_agents 可注入隔离（测试 fake plugin 源·区分 plugin 安装位 vs 开发位 templates·AC1）。
# ════════════════════════════════════════════════════════════════════════


def _dr12_plugin_guidance(plugin_root) -> dict:
    """DR12 ①②③（RFC §3.9）：确认 plugin 形态 + 引导安装 + 检查 agent 安装且生效（只产可观测回执）.

    业务仓 agent 统一 plugin 级目标态的前置——plugin 原生 agents/ 是 STAGE_USAGE_NEW 目标态的前提。
    本 helper **只读判定 + 产引导回执**（不动手装 plugin / 不改 agent 收敛行为·收敛由四态壳 + stage
    守卫做）·供 heal_business_project 回执可观测（用户看到「plugin 是否安装且原生 agent 生效」）。

    返回 dict：
      - plugin_present(bool)：plugin_root 是否给定且是有效目录（① 确认有无 plugin）；
      - native_effective(bool)：plugin 是否有原生 agents/（③ 检查 agent 安装且生效·plugin 原生为准）；
      - guidance(str)：引导文案——
          plugin 缺 / 无原生 → 引导用户安装 plugin（② 无则引导安装·无原生保留 STAGE_USAGE_OLD fail-safe）；
          plugin 有原生 → 已生效（STAGE_USAGE_NEW 目标态前提满足·先清项目级 → 再清全局级）。
    """
    present = plugin_root is not None and Path(plugin_root).is_dir()
    native = _plugin_has_native_agents(plugin_root)
    if native:
        guidance = ("plugin 已安装且原生 agent 生效（STAGE_USAGE_NEW 目标态前提满足）：DR12 顺序"
                    "先清项目级遮蔽 → 再清全局级残留·统一 plugin 级")
    elif present:
        guidance = ("plugin 已安装但无原生 agents/（旧装法）：引导用户升级 plugin 到含原生 agent 版本"
                    "（保留 STAGE_USAGE_OLD fail-safe·Step1 copy 全局兜底·不删项目级唯一份）")
    else:
        guidance = ("未检测到 plugin（plugin_root 缺）：引导用户安装 plugin（"
                    "/plugin install qiyi-aicoder-env@qiyi-open）·"
                    "无原生保留 STAGE_USAGE_OLD fail-safe")
    return {
        "plugin_present": present,
        "native_effective": native,
        "guidance": guidance,
    }


def heal_business_project(project_root, src_agents=None, agents_target=None,
                          plugin_root=None, current_version=None,
                          src_pack=None,
                          src_scripts=None, src_memory=None,
                          scripts_target=None, memory_target=None,
                          global_yaml_target=None, global_yaml_tpl=None,
                          common_rules_target=None, src_common_rules=None,
                          claude_md_block_src=None) -> dict:
    """W21-S5 业务项目自愈编排**骨架**（is_self_repo=False·源=plugin 安装位·RFC v0.7 §1.5）。

    与 heal_self_repo 对称（is_self_repo=False 分支）·串 S1+S2+S3+W20+S6+converge_pack
    （独立新编排·⛔ 不接 run_repair/main 主路径·见上区块注释）：
      1. is_self_repo guard（是开发仓 → not_business 空壳不处置·开发仓走 heal_self_repo·保护）；
      2. check_four_symptoms 只读诊断（S2·源=plugin 安装位 src_agents·AC1 据 plugin 源判漂移）；
      3. repair_four_treatments 处置**非 agent 类**病症（漂移/冗余/堆积·agent 漂移已过滤·
         agent 走删除非覆盖·§1.5 agent 类业务=删回 plugin 原生）；
      4. _delete_residual_managed_agents（项目级·AC2·业务项目项目级 qiyi-* 遮蔽残留 → 删·复用 W20）；
      5. _delete_residual_managed_agents（全局级·AC3·全局 qiyi-* 旧副本 → 删回 plugin 原生·复用 W20）；
      6. converge_pack（缺装项目模板实例 → 装·AC4·复用使用态 is_self_repo=False 分支）。

    W21-FINISH-S2（收尾接线 Step2·补 §1.5 身份 + 通用规则 + §3 段收敛·仍 leaf 不接主路径）：
      在 agent 删除之后、与 converge_pack 一并的基线收敛区·按 §1.5 逐类串入 S6 三函数 +
      §3 收敛（对称 heal_self_repo 的 S6·但业务项目语义）——
        S6-3 _clean_project_user_yaml（清项目级 .qiyi/user.yaml 身份残留·D-B·设计判断=做：
             D-B 身份纯全局一致·业务项目恰是 .qiyi/user.yaml 残留主来源·与开发仓侧对称清·
             §1.5 字面只列「查全局缺则装」未明列清项目级·此处对齐 D-B 架构契约做之）；
        S6-4 _ensure_global_yaml_single_point（全局 global.yaml 在则不动·缺则装·D-B 身份单点）；
        S6-5 converge_common_rules_global（3 通用规则收敛全局单点·D-C·内容全项目相同）；
        §3 收敛（⚠️ 与 heal_self_repo 开发仓豁免**相反**·核心差异）：业务项目 CLAUDE.md 是
             skill 装的 → **要收敛** §3 段到 plugin 源（converge_claude_md_section·RFC §1.5
             「项目模板/规则随 plugin 源」）。⛔ 业务项目分支**不带** claude_md_exempt 回执
             （exempt 是开发仓专属语义·业务项目是 converge·硬区分两类·防误把豁免搬来）。

    ⚠️ agent 类业务 = 删（§1.5）·非「漂移→覆盖」：
      drift.global_agents 从交 repair_four_treatments 的诊断里过滤掉（覆盖是开发仓 / 脚本memory类
      语义·业务项目 agent 走删除回 plugin 原生）。S2 原始 diagnosis.drift 保留不动（AC1 据其核源·
      只读诊断不受处置过滤影响）。

    ⚠️ W20 删残留复用（AC2/AC3·_delete_residual_managed_agents）：
      只删 MANAGED_AGENT_NAMES 精确 10 名单（绝不泛删 qiyi-*·别 skill / 用户自建保留·共享命名
      空间保护·W20 簇D 教训）；plugin_root 给定 → 逐 agent 配对「有 plugin 替身才删」（半迁移护栏）。

    ⚠️ ADV-1 fail-closed 闸（round2·HIGH·真删地雷收口·RFC §1.7）：删 agent 前置 = 有 plugin
      原生兜底（删全局/项目副本后 agent 仍从 plugin 原生生效）。无兜底则**根本不调删除**：
        - plugin_root 为 None（plugin 未检测）→ 跳过 agent 删除（语义反·检测失败=最危险·绝不删）；
        - plugin_root 给定但 plugin 无原生 agents/（Step1 copy 态）→ 同样跳过（无替身兜底）。
      ⛔ 不改 W20 _delete_residual_managed_agents 的 None=全删语义（W19/W20 测试依赖它）——
      在本 S5 层 heal_business_project 加闸。treatment_business.agent_treatment_skipped 留痕。

    参数（均可注入隔离·测试 tmp_path）：
      - project_root：被检业务项目根（is_self_repo 判定锚 + 项目级扫描/删除位）；
      - src_agents=None → converge_source_root()/agents（业务=plugin 安装位 templates/agents·
        运行哪份脚本就用哪份源·§4.3·AC1 核验非开发位 templates）；
      - agents_target=None → _global_agents_dir()（全局 agent 扫描位 + 删旧副本目标·AC3）；
      - plugin_root → 透传 _delete_residual_managed_agents（半迁移护栏·有替身才删·W20 簇D）；
      - current_version → 当前 plugin 版本（传 check_four_symptoms 排当前版·堆积诊断保护）；
      - src_pack → 透传 converge_pack（项目模板源·缺装据此装·AC4·测试 fake plugin pack 源）；
      - src_scripts=None → converge_source_root()/scripts（W21-FINISH-S0·脚本类漂移收敛源·
        业务=plugin 安装位 templates/scripts·透传 check/repair）；
      - src_memory=None  → converge_source_root()/memory（W21-FINISH-S0·memory 类漂移收敛源）；
      - scripts_target=None → _global_scripts_dir()（~/.claude/scripts/·脚本全局扫描/
        收敛位·走 _home 可隔离·测试注入 tmp_path）；
      - memory_target=None  → _rfc_traps_memory_target().parent（~/.claude/memory/·memory 全局扫描/
        收敛位·走 _home 可隔离·测试注入 tmp_path）；
      - global_yaml_target=None → _global_yaml_path()（~/.claude/qiyi-aicoder-env/global.yaml·S6-4
        身份单点目标·走 _home 可隔离·测试注入 tmp_path）；
      - global_yaml_tpl=None → converge_source_root()/global.tmpl.yaml（S6-4 身份单点 tpl 源·
        缺则装据此装·测试注入隔离 tpl）；
      - common_rules_target=None → _global_common_rules_dir()（~/.claude/qiyi-aicoder-env/common-rules/·
        S6-5 通用规则全局单点目标·走 _home 可隔离·测试注入 tmp_path）；
      - src_common_rules=None → converge_source_root()/pack（S6-5 通用规则源·3 规则与 pack
        模板同目录·测试注入隔离源）；
      - claude_md_block_src=None → CLAUDE_MD_BLOCK（templates/claude-md-block.md·§3 段收敛源·
        业务项目 CLAUDE.md §3 段收敛到此·测试注入隔离源）。

    W21-FINISH-S0（收尾接线 Step0·删 W12 install-if-missing 前置）：
      旧版构造 filtered_diagnosis 时把 drift **整个替换**成只剩 global_agents=[] → check 已诊断的
      scripts/memory 漂移被丢 → scripts/memory 漂移永不收敛（删 W12 后彻底没人管）。本版透传
      scripts/memory src/target 给 check（让漂移被诊断）+ 保留 scripts/memory 子键（各跑源缺失
      fail-closed 剔源缺失项后放进 filtered_diagnosis.drift.scripts/memory）+ 透传给 repair 收敛。
      ⚠️ agent 类仍清空（global_agents=[]）——agent 走删除回 plugin 原生（§1.5）·非覆盖；
      scripts/memory 类走覆盖收敛（与 agent 不同类语义）。业务项目 scripts/memory 源=plugin·源缺失
      按与 self-repo **对称** fail-closed 处理（plugin 源损坏不瞎补·诚实标注本 Step TDD 设计决策）。

    返回 dict（编排回执·可观测）：
      - is_self_repo       : bool（False=业务项目分支成立·True 时其余为骨架空壳 not_business=True）；
      - not_business       : bool（True=被判开发仓·业务流程不处置·走 heal_self_repo）；
      - source_root        : str（比对基准·plugin 安装位 agents·AC1 核验非开发位 templates）；
      - diagnosis          : check_four_symptoms 原始诊断 dict（四病症·只读·AC1 据源判漂移）；
      - treatment          : repair_four_treatments 处置回执（agent 类漂移已过滤·含 script_drift_
        converged/memory_drift_converged·W21-FINISH-S0 scripts/memory 真收敛）；
      - treatment_business : 业务专属处置回执 {project_agents_deleted, global_agents_deleted,
                             agent_treatment_skipped}（AC2/AC3 + ADV-1 fail-closed 留痕·
                             agent_treatment_skipped=True 表 plugin 无原生兜底·agent 处置跳过需人工）；
      - source_missing_scripts : 脚本类源缺失回执（W21-FINISH-S0·missing/filtered_drift/report/red）；
      - source_missing_memory  : memory 类源缺失回执（W21-FINISH-S0）；
      - pack            : converge_pack 回执（AC4·使用态分支装项目实例·status ok/failsafe）；
      - user_yaml_cleaned     : _clean_project_user_yaml 回执（W21-FINISH-S2·S6-3·cleaned·设计判断=做）；
      - global_yaml_ensured   : _ensure_global_yaml_single_point 回执（W21-FINISH-S2·S6-4·installed/failsafe）；
      - common_rules_converged: converge_common_rules_global 回执（W21-FINISH-S2·S6-5·repaired/skipped/failsafe）；
      - claude_md_converged   : converge_claude_md_section 回执（W21-FINISH-S2·§3 段收敛·repaired/failsafe·
                                ⚠️ 业务项目**收敛** §3·与 heal_self_repo 豁免相反·**无** claude_md_exempt 键）；
      - changed            : bool（本次是否真处置·含 scripts/memory 收敛 + S6 真动手·任一处置清单非空·no-op 口径）。
    跨平台：全程 Path API·HOME 走 _home()·无硬编码绝对家目录前缀。
    """
    pr = Path(project_root)
    src = (Path(src_agents) if src_agents is not None
           else (converge_source_root() / "agents"))
    glob_agents = (Path(agents_target) if agents_target is not None
                   else _global_agents_dir())
    # W21-FINISH-S0 脚本/memory 源 + 全局扫描位（均可注入隔离·默认透传 None → check/repair 走既有默认）。
    #   业务项目源 = plugin 安装位 templates/scripts、templates/memory（运行哪份脚本就用哪份源·§4.3）。
    src_scripts_dir = (Path(src_scripts) if src_scripts is not None
                       else (converge_source_root() / "scripts"))
    src_memory_dir = (Path(src_memory) if src_memory is not None
                      else (converge_source_root() / "memory"))
    scripts_glob = (Path(scripts_target) if scripts_target is not None
                    else _global_scripts_dir())
    memory_glob = (Path(memory_target) if memory_target is not None
                   else _rfc_traps_memory_target().parent)
    # W21-FINISH-S2 S6 seams（身份 / 通用规则全局位 + 源 + §3 段源·均可注入隔离·默认 None →
    #   各函数走自身默认·零破坏）：
    #     S6-3 项目级 user.yaml（_user_yaml_path(pr)·内部解析·无全局位参数·清残留=身份纯全局）；
    #     S6-4/S6-5 身份单点 + 通用规则全局位/源（None → _global_yaml_path / templates/global.tmpl.yaml /
    #       _global_common_rules_dir / converge_source_root()/pack）；
    #     §3 段源（None → CLAUDE_MD_BLOCK·业务项目 CLAUDE.md §3 收敛到此·与开发仓豁免相反）。
    glob_yaml_tgt = global_yaml_target  # None → _ensure_global_yaml_single_point 走默认
    glob_yaml_tpl = global_yaml_tpl     # None → 默认 templates/global.tmpl.yaml
    common_rules_tgt = common_rules_target  # None → converge_common_rules_global 走默认
    src_common = src_common_rules           # None → 默认 templates/pack/
    cmd_block_src = claude_md_block_src      # None → converge_claude_md_section 走默认 CLAUDE_MD_BLOCK

    # ── 1. is_self_repo guard（是开发仓不处置·开发仓走 heal_self_repo·骨架保护前置）─────
    if is_self_repo(pr):
        # 骨架保护：开发仓走 not_business 空壳（开发仓自愈归 S4·本编排不处置·避免误删自家）
        _fc_empty = {"missing": [], "filtered_drift": [],
                     "report": "开发仓·heal_business_project 不处置（开发仓走 S4）",
                     "red": False}
        return {
            "is_self_repo": True,
            "not_business": True,
            "source_root": str(src),
            "diagnosis": {},
            "treatment": {"drift_converged": [], "script_drift_converged": [],
                          "memory_drift_converged": [], "orphan_deleted": [],
                          "redundant_removed": [], "cache_cleaned": [],
                          "worktrees_cleaned": []},
            "treatment_business": {"project_agents_deleted": [],
                                   "global_agents_deleted": [],
                                   "global_orphans_cleaned": [],
                                   "agent_treatment_skipped": False,
                                   "has_plugin_backstop": False},
            # W21-FINISH-S3：agent 四态壳回执空壳（开发仓走 heal_self_repo·本编排不处置·防 KeyError）
            "agent_hook": {"item": "prompts_hook", "status": "ok", "detail": "",
                           "fix": "", "repairable": True, "stage": STAGE_DEV,
                           "deleted": [], "cleaned": [], "repaired": None},
            # W21-FINISH-S0：scripts/memory 源缺失回执（空壳·开发仓不诊断）
            "source_missing_scripts": dict(_fc_empty),
            "source_missing_memory": dict(_fc_empty),
            # W21-FINISH-S2 S6 空壳（开发仓不走业务流程·结构补全防 KeyError·零破坏·
            #   ⛔ 业务项目分支无 claude_md_exempt 键·此处空壳同样不放·硬区分两类语义）
            "user_yaml_cleaned": {"cleaned": []},
            "global_yaml_ensured": {"installed": False, "failsafe": False},
            "common_rules_converged": {"repaired": [], "skipped": [], "failsafe": False},
            "claude_md_converged": {"repaired": "", "failsafe": False},
            "pack": check_pack(pr),
            "changed": False,
        }

    # ── 2. S2 只读诊断（源=plugin 安装位·项目级 + 全局级两处·AC1 据源判漂移·透传 scripts/memory）──
    #   W21-FINISH-S0：透传 scripts/memory 的 src/target → 让 scripts/memory 漂移也被诊断
    #   （生产默认即真实 ~/.claude 位·天然对齐；测试注入 tmp_path 隔离）。
    diagnosis = check_four_symptoms(
        pr, src_agents=src, agents_target=glob_agents,
        current_version=current_version,
        src_scripts=src_scripts_dir, src_memory=src_memory_dir,
        scripts_target=scripts_glob, memory_target=memory_glob)

    # ── 3. S3 处置非 agent 类病症（agent 漂移过滤掉·agent 走删除非覆盖·§1.5）──────────
    #   §1.5 agent 类业务 = 删回 plugin 原生（AC2/AC3）·非「漂移→覆盖」（覆盖是开发仓 / 脚本memory
    #   类语义）。故把 drift.global_agents 清空再交 repair_four_treatments。
    #   W21-FINISH-S0：scripts/memory 漂移**保留**（与 agent 不同·scripts/memory 类业务=覆盖收敛）。
    #     各跑源缺失 fail-closed（plugin 源损坏不瞎补·与 self-repo 对称·诚实标注本 Step 设计决策）→
    #     剔源缺失项后放进 filtered_diagnosis.drift.scripts/memory 交 repair 收敛。
    #   ⛔ 不动 S2 原始 diagnosis.drift（AC1 据其核源·只读诊断不受处置过滤影响）。
    fc_scripts = _source_missing_failclosed(
        diagnosis, src_scripts_dir, expected_names=SCRIPT_DRIFT_NAMES,
        drift_key="scripts", names_are_filenames=True)
    fc_memory = _source_missing_failclosed(
        diagnosis, src_memory_dir, expected_names=MEMORY_DRIFT_NAMES,
        drift_key="memory", names_are_filenames=True)
    filtered_diagnosis = dict(diagnosis)
    filtered_diagnosis["drift"] = {
        "global_agents": [],  # agent 走删除非覆盖（§1.5）·清空不交 repair 收敛
        "scripts": list(fc_scripts["filtered_drift"]),
        "memory": list(fc_memory["filtered_drift"]),
    }
    treatment = repair_four_treatments(
        filtered_diagnosis, global_agents_dir=glob_agents, src_agents_dir=src,
        src_scripts=src_scripts_dir, src_memory=src_memory_dir,
        scripts_target=scripts_glob, memory_target=memory_glob)

    # ── 4/5. agent 维度（W21-FINISH-S3·用户方案 D「先装兜底 → 装成功后清冗余」）──────────
    #   【契约修正·诚实标注】原 ADV-1「无兜底零动作 fail-closed」（一个 agent 不删不收敛）与 W19
    #     「使用态漂移就地收敛(装/覆盖)」硬冲突（run_repair 业务 plugin_root=None 主路径必须装 agent）。
    #   Qiyi 方案 D（2026-06-05·飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 主路径接线收尾）：
    #     agent 正确业务逻辑 = **先装基线 → 装成功后清冗余**——
    #       ① 全局 agent：复用 repair_prompts_hook **四态壳**（既装又删的统一实现）——
    #          plugin_root=None / 无原生 → STAGE_USAGE_OLD → Step1 copy **装/覆盖**（W19 就地收敛·
    #            **绝不删全局**·原 ADV-1「删光全局无兜底」地雷由「Step1 装而非删」根除·非靠零动作回避）；
    #          plugin 有原生 → STAGE_USAGE_NEW → **删全局残留**解遮蔽（W20·逐 agent 配对护栏·有替身才删）；
    #          开发态 → STAGE_DEV 豁免（业务项目不会进·is_self_repo guard 已挡·防御性）；
    #          解析失败 → STAGE_UNCERTAIN fail-closed 只报告。
    #       ② orphan：_cleanup_orphan_agents 清 denylist 历史废弃 agent（W19-S1 AC2·解遮蔽）；
    #       ③ 清项目级遮蔽：业务项目**不该有**项目级 .claude/agents/ qiyi-*（全局/plugin 才是 live）→
    #          清之（force·plugin_root=None 强删·全局 live 已由①保证·清项目级不伤 live·精确 10 名单
    #          非泛删 qiyi-*·别 skill/用户自建保留）。
    #   ⛔ 不改 W20 _delete_residual_managed_agents 语义（W19/W20/ADV-2 测试依赖它·配对护栏不动）。
    #
    #   ═══ W26-S1 DR12=A 业务仓 agent 统一 plugin 级·精确顺序（RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.9）═══
    #   Qiyi 第 10 轮评论 1/2 精确顺序（目标态·plugin 原生为准）：
    #     ① 先确认有无 plugin → ② 无则引导用户安装 plugin → ③ 检查 plugin agent 安装**且生效** →
    #     ④ **先清项目级**（项目级 agent 遮蔽 plugin·先清解遮蔽让 plugin 生效路径打通）→
    #     ⑤ **再清全局级**残留（贯彻 W20·退役使用态-旧的全局 copy 中间态·所有业务仓走 STAGE_USAGE_NEW）。
    #   ⚠️ 实现前置（已验证 2026-06-10·RFC §3.9 要求）：W20(v4.0.0) 后所有 plugin 装法都有原生 agents/
    #     （plugin 根 source/qiyi-aicoder-env/agents/ + marketplace 安装位 agents/ 均有原生 11 agent）→
    #     业务仓目标态统一 STAGE_USAGE_NEW。但**无法穷举证明绝无旧装法无原生**（用户可能跑老版 plugin）→
    #     **保留 STAGE_USAGE_OLD 作 fail-safe**（plugin 无原生时 Step1 copy 全局兜底·不删项目级唯一份）。
    #   ⚠️ 顺序与 fail-safe 的工程现实：DR12「先清项目级 → 再清全局」**只对 STAGE_USAGE_NEW 目标态成立**
    #     （plugin 原生兜底·清项目级不丢 live）；STAGE_USAGE_OLD fail-safe 必保持「先装全局兜底 → 再清
    #     项目级」旧顺序（plugin 无原生·先清项目级 = 删唯一份 dispatch 死）。下方 stage 守卫分流体现此。
    proj_agents = pr / ".claude" / "agents"

    # ── DR12 ①②③ 引导 plugin 安装 + 检查 agent 安装且生效（前置·只产可观测回执·不改收敛行为）──
    #   plugin 有原生 agents/ = plugin 已安装且原生 agent 形态生效（STAGE_USAGE_NEW 目标态前提）；
    #   plugin 无原生 / plugin_root=None = 引导用户安装 plugin（无原生保留 STAGE_USAGE_OLD fail-safe）。
    plugin_guidance = _dr12_plugin_guidance(plugin_root)

    # ═══ W26-S1 round2 修（HIGH·DR12 执行顺序与 RFC 相反·根因 B 浅断言 + 根因 E 半处理）═══
    #   round1 真实执行顺序 = ① repair_prompts_hook（全局装/删）→ ② orphan（全局）→ ③ 清项目级
    #     = **先全局后项目级**·与 DR12 §3.9 STAGE_USAGE_NEW 目标态「④ 先清项目级 → ⑤ 再清全局级」
    #     字面相反（round1 注释文字写「先清项目级」在「再清全局级」上方·测试只验注释文字顺序·真实执
    #     行却反·浅断言掩盖）。本版按 stage 分流真正按 DR12 顺序执行——
    #   ⚠️ stage 先独立检测（_detect_agent_stage·与 repair_prompts_hook 内部 L3426 同源同入参同结果·
    #     无分歧风险）·据 stage 决定「清项目级」与「清全局级」的真实调用先后：
    #       - STAGE_USAGE_NEW（DR12 业务仓目标态·plugin 原生兜底）：④ **先清项目级**（配对删·解遮蔽）
    #         → ⑤ **再清全局级**（repair_prompts_hook 删全局残留 + orphan）。plugin 原生兜底在·先清
    #         项目级不丢 live（清后 plugin 级仍生效）·贯彻 DR12 退役全局 copy 中间态精确顺序。
    #       - STAGE_USAGE_OLD fail-safe（plugin 无原生·含 plugin_root=None 默认生产主路径）：**必保持**
    #         「先装全局兜底（repair_prompts_hook Step1 copy）→ orphan → 再清项目级」旧顺序——plugin 无
    #         原生时先清项目级 = 删唯一份 dispatch 死（工程现实·注释 L2134-2136 已述）·故 OLD 态不重排。
    #       - STAGE_UNCERTAIN / STAGE_DEV：与 round1 守卫一致（UNCERTAIN fail-closed 没装全局兜底→不删
    #         项目级保唯一份；DEV 业务项目不会进·is_self_repo guard 已挡）·顺序同 OLD（先全局后项目级·
    #         但项目级清理为 []·无实质动作·重排无意义）。
    #   ⛔ 不改 W20 _delete_residual_managed_agents 配对护栏语义（None=全删 / plugin_root=配对·W19/W20/
    #     ADV-2 测试依赖）——本修只重排**调用时序**·每 stage 的项目级清理参数（plugin_root 透传 vs None
    #     vs 不删）与 round1 字节级一致·配对护栏不动。
    _agent_stage = _detect_agent_stage(pr, plugin_root=plugin_root)

    # 「清全局级」动作（repair_prompts_hook 装/删全局残留 + orphan 清理·封装供两序复用·回执外提）
    def _clean_global_level():
        hook = repair_prompts_hook(pr, agents_target=glob_agents, plugin_root=plugin_root)
        # 全局删除回执（Step2 删残留产 deleted；Step1 装/覆盖 deleted=[]·全局未删·先装）
        g_deleted = list(hook.get("deleted", []))
        # orphan 清理（denylist 历史废弃 agent·解遮蔽·W19-S1 AC2·全局位）
        g_orphans = _cleanup_orphan_agents(glob_agents)
        return hook, g_deleted, g_orphans

    # 「清项目级」动作（业务项目不该有项目级 qiyi-* 遮蔽·精确 10 名单·非泛删·按 stage 守卫配对）
    def _clean_project_level():
        if _agent_stage in (STAGE_UNCERTAIN, STAGE_DEV):
            # fail-closed / 开发态：没装全局兜底 → 不删项目级（保护唯一份·防删 dispatch 死）
            return []
        if _agent_stage == STAGE_USAGE_NEW:
            # 半迁移护栏：逐 agent 配对「有 plugin 替身才删」（未迁 agent 无替身→项目级保留防消失）
            return _delete_residual_managed_agents(proj_agents, plugin_root=plugin_root)
        # STAGE_USAGE_OLD（Step1 装齐全局兜底）：全删项目级遮蔽（旧行为字节级不变·零破坏）
        return _delete_residual_managed_agents(proj_agents, plugin_root=None)

    if _agent_stage == STAGE_USAGE_NEW:
        # DR12 目标态精确顺序：④ 先清项目级 → ⑤ 再清全局级（plugin 原生兜底·清项目级不丢 live）
        project_agents_deleted = _clean_project_level()
        agent_hook, global_agents_deleted, global_orphans_cleaned = _clean_global_level()
    else:
        # OLD fail-safe / UNCERTAIN / DEV：先装全局兜底 → 再清项目级（plugin 无原生·先清项目级=删唯一份）
        agent_hook, global_agents_deleted, global_orphans_cleaned = _clean_global_level()
        project_agents_deleted = _clean_project_level()
    # 有 plugin 原生兜底标记（保留 ADV-2 可观测·agent_treatment_skipped 现仅表「四态壳 fail-closed
    #   uncertain」非「零动作」——用户方案 D 后无兜底也先装·不再整体跳过 agent 处置）。
    has_plugin_backstop = (plugin_root is not None
                           and _plugin_has_native_agents(plugin_root))

    # ── 6. AC4 缺装项目模板实例 → 装（复用 converge_pack 使用态 is_self_repo=False 分支）─
    pack = converge_pack(pr, src_pack=src_pack)

    # ── 6.5 S6 基线收敛（W21-FINISH-S2·D-B/D-C + §3 收敛·业务项目侧逐类·串在 agent 删除之后、
    #        与 converge_pack 一并的基线收敛区·RFC §1.5）。复用 S6 三函数 + §3 收敛·⛔ 不重造。
    #
    #   ⚠️ 与 heal_self_repo 的核心差异（业务项目 vs 开发仓·任务精确要求）：
    #     - heal_self_repo（开发仓）：§3 **豁免**（claude_md_exempt·开发仓 CLAUDE.md 是手写工作副本·
    #       收敛污染 dogfood）；
    #     - heal_business_project（业务项目）：§3 **收敛**（claude_md_converged·业务项目 CLAUDE.md
    #       是 skill 装的·该收敛到 plugin 源·RFC §1.5「项目模板/规则随 plugin 源」）。
    #     ⛔ 业务项目分支**不放** claude_md_exempt 键（exempt 是开发仓专属语义·硬区分两类）。
    #
    #   S6-3 清项目级 .qiyi/user.yaml 身份残留（D-B·设计判断=做：D-B 身份纯全局一致·业务项目是
    #     残留主来源·与开发仓侧 _clean_project_user_yaml 对称清·§1.5 字面未明列但对齐 D-B 架构契约）。
    user_yaml_cleaned = _clean_project_user_yaml(pr)
    # S6-4 全局 global.yaml 在则不动·缺则装（D-B 身份单点·可注入隔离 target/tpl）。
    global_yaml_ensured = _ensure_global_yaml_single_point(
        global_yaml=glob_yaml_tgt, tpl_src=glob_yaml_tpl)
    # S6-5 3 通用规则收敛全局单点（D-C·内容全项目相同·可注入隔离 target/src）。
    common_rules_converged = converge_common_rules_global(
        global_target=common_rules_tgt, src_rules=src_common)
    # §3 段收敛（⚠️ 与 heal_self_repo 豁免相反·核心差异）：业务项目 CLAUDE.md §3 段 → == 源
    #   （converge_claude_md_section·sentinel 精确替换·块外用户内容保留·缺补则 append 带 sentinel）。
    claude_md_converged = converge_claude_md_section(pr, block_src=cmd_block_src)

    treatment_business = {
        "project_agents_deleted": project_agents_deleted,
        "global_agents_deleted": global_agents_deleted,
        # W21-FINISH-S3：orphan 清理回执（denylist 历史废弃 agent·解遮蔽·可观测）
        "global_orphans_cleaned": global_orphans_cleaned,
        # agent_treatment_skipped 语义更新（用户方案 D）：现仅表「四态壳 fail-closed uncertain」
        #   （plugin 路径解析失败·只报告不动手）非「无兜底零动作」——无兜底也先装（Step1 copy），
        #   不再整体跳过 agent 处置。stage==UNCERTAIN 才 True（真 fail-closed 守卫触发·需人工）。
        "agent_treatment_skipped": agent_hook.get("stage") == STAGE_UNCERTAIN,
        # has_plugin_backstop 保留可观测（ADV-2 半迁移护栏诊断·True=plugin 有原生兜底）
        "has_plugin_backstop": has_plugin_backstop,
        # W26-S1 DR12①②③：plugin 引导 + agent 安装且生效检查回执（可观测·用户看 plugin 形态）
        "plugin_guidance": plugin_guidance,
    }

    # changed 口径（检查驱动 no-op）：S3 任一处置 / 业务删除 / pack 装入 / S6 真动手 任一非空即真动手
    #   W21-FINISH-S0：纳入 scripts/memory 收敛清单（缺→装 / 旧→覆盖也算真动手）。
    #   W21-FINISH-S2：纳入 S6 真动手——清项目级身份 / 装全局身份 / 收敛通用规则 / §3 收敛
    #     （converge_claude_md_section repaired 非空=真写盘·status==ok 但 repaired 缺则 no-op 幂等不计）。
    #   W21-FINISH-S3：纳入 agent 四态壳 repaired（先装/覆盖全局）+ orphan 清理（真动手）。
    changed = (
        any(bool(treatment.get(k)) for k in (
            "drift_converged", "script_drift_converged", "memory_drift_converged",
            "orphan_deleted", "redundant_removed", "cache_cleaned",
            "worktrees_cleaned"))
        or bool(agent_hook.get("repaired"))
        or bool(global_orphans_cleaned)
        or bool(project_agents_deleted)
        or bool(global_agents_deleted)
        or bool(pack.get("repaired"))
        or bool(user_yaml_cleaned.get("cleaned"))
        or bool(global_yaml_ensured.get("installed"))
        or bool(common_rules_converged.get("repaired"))
        or bool(claude_md_converged.get("repaired"))
    )

    return {
        "is_self_repo": False,
        "not_business": False,
        "source_root": str(src),
        "diagnosis": diagnosis,
        "treatment": treatment,
        "treatment_business": treatment_business,
        # W21-FINISH-S3：agent 四态壳回执（先装/删全局残留·主路径适配层据此映射 prompts_hook 项）
        "agent_hook": agent_hook,
        # W21-FINISH-S0：scripts/memory 源缺失回执纳入（可观测·plugin 源缺失需人工补）
        "source_missing_scripts": fc_scripts,
        "source_missing_memory": fc_memory,
        "pack": pack,
        # W21-FINISH-S2 S6 基线收敛回执（可观测·别撞既有键·⛔ 无 claude_md_exempt·业务项目是收敛）
        "user_yaml_cleaned": user_yaml_cleaned,
        "global_yaml_ensured": global_yaml_ensured,
        "common_rules_converged": common_rules_converged,
        "claude_md_converged": claude_md_converged,
        "changed": changed,
    }


# ════════════════════════════════════════════════════════════════════════
# W21-S6（D-A/D-B/D-C 基线收敛·开发仓侧 · RFC v0.7 §1.2 基线矩阵 + §2 决策
#   D-A/D-B/D-C + §3.1 决策追溯（并自 W18）· 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb
#   评审通过 2026-06-05）：把开发仓「现状散落副本」收敛到基线——
#     - D-A（agent）：① 仓内 templates/agents/ 同步到**项目级** .claude/agents/（CC 项目级
#       优先·converge_agents_to_project）；② 清**全局** ~/.claude/agents/ 本 skill 管理 agent
#       裸名旧副本（_clean_global_bare_agents·受 AC3 fail-closed 双前置约束）。
#     - D-B（身份）：清项目级 .qiyi/user.yaml 身份残留（_clean_project_user_yaml）+ 全局
#       global.yaml 在则不动·缺则装（_ensure_global_yaml_single_point）·身份只留全局一份。
#     - D-C（通用规则）：3 个 scenario-routing/skill-map/feishu-sync 收敛全局单点
#       （converge_common_rules_global·内容全项目相同）。
#
#   ⛔ S6 范围：与 S4/S5 对称——新建函数**独立**·不接 run_repair/main 主路径（主路径切换
#     归 W21 收尾）。复用 W11（_user_yaml_path/_global_yaml_path）+ W19（_converge_file_to_source/
#     _content_drifted）+ W20（_delete_residual_managed_agents/MANAGED_AGENT_NAMES）+ W21
#     （is_self_repo）·⛔ 不重造收敛/删除/诊断逻辑。
#
#   ⚠️⚠️ AC3 fail-closed 顺序约束（S6 核心安全·5/28 误删雷核心）：清全局裸名前置**双条件**——
#     ① is_self_repo=True（D-E 识别正确·防把业务项目当开发仓清掉它唯一的 agent）；
#     ② 项目级 .claude/agents/ **已装好**（齐 + 内容==源·防项目级还没装好就把全局唯一份删了）。
#     任一不满足 → **不清**（gated=True·保护 > 收敛·宁可不收敛也绝不误删唯一份）。
# ════════════════════════════════════════════════════════════════════════


def _global_common_rules_dir() -> Path:
    """D-C 通用规则全局单点目录 ~/.claude/qiyi-aicoder-env/common-rules/（运行时解析 HOME）。

    与 _global_yaml_path() 同根（~/.claude/qiyi-aicoder-env/）·通用规则内容全项目相同 →
    收敛到此单点（项目级不再各存一份·消冗余）。QIYI_AGENTS_TARGET 不影响（身份/规则单点，
    不走 agent 目录解析）。"""
    return _home() / ".claude" / "qiyi-aicoder-env" / "common-rules"


def converge_agents_to_project(project_root, src_agents=None) -> dict:
    """D-A（AC1）·agent 从仓内 templates/agents/ 同步到**项目级** .claude/agents/（CC 项目级优先）。

    收敛对象 = project_root/.claude/agents/ 下全部 MANAGED_AGENT_NAMES（7 核心 +
    qiyi-orchestrator + qiyi-planner-reviewer·W27-S4 删 2 rfc 后共 9）；源 = 仓内 templates/agents/
    （src_agents 可注入隔离·默认 converge_source_root()/agents·运行哪份脚本就用哪份源）。
    逐 agent 走 _converge_file_to_source（W19 SHA-256 指纹·缺→装入 / 旧→覆盖 / ==→no-op 幂等）。

    ⚠️ round2（ADV-1 修·三名单统一）：同步名单 = MANAGED_AGENT_NAMES 全集而非 AGENT_NAMES(7)。
      不变量「核实兜底名单 ⊇ 删除名单」——_clean_global_bare_agents 删的是 MANAGED 全集，故项目级
      必须先把全集都建好（含 extra：orchestrator/planner-reviewer），删全局唯一份时才有项目级
      ==源 兜底，否则差集删完两头都没 = agent 全没（5/28 误删雷的设计版）。

    fail-safe（§4.5）：源目录不可解析 → 不装不覆盖（failsafe=True·保护 > 修漂移·不拿空源补·
      项目级已有副本字节级不变）。单 agent 源缺失 → 跳过该项（不误删落位·部分源缺不阻其余）。

    W21-S7 收编（横切安全护栏·均在**调用层**加·⛔ 不动 W19 _converge_file_to_source/_content_drifted）：
      - 收编-A（ADV-3 空源护栏·AC3）：源文件存在但 0 字节（部分 checkout/落盘截断）→ 视同坏源·
        跳过不覆盖（_content_drifted 会把空源当「可读的不同 hash」误覆盖好的落位副本=数据丢失）·
        记 skipped。dir-level failsafe 只挡「源目录整体缺」·挡不住 file-level 空/截断·故补此护栏。
      - 收编-B（向量4 可观测性·AC3）：单 agent 源缺/空源的 silent skip 进 skipped 回执（用户能看到
        哪些 agent 没建·尤其 botched checkout 缺 extra 时·不再沉默 continue）。

    回执 dict：item / repaired（装入+覆盖路径清单）/ skipped（源缺/空源跳过的 agent 路径·收编-B）/
      failsafe(bool) / status。
    跨平台：全程 Path API·write_bytes 字节落盘（与 _sha256_of 同口径·收敛后必 ==源）。
    """
    pr = Path(project_root)
    src = (Path(src_agents) if src_agents is not None
           else (converge_source_root() / "agents"))
    target = pr / ".claude" / "agents"

    # fail-safe：源目录不可解析 → 不动手（保护 > 修漂移）。
    if not src.is_dir():
        r = _item("prompts_hook", "failsafe",
                  f"agent 项目级同步源目录不可解析 {src}（fail-safe：保护 > 修漂移·不装）",
                  "模板源解析异常，项目级同步跳过（项目级副本保持不变）", False)
        r["repaired"] = []
        r["skipped"] = []
        r["failsafe"] = True
        return r

    target.mkdir(parents=True, exist_ok=True)
    repaired = []
    skipped = []  # 收编-B：源缺/空源 silent skip 的 agent 路径（可观测·不再沉默 continue）
    for n in MANAGED_AGENT_NAMES:
        src_path = src / f"{n}.md"
        if not src_path.is_file():
            skipped.append(str(src_path))  # 收编-B：单 agent 源缺 → 记 skipped（用户可见）
            continue  # 不误删落位·部分源缺不阻其余
        # 收编-A（ADV-3 空源护栏）：源文件 0 字节 → 视同坏源·跳过（防空覆盖好的落位副本）。
        if _src_file_is_empty(src_path):
            skipped.append(str(src_path))
            continue  # 空源不覆盖（保护 > 修漂移·与 dir-level failsafe 同精神）
        if _converge_file_to_source(target / f"{n}.md", src_path):
            repaired.append(str(target / f"{n}.md"))

    detail = (f"agent 项目级同步 → {target}（装入/覆盖 {len(repaired)}·跳过 {len(skipped)}·"
              f"CC 项目级优先）；{RESTART_NOTICE}")
    r = _item("prompts_hook", "ok", detail,
              f"已同步 agent 到项目级 == 源（{len(repaired)} 装入/覆盖·{len(skipped)} 源缺/空源跳过）；"
              f"{RESTART_NOTICE}", True)
    r["repaired"] = repaired
    r["skipped"] = skipped
    r["failsafe"] = False
    return r


def _project_agents_installed(project_root, src_agents) -> bool:
    """AC3 前置②判定：项目级 .claude/agents/ 是否「已装好」= 全 MANAGED_AGENT_NAMES 齐 + 内容==源。

    充要（任一不满足即 False·防项目级还没装好就清全局唯一份）：
      - 每个 MANAGED_AGENT_NAMES 在 project_root/.claude/agents/ 都存在（齐）；
      - 且每个项目级副本 SHA-256 == 对应源副本（内容==源·非漂移）。
    源单 agent 缺失（_sha256_of(src)=None）→ 该 agent 无法核对「==源」→ 视为未装好（False·
      保守 fail-closed·源不全时不放行清全局）。
    复用 W19 _sha256_of（字节指纹·非 read_text·跨平台换行无关）。

    ⚠️ round2（ADV-1 修·三名单统一·不变量「核实兜底名单 ⊇ 删除名单」）：核实名单 =
      MANAGED_AGENT_NAMES 全集而非 AGENT_NAMES(7)。语义铁律——_clean_global_bare_agents 删的
      是 MANAGED 全集，本助手是其唯一前置兜底门：**凡是要被删的 agent，必须先在项目级有 ==源 的
      兜底副本**，核实门才放行清全局。若只核实 7，则 extra（orchestrator/planner-reviewer）
      项目级缺/漂移仍会放行 → 删全局唯一份后两头都没（5/28 雷）。故核实必须罩 MANAGED 全集
      = 删除名单的超集。
    """
    pr = Path(project_root)
    src = Path(src_agents)
    target = pr / ".claude" / "agents"
    if not target.is_dir():
        return False
    for n in MANAGED_AGENT_NAMES:
        landed = target / f"{n}.md"
        if not landed.is_file():
            return False  # 缺件 → 未装好
        src_digest = _sha256_of(src / f"{n}.md")
        if src_digest is None:
            return False  # 源缺/不可读 → 无法核对==源 → 保守判未装好
        if _sha256_of(landed) != src_digest:
            return False  # 漂移（内容!=源）→ 未装好
    return True


def _source_agents_complete(src_agents) -> bool:
    """W21-S7 收编-B(b)：源 templates/agents/ 是否含全 MANAGED_AGENT_NAMES（且非空）。

    用于区分「项目级未装好」的两类原因（gate_reason WARN 可观测·向量4）：
      - 源齐全（本谓词 True）但项目级缺件 → 「项目级尚未 converge·先跑同步」（正常态·先装即可）；
      - 源不全（本谓词 False·botched checkout / 误删源）→ 「源不全·疑似 botched checkout·
        核对 templates/agents/ 完整性」（异常态·光跑 converge 也建不出·得先修源）。
    源单文件 0 字节也视同不全（坏源·呼应收编-A 空源护栏）。

    返回 bool：True=源含全 MANAGED 且均非空；False=源目录缺 / 某 agent 源缺 / 某源 0 字节。
    跨平台：Path API·is_file + stat().st_size。
    """
    src = Path(src_agents)
    if not src.is_dir():
        return False
    for n in MANAGED_AGENT_NAMES:
        p = src / f"{n}.md"
        if not p.is_file():
            return False  # 源缺该 agent → 不全
        if _src_file_is_empty(p):
            return False  # 源 0 字节 → 坏源 → 不全（呼应收编-A）
    return True


def _clean_global_bare_agents(project_root, global_agents_dir=None,
                              src_agents=None, plugin_root=None) -> dict:
    """D-A（AC2/AC3）·清**全局** ~/.claude/agents/ 本 skill 管理 agent 裸名旧副本（解遮蔽）。

    ⚠️⚠️ AC3 fail-closed 顺序约束（S6 核心安全·5/28 误删雷核心·防误删唯一份）——清理前置
      **双条件**（任一不满足 → gated=True 不清·保护 > 收敛）：
        ① is_self_repo(project_root)=True（D-E 识别正确·防把业务项目当开发仓清掉它唯一 agent）；
        ② _project_agents_installed（项目级 .claude/agents/ 齐 + 内容==源·防项目级还没装好就
           把全局唯一份删了·删完两头都没 = agent 全没）。
      ⛔ 顺序铁律：必须「is_self_repo 正确 + 项目级装好」**之后**才清全局（RFC §3.1 顺序约束）。

    清理范围（复用 W20 _delete_residual_managed_agents·精确 MANAGED_AGENT_NAMES 名单）：
      只删本 skill 管理的 agent 裸名（7 核心 + qiyi-orchestrator + qiyi-planner-reviewer·
      W27-S4 后共 9）；⛔ **非泛删 qiyi-***——别 skill（qiyi-foo）/ 用户自建（qiyi-myown）
      一律保留（~/.claude/agents/ 是全生态共享目录·泛删=数据丢失自伤）。

    参数（均可注入隔离·测试 tmp_path）：
      - project_root：is_self_repo 判定锚（前置①）+ 项目级装好判定锚（前置②）；
      - global_agents_dir=None → _global_agents_dir()（全局裸名清理目标·QIYI_AGENTS_TARGET 可注入）；
      - src_agents=None → 仓内 templates/agents（前置②「内容==源」的源·默认开发位）；
      - plugin_root：透传 _delete_residual_managed_agents（半迁移护栏·开发仓侧默认 None=全删 10）。

    回执 dict：cleaned(被删路径清单) / gated(bool·是否被 fail-closed 拦) / gate_reason(str·可观测) /
      gate_level(str·W21-S7 收编-B·OK/INFO/WARN——WARN=源不全疑似 botched checkout·INFO=正常未装/
      业务项目识别·区分 fail-closed 两类原因) / item / status。gated=True 时 cleaned 恒空（一个没删·
      唯一份保住）。
    跨平台：全程 Path API·HOME 走 _home()·无硬编码家目录前缀。
    """
    pr = Path(project_root)
    glob = (Path(global_agents_dir) if global_agents_dir is not None
            else _global_agents_dir())
    src = (Path(src_agents) if src_agents is not None
           else (converge_source_root() / "agents"))

    # ── AC3 fail-closed 前置①：is_self_repo=True（识别错→不清·防误删业务项目唯一 agent）──
    if not is_self_repo(pr):
        reason = ("fail-closed：is_self_repo=False（D-E 识别为非开发仓）→ 不清全局裸名"
                  "（防把业务项目当开发仓·误删它唯一份 agent）")
        r = _item("prompts_hook", "ok",
                  f"清全局裸名跳过·{reason}",
                  "识别为业务项目，全局裸名清理 fail-closed 跳过（保护 > 收敛）", False)
        r["cleaned"] = []
        r["gated"] = True
        r["gate_reason"] = reason
        r["gate_level"] = "INFO"  # 业务项目识别·正常 fail-closed（非异常）
        return r

    # ── AC3 fail-closed 前置②：项目级 .claude/agents/ 已装好（齐+==源）──────────────────
    #   项目级没装好就清全局 = 全局唯一份删了 + 项目级又没有 = agent 全没（5/28 雷）。
    #   W21-S7 收编-B(b)（向量4 可观测性）：区分两类「项目级未装好」原因——
    #     源不全（botched checkout）→ WARN 语义（光跑 converge 也建不出·得先修源）；
    #     源齐全但项目级缺件（正常未 converge）→ INFO 语义（先跑同步即可）。
    if not _project_agents_installed(pr, src):
        if not _source_agents_complete(src):
            # 源不全（部分 checkout / 误删 orchestrator 源 / 0 字节坏源）→ WARN 区分。
            reason = ("WARN fail-closed：项目级 .claude/agents/ 未装好且源不全（templates/agents/ "
                      "缺件/0字节·疑似 botched checkout）→ 不清全局裸名（光跑 converge 也建不出·"
                      "请先核对 templates/agents/ 完整性·修源后再同步）")
            level = "WARN"
        else:
            # 源齐全·仅项目级还没 converge（正常态）→ INFO·先跑同步即可。
            reason = ("fail-closed：项目级 .claude/agents/ 未装好（缺件 / 内容!=源·源齐全）→ "
                      "不清全局裸名（项目级尚未 converge·先跑同步装好项目级再清全局）")
            level = "INFO"
        r = _item("prompts_hook", "ok",
                  f"清全局裸名跳过·{reason}",
                  "项目级 agent 未装好，全局裸名清理 fail-closed 跳过（先装项目级再清全局）", False)
        r["cleaned"] = []
        r["gated"] = True
        r["gate_reason"] = reason
        r["gate_level"] = level
        return r

    # ── 双前置满足：复用 W20 精确名单删（非泛删·别 skill/用户 qiyi-* 保留）────────────────
    cleaned = _delete_residual_managed_agents(glob, plugin_root=plugin_root)
    detail = (f"清全局裸名 → {glob}（删受管裸名 {len(cleaned)}·精确 MANAGED_AGENT_NAMES·"
              f"非泛删 qiyi-*）；{RESTART_NOTICE}")
    r = _item("prompts_hook", "ok", detail,
              f"已清全局本 skill 管理 agent 裸名副本（{len(cleaned)} 删·解遮蔽）；{RESTART_NOTICE}",
              True)
    r["cleaned"] = cleaned
    r["gated"] = False
    r["gate_reason"] = ""
    r["gate_level"] = "OK"
    return r


def _clean_project_user_yaml(project_root) -> dict:
    """D-B（AC4）·清**项目级** .qiyi/user.yaml 身份残留（身份只留全局 global.yaml 一份）。

    FR54（身份登记唯一入口=全局 global.yaml·项目级自愈已废止）：项目级 .qiyi/user.yaml 是历史
    残留 → 删之（身份纯全局单点·消「项目级 + 全局两处身份」歧义）。复用 W11 _user_yaml_path。

    回执 dict：cleaned(被删 user.yaml 路径·有则单元素 / 无则空) / item / status。
    无残留（文件不存在）→ no-op（cleaned 空·幂等不崩）。
    跨平台：Path.unlink·OSError 单条软失败不崩（权限/竞态·回执标 broken）。
    """
    pr = Path(project_root)
    uy = _user_yaml_path(pr)
    if not uy.exists():
        r = _item("global_identity", "ok",
                  f"项目级 {uy} 无身份残留（身份已纯全局·no-op）",
                  "无项目级身份残留可清（身份单点已成立）", False)
        r["cleaned"] = []
        return r
    try:
        uy.unlink()
    except OSError as e:
        r = _item("global_identity", "broken",
                  f"删项目级身份残留失败：{e}（软失败不阻主流程）",
                  "检查 .qiyi/user.yaml 权限", True)
        r["cleaned"] = []
        return r
    r = _item("global_identity", "ok",
              f"已清项目级身份残留 → 删 {uy}（身份只留全局 global.yaml 一份）",
              "已清项目级 .qiyi/user.yaml（身份纯全局单点）", True)
    r["cleaned"] = [str(uy)]
    return r


def _ensure_global_yaml_single_point(global_yaml=None, tpl_src=None) -> dict:
    """D-B（AC5）·全局 global.yaml 身份单点：在则不动、缺则装（身份全局单点·L2）。

    在则不动（核心契约）：global.yaml 已存在 → 不覆盖（保用户已填身份·字节级不变·幂等）；
    缺则装：global.yaml 不存在 → 从 tpl 源装一份（空模板·待用户/register_global_identity 填）。
    复用 W11 _global_yaml_path（默认目标）+ templates/global.tmpl.yaml（默认源）。

    参数（可注入隔离·测试 tmp_path）：
      - global_yaml=None → _global_yaml_path()（~/.claude/qiyi-aicoder-env/global.yaml）；
      - tpl_src=None → converge_source_root()/global.tmpl.yaml（仓内 templates/global.tmpl.yaml）。

    回执 dict：installed(bool·本次是否真装) / item / status。
    fail-safe：tpl 源不可读 → 不装（installed=False·failsafe=True·不拿坏源装）。
    原子写：复用 _atomic_write_bytes（mkstemp + os.replace·进程中断不留半截）。
    """
    gy = Path(global_yaml) if global_yaml is not None else _global_yaml_path()
    # W21-FINISH-S3（防空转·dormant→live 暴露的默认路径缺陷）：默认 tpl 源 = templates/global.tmpl.yaml。
    #   converge_source_root() == SKILL_ROOT/templates → tpl 在其下（global.tmpl.yaml）·**非** .parent
    #   （.parent=SKILL_ROOT·错指一层→tpl 不存在→缺则装永远 fail-safe→身份单点生产空转）。docstring
    #   原写「templates/global.tmpl.yaml」即此·旧 .parent 是 off-by-dir bug（heal 接主路径前 dormant 未暴露）。
    tpl = (Path(tpl_src) if tpl_src is not None
           else (converge_source_root() / "global.tmpl.yaml"))

    # 在则不动：已存在 → 不覆盖（保用户身份·幂等）
    if gy.exists():
        r = _item("global_identity", "ok",
                  f"全局 {gy} 已在位 → 不覆盖（身份单点已成立·保用户已填身份）",
                  "全局 global.yaml 已在位，无需装（幂等）", False)
        r["installed"] = False
        r["failsafe"] = False
        return r

    # 缺则装：从 tpl 源装一份（fail-safe：tpl 不可读则不装）
    try:
        data = tpl.read_bytes()
    except OSError:
        r = _item("global_identity", "failsafe",
                  f"全局 global.yaml 缺失但 tpl 源不可读 {tpl}（fail-safe：不装）",
                  "检查 templates/global.tmpl.yaml 是否存在/可读", False)
        r["installed"] = False
        r["failsafe"] = True
        return r
    _atomic_write_bytes(gy, data)
    r = _item("global_identity", "ok",
              f"已装全局身份单点 → {gy}（缺则装·从 tpl 源·待填身份）",
              "已装全局 global.yaml（身份全局单点·L2）", True)
    r["installed"] = True
    r["failsafe"] = False
    return r


# D-C 通用规则文件名（AC6·contract L113-115·内容全项目相同 → 收敛全局单点）。
COMMON_RULE_NAMES = ("scenario-routing.md", "skill-map.md", "feishu-sync.md")


def converge_common_rules_global(global_target=None, src_rules=None) -> dict:
    """D-C（AC6）·3 个通用规则收敛**全局单点**（scenario-routing/skill-map/feishu-sync）。

    通用规则内容全项目相同（场景分流铁律 / skill 映射 / 飞书同步规则）→ 收敛全局单点
    （~/.claude/qiyi-aicoder-env/common-rules/·项目级不再各存一份·消冗余）。逐文件走
    _converge_file_to_source（W19 SHA-256·缺→装入 / 旧→覆盖 / ==→no-op 幂等）。

    源 = 仓内 templates/pack/（src_rules 可注入隔离·默认 converge_source_root()/pack·
      3 个通用规则与 pack 模板同目录·见 templates/pack/{scenario-routing,skill-map,
      feishu-sync}.md）。

    fail-safe（§4.5）：源目录不可解析 → 不装不覆盖（failsafe=True·全局单点已有副本字节不变）。
    单规则源缺失 → 跳过该项（不误删·部分源缺不阻其余）。

    W21-S7 收编-A（ADV-3 空源护栏·AC3·D-C 写全局单点影响全机·尤须护）：源规则文件 0 字节 →
      视同坏源·跳过不覆盖（防空覆盖好的全局单点副本=全机数据丢失）·记 skipped。收编-B：源缺/空源
      silent skip 进 skipped 回执（可观测）。⛔ 不动 W19 谓词·护栏只加调用层（_src_file_is_empty）。

    回执 dict：item / repaired(装入+覆盖路径) / skipped(源缺/空源跳过的规则路径·收编-B) /
      failsafe(bool) / status。
    跨平台：全程 Path API·write_bytes 字节落盘（收敛后必 ==源）。
    """
    target = (Path(global_target) if global_target is not None
              else _global_common_rules_dir())
    src = (Path(src_rules) if src_rules is not None
           else (converge_source_root() / "pack"))

    # fail-safe：源目录不可解析 → 不动手（保护 > 修漂移）。
    if not src.is_dir():
        r = _item("claude_md", "failsafe",
                  f"通用规则收敛源目录不可解析 {src}（fail-safe：保护 > 修漂移·不装）",
                  "模板源解析异常，通用规则收敛跳过（全局单点保持不变）", False)
        r["repaired"] = []
        r["skipped"] = []
        r["failsafe"] = True
        return r

    target.mkdir(parents=True, exist_ok=True)
    repaired = []
    skipped = []  # 收编-B：源缺/空源 silent skip 的规则路径（可观测）
    for fn in COMMON_RULE_NAMES:
        src_path = src / fn
        if not src_path.is_file():
            skipped.append(str(src_path))  # 收编-B：单规则源缺 → 记 skipped
            continue  # 不误删·部分源缺不阻其余
        # 收编-A（ADV-3 空源护栏）：源 0 字节 → 视同坏源·跳过（防空覆盖全局单点好副本·影响全机）。
        if _src_file_is_empty(src_path):
            skipped.append(str(src_path))
            continue  # 空源不覆盖（保护 > 修漂移）
        if _converge_file_to_source(target / fn, src_path):
            repaired.append(str(target / fn))

    detail = (f"通用规则收敛全局单点 → {target}（装入/覆盖 {len(repaired)}·跳过 {len(skipped)}·"
              f"内容全项目相同）")
    r = _item("claude_md", "ok", detail,
              f"已收敛 3 个通用规则到全局单点 == 源（{len(repaired)} 装入/覆盖·{len(skipped)} 跳过）",
              True)
    r["repaired"] = repaired
    r["skipped"] = skipped
    r["failsafe"] = False
    return r


def _clean_stale_pack_dir(target_dir: Path):
    """DR1 清业务项目 .qiyi/pack 存量副本的 fail-soft 统一原语（converge_pack/repair_pack 共用·消重复）。

    round2 修（medium·违 fail-soft）：原两处各自裸 shutil.rmtree(str(target_dir)) 无 try/except——
      symlink-to-dir（rmtree 抛 OSError「Cannot call rmtree on a symbolic link」）/ 权限 / TOCTOU →
      函数崩溃非 fail-soft（违该 W fail-soft 纪律）。本原语复用同文件 _remove_pile_path robust 删除——
        - symlink 形态 → unlink **链接本身**（绝不跟随 rmtree 删 symlink 指向的真实目标数据·安全兜底）；
        - 真实目录 → rmtree(onerror/onexc 回调按 Python 版本分流·收集半删失败明细)；
        - 竞态不存在 → no-op（既非成功也非失败）。

    返回 (cleaned, cleaned_failed)：
      - cleaned: list[str]——成功清掉的存量文件路径回执（真实目录=清前文件清单·清成功才计；
        symlink=链接路径本身·清成功才计）·与磁盘真实状态一致（清失败不计 cleaned）；
      - cleaned_failed: list[tuple]——清失败明细 (path, 原因)（symlink unlink 失败 / rmtree 半删/权限/
        竞态·fail-soft 不崩溃·log 可审计·与磁盘真实状态一致）。
    跨平台：Path API + _remove_pile_path 内 symlink 分流 + rmtree(onerror/onexc)·无硬编码 HOME。
    """
    target_dir = Path(target_dir)
    # 竞态：诊断后被外部删 / 不存在 → no-op（既非成功也非失败·不计回执）。
    if not target_dir.exists() and not target_dir.is_symlink():
        return [], []
    # 清前快照「将被清的文件清单」（真实目录走 rglob·symlink 不跟随只记链接路径本身·防误列目标真实数据）。
    if target_dir.is_symlink():
        snapshot = [str(target_dir)]  # symlink：清的是链接本身（不跟随列目标内容·安全兜底）
    else:
        snapshot = [str(p) for p in sorted(target_dir.rglob("*")) if p.is_file()]
        if not snapshot:
            snapshot = [str(target_dir)]  # 空目录也是有效清理对象（回执记目录路径·可审计）
    failures = []
    ok = _remove_pile_path(target_dir, failed_out=failures)
    if ok:
        return snapshot, []  # 清成功：snapshot 计 cleaned（与磁盘一致·已物理清掉）
    # 清失败（symlink unlink 失败 / rmtree 半删/权限/竞态）：fail-soft 不崩溃·明细进 cleaned_failed。
    return [], failures


def converge_pack(project_root: Path, src_pack: Path = None) -> dict:
    """pack 收敛（W26-S1 P25/DR1 退役改造·原「使用态装/覆盖 .qiyi/pack 副本」）。

    P25 退役（RFC §3.7/§1.6.2.2·🔴 清零）：业务项目 .qiyi/pack/ 副本**零消费方**——真业务读 plugin
    安装位正本（templates/pack/）·装副本反成冗余漂移源。退役后 converge_pack 与 check_pack/repair_pack
    语义统一（消 check/repair 分叉·feedback-check-repair-judgment-sync）：
      - 开发态（is_self_repo=True）：exempt 保持（pack 源在 templates/pack/·无 .qiyi/pack/ 副本）；
      - 使用态（is_self_repo=False）：**不装副本** + DR1 主动清 .qiyi/pack/ 存量（清前 log 回执·可审计·
        读 plugin 正本）。退役前是「逐文件收敛装/覆盖副本」·退役后是「清存量不装」。

    src_pack 参数保留（向后兼容签名·退役后不再用源装副本·仅作守源存在性兜底·不读内容装）。
    """
    pr = Path(project_root)
    # 开发态自指豁免「保持」（沿用 CHORE-1 SELF_REPO_EXEMPT_MSG 语义·开发仓无 .qiyi/pack/ 副本可清）
    if is_self_repo(pr):
        r = _item("pack", SELF_REPO_EXEMPT_MSG,
                  f"is_self_repo()=True · pack 退役清存量豁免保持 · 不装 .qiyi/pack/ · "
                  f"{SELF_REPO_EXEMPT_MSG}",
                  "开发仓自指·pack 源在 templates/pack/·无需装副本/清存量（豁免保持）", False)
        r["repaired"] = []
        r["cleaned"] = []
        r["failsafe"] = False
        return r

    # 使用态 P25 退役：不装副本 + DR1 清 .qiyi/pack/ 存量（与 repair_pack 同口径·消分叉）。
    #   round2 修（medium·违 fail-soft）：原裸 shutil.rmtree(str(target_dir)) 对 symlink-to-dir 抛
    #     OSError（崩溃·非 fail-soft）/ 权限 / TOCTOU → 复用 _clean_stale_pack_dir robust 原语
    #     （_remove_pile_path：symlink 分流 unlink 不跟随删目标 + onerror/onexc 回调 + 失败明细）。
    target_dir = pr / ".qiyi" / "pack"
    cleaned, cleaned_failed = _clean_stale_pack_dir(target_dir)
    detail = (f"pack DR1 清存量（P25 退役）：清业务项目 .qiyi/pack/ 存量副本 {len(cleaned)} 件 → {target_dir}"
              f"（读 plugin 正本 templates/pack/·不装副本）" if cleaned
              else f"pack 退役态正确：业务项目无 .qiyi/pack/ 存量副本·无需清（读 plugin 正本 templates/pack/）")
    if cleaned_failed:
        detail += f"·⚠️ 清失败 {len(cleaned_failed)} 项（fail-soft 不崩溃·明细见 cleaned_failed）"
    r = _item("pack", "ok", detail,
              "已清 .qiyi/pack/ 存量副本（P25 退役·DR1·读 plugin 正本·不装副本）" if cleaned
              else "pack 已是退役正确态（无 .qiyi/pack/ 副本·读 plugin 正本）", True)
    r["repaired"] = cleaned  # DR1 清存量动作=真动手（changed 口径纳入·适配层 repaired 口径兼容）
    r["cleaned"] = cleaned
    r["cleaned_failed"] = cleaned_failed  # fail-soft 清失败明细回执（symlink/权限/竞态·可审计）
    r["failsafe"] = False
    return r


# §4.1/矩阵 CLAUDE.md §3 段收敛 sentinel（round2 簇A·双标记精确边界）：
#   claude-md-block.md 首尾 HTML 注释 sentinel 包裹块体，收敛只精确替换 BEGIN..END 之间，
#   块前 prefix + 块后 suffix 用户自有内容一律保留（消 round1 路3 HIGH「块后内容截断丢」+
#   路3 med「marker 子串误命中」）。BEGIN 用前缀匹配（首行含说明文字），END 整行匹配。
# _CLAUDE_MD_BLOCK_MARKER（旧块首行·无 sentinel）保留作历史块**迁移**定位锚（行锚定·见
#   converge_claude_md_section 迁移分支）；新装/迁移后块带 sentinel，后续走精确替换。
_CLAUDE_MD_BLOCK_BEGIN_MARK = "<!-- QIYI-AICODER-ENV:CLAUDE-MD-BLOCK:BEGIN"
_CLAUDE_MD_BLOCK_END_MARK = "<!-- QIYI-AICODER-ENV:CLAUDE-MD-BLOCK:END -->"
_CLAUDE_MD_BLOCK_MARKER = "# CLAUDE.md 项目级模板段"


def converge_claude_md_section(project_root: Path, block_src: Path = None) -> dict:
    """矩阵 CLAUDE.md §3 段内容指纹收敛（使用态项目 CLAUDE.md §3 段 → == claude-md-block.md 源）。

    现状 repair_claude_md「缺补/已在位跳过」（_proj_claude_md_ok 谓词）升级为「§3 段内容
      指纹收敛到 == 源」（AC9·已存在的旧版块被收敛修复·非存在即跳过）。

    块边界识别（round2 簇A sentinel 双标记 + round3 严格配对）：
      - 新格式（**唯一有序** BEGIN+END·begin_count==1 且 end_count==1 且 END 在 BEGIN 后）：
        精确替换 BEGIN..END 之间为源块 → 块前 prefix + 块后 suffix 用户内容全保留；==源则 no-op 幂等；
      - sentinel 配对异常（有 BEGIN 但半 sentinel / 多 sentinel / 乱序）：报 broken 交人工·**不**
        marker→EOF 吞内容（round3 簇A 治根·消 round2 复检 路2 HIGH·保护 > 修漂移）；
      - 旧格式迁移（无 BEGIN sentinel·仅旧 marker 行首）：marker→EOF 替换为带 sentinel 源块
        （行锚定防行内引用误命中·⚠️ accepted limitation：旧块后用户内容迁移丢一次·见函数内注释）；
      - 块未插入 → append 源块（缺补·首装·带 sentinel）。
    写盘：_atomic_write_text 原子写（round2 簇E·进程中断不留半截损坏）。

    fail-safe（§4.5）：源不可读 → 不覆盖（failsafe=True·不破坏现有 CLAUDE.md）。
    """
    pr = Path(project_root)
    src = Path(block_src) if block_src is not None else CLAUDE_MD_BLOCK
    try:
        block = Path(src).read_text(encoding="utf-8")
    except OSError:
        r = _item("CLAUDE.md", "failsafe",
                  f"CLAUDE.md §3 段收敛源不可读 {src}（fail-safe：保护 > 修漂移·不覆盖）",
                  "claude-md-block.md 源解析异常，§3 段收敛跳过（CLAUDE.md 保持不变）", False)
        r["failsafe"] = True
        return r

    block = block.rstrip("\n")
    proj_md = pr / "CLAUDE.md"
    cur = proj_md.read_text(encoding="utf-8") if proj_md.exists() else ""

    begin_idx = cur.find(_CLAUDE_MD_BLOCK_BEGIN_MARK)
    begin_count = cur.count(_CLAUDE_MD_BLOCK_BEGIN_MARK)
    end_count = cur.count(_CLAUDE_MD_BLOCK_END_MARK)

    # 有 BEGIN sentinel → 新格式块：须**唯一有序** BEGIN+END 配对才精确替换（round3 簇A 严格配对）。
    if begin_idx != -1:
        # END 在 BEGIN **之后**查找（消 round2 复检 路2 MED「END 在 BEGIN 前」乱序误命中）
        end_idx = cur.find(_CLAUDE_MD_BLOCK_END_MARK, begin_idx + len(_CLAUDE_MD_BLOCK_BEGIN_MARK))
        if end_idx != -1 and begin_count == 1 and end_count == 1:
            # 唯一有序配对 → 精确替换 BEGIN..END 之间为源块，块前 prefix + 块后 suffix 全保留
            block_end = end_idx + len(_CLAUDE_MD_BLOCK_END_MARK)
            new = cur[:begin_idx] + block + cur[block_end:]
            if new == cur:
                r = _item("CLAUDE.md", "ok", "项目 CLAUDE.md §3 段已 == 源（幂等 no-op 不写盘）",
                          "无需收敛（已一致）", True)
                r["failsafe"] = False
                return r
            _atomic_write_text(proj_md, new)
            r = _item("CLAUDE.md", "ok",
                      "已收敛项目 CLAUDE.md §3 段到 == claude-md-block.md 源"
                      "（sentinel 精确替换·块前+块后用户内容保留）",
                      "已收敛：§3 段漂移块替换为源（块外用户内容保留）", True)
            r["repaired"] = str(proj_md)
            r["failsafe"] = False
            return r
        # sentinel 配对异常（半 sentinel END 缺 / 多 BEGIN / 多 END / END 在 BEGIN 前）→ 报 broken
        #   交人工·**不** marker→EOF 吞块外用户内容（round3 簇A 治根·消 round2 复检 路2 HIGH·
        #   保护 > 修漂移·同 repair_global_ironlaw「内容冲突报人工不覆盖」纪律）。
        r = _item("CLAUDE.md", "broken",
                  f"项目 CLAUDE.md §3 块 sentinel 配对异常（BEGIN×{begin_count} / END×{end_count} / "
                  f"END在BEGIN后={end_idx != -1}）·疑被手动破坏",
                  "§3 自愈块 sentinel 损坏（半 sentinel / 多 sentinel / 乱序）·人工修复块标记后重跑"
                  "收敛（不自动覆盖·避免吞块外用户内容）", False)
        r["failsafe"] = False
        return r

    # round3 收尾 F1（复检路3 LOW）：孤 END（无 BEGIN 但有 END 残片）→ 报 broken（补 count 矩阵
    #   盲区·避免 append 后出现 3 sentinel 下次卡 broken·收敛幂等到稳态·与半 sentinel 报 broken 对称）。
    if end_count > 0:
        r = _item("CLAUDE.md", "broken",
                  f"项目 CLAUDE.md §3 块 sentinel 残片（BEGIN×0 / END×{end_count}·孤 END 无 BEGIN）·"
                  f"疑被手动破坏",
                  "§3 自愈块 sentinel 残缺（有 END 无 BEGIN）·人工清理残片后重跑收敛（不自动覆盖）", False)
        r["failsafe"] = False
        return r

    # 无 BEGIN sentinel → 旧格式迁移（历史装的·仅旧 marker 行首）→ 替换为带 sentinel 源块。
    #   行锚定 ^marker（re.MULTILINE）避免用户行内引用 marker 字面误命中（round1 路3 med）。
    #   ⚠️ accepted limitation（round3 Qiyi 拍板·复检路2 触发面订正）：旧块无可靠结束边界（块内含
    #   ## 标题·启发式不可靠）。触发面=所有 v3.3.0 前存量项目首次升级（都无 sentinel·都走本迁移
    #   分支）；丢失面=其中旧块后有用户内容者（旧块历史 append 末尾·块后多无内容·仅丢一次·迁移后
    #   带 sentinel 后续精确保留）→ 治根入 backlog（见 test ..._ideally_preserved xfail）。
    m = re.search(r"(?m)^" + re.escape(_CLAUDE_MD_BLOCK_MARKER), cur)
    if m is not None:
        prefix = cur[:m.start()]
        new = (prefix.rstrip("\n") + "\n\n" + block + "\n") if prefix.strip() else (block + "\n")
        _atomic_write_text(proj_md, new)
        r = _item("CLAUDE.md", "ok",
                  "已迁移项目 CLAUDE.md §3 旧块（无 sentinel）→ 带 sentinel 源块（后续精确替换）",
                  "已收敛：§3 旧块迁移为带 sentinel 源块", True)
        r["repaired"] = str(proj_md)
        r["failsafe"] = False
        return r

    # 块未插入 → append 源块（缺补·首装·带 sentinel）
    new = (cur.rstrip("\n") + "\n\n" + block + "\n") if cur.strip() else (block + "\n")
    _atomic_write_text(proj_md, new)
    r = _item("CLAUDE.md", "ok",
              "已按 claude-md-block.md 装入项目 CLAUDE.md §3 段（缺补·首装·带 sentinel）",
              "已收敛：claude-md-block 装入项目 CLAUDE.md", True)
    r["repaired"] = str(proj_md)
    r["failsafe"] = False
    return r


def _claude_md_section_synced(project_root: Path, block_src: Path = None) -> str:
    """只读谓词：项目 CLAUDE.md §3 封条块相对源的同步状态（镜像 converge_claude_md_section 判定）。

    ⚠️ 双实现同步铁律（与 converge_claude_md_section 判定逐分支镜像·改一处必同步另一处·由
      test_predicate_consistent_with_converge 锁定一致性）：本谓词只读判状态·converge 写盘收敛·
      两者 sentinel 提取 + 比对逻辑同源。check_claude_md（业务项目侧）复用本谓词消 check/repair 判据分叉
      （bugfix #1：check 原 _proj_claude_md_ok 关键词在位判据漏查封条块漂移·与 converge 覆盖收敛分叉）。

    ⛔ 不能整文件 SHA-256 比对：CLAUDE.md = 块前 prefix + BEGIN..END 封条块 + 块后 suffix·只比封条块==源
      （用户改块外内容不算 §3 漂移·与 converge no-op 判据 L2679「new == cur」同尺子）。

    返回（逐项 == converge_claude_md_section 对应分支）：
      - "synced"          ：唯一有序 BEGIN..END 封条块且替换后==当前（converge no-op·L2679）；
      - "drifted"         ：封条块存在但≠源 / 旧格式仅 marker 待迁移（converge 写盘覆盖 L2684 / 迁移 L2723）；
      - "sentinel_broken" ：封条配对异常（半/多/乱序 sentinel·孤 END）（converge 报 broken·L2695/L2706）；
      - "not_installed"   ：无封条无旧 marker（converge append 首装·L2732）；
      - "source_unreadable"：源块不可读（converge failsafe 不覆盖·L2657）。
    """
    src = Path(block_src) if block_src is not None else CLAUDE_MD_BLOCK
    try:
        block = Path(src).read_text(encoding="utf-8").rstrip("\n")
    except OSError:
        return "source_unreadable"
    proj_md = Path(project_root) / "CLAUDE.md"
    cur = proj_md.read_text(encoding="utf-8") if proj_md.exists() else ""
    begin_idx = cur.find(_CLAUDE_MD_BLOCK_BEGIN_MARK)
    begin_count = cur.count(_CLAUDE_MD_BLOCK_BEGIN_MARK)
    end_count = cur.count(_CLAUDE_MD_BLOCK_END_MARK)
    # 有 BEGIN → 须唯一有序 BEGIN+END 配对才精确替换（镜像 converge L2672-2675）
    if begin_idx != -1:
        end_idx = cur.find(_CLAUDE_MD_BLOCK_END_MARK, begin_idx + len(_CLAUDE_MD_BLOCK_BEGIN_MARK))
        if end_idx != -1 and begin_count == 1 and end_count == 1:
            block_end = end_idx + len(_CLAUDE_MD_BLOCK_END_MARK)
            new = cur[:begin_idx] + block + cur[block_end:]
            return "synced" if new == cur else "drifted"
        return "sentinel_broken"  # 半/多/乱序 sentinel（镜像 converge L2695）
    if end_count > 0:
        return "sentinel_broken"  # 孤 END 无 BEGIN（镜像 converge L2706）
    if re.search(r"(?m)^" + re.escape(_CLAUDE_MD_BLOCK_MARKER), cur):
        return "drifted"  # 旧格式仅 marker 待迁移（镜像 converge L2719-2723·converge 会写盘）
    return "not_installed"  # 无块（镜像 converge L2732 append 首装）


def converge_environment(project_root: Path, agents_target: Path = None,
                         src_agents: Path = None, src_pack: Path = None,
                         claude_md_block_src: Path = None) -> dict:
    """§4.1 收敛总入口：先判 is_self_repo 阶段，使用态才进三类收敛（agent+pack+CLAUDE.md 段）。

    ⚠️ Step2 预留总入口（round2 簇D 标注·消死代码歧义）：本函数**当前无生产调用方**——
      run_repair 主路径分散调 repair_prompts_hook / check_pack+repair_pack /
      converge_claude_md_section（§3 段已接主路径）。本统一入口待 Step2（agent 迁 plugin）作
      主路径唯一收敛编排。当前由叶子测试（AC5/AC6）驱动 stage 分流语义。

    §4.1 自愈分流（阶段最前置）：
      - 开发态（is_self_repo=True·stage=dev）→ 全面豁免收敛（exempt=True·保护 templates 源·
        走 dogfood 装载；pack 项目级自指豁免不装 .qiyi/pack/）。收敛从不写 templates 源
        → 「覆盖源原稿」风险物理不存在（§4.5）。
      - 使用态（is_self_repo=False·stage=usage）→ 进收敛（三类对象各收敛到 == 已发布版源）。

    回执 dict：stage(dev|usage) / exempt(bool) / results(各类收敛子回执 list)。
    """
    pr = Path(project_root)
    if not _is_usage_mode(pr):
        # 开发态：全面豁免收敛（保护 templates 源·走 dogfood）
        return {
            "stage": "dev",
            "exempt": True,
            "detail": ("is_self_repo()=True · 开发态全面豁免收敛 · 保护 templates 源 · "
                       "走 dogfood 装载（收敛从不写 templates 源）"),
            "results": [],
        }

    # 使用态：进三类收敛（agent + pack + CLAUDE.md §3 段）
    results = [
        converge_agents(agents_target=agents_target, src_agents=src_agents),
        converge_pack(pr, src_pack=src_pack),
        converge_claude_md_section(pr, block_src=claude_md_block_src),
    ]
    return {
        "stage": "usage",
        "exempt": False,
        "detail": "is_self_repo()=False · 使用态进收敛（agent + pack + CLAUDE.md §3 段）",
        "results": results,
    }


def _proj_claude_md_ok(text: str) -> bool:
    """项目 CLAUDE.md §3 在位的**唯一谓词**（消 #4：check 判 OK 与 repair
    幂等跳过必须用同一套条件，杜绝『check 判 ok 但 repair 幂等条件 False →
    直接调 repair 重复追加整段』）。
    谓词与 templates/claude-md-block.md 写入后实际内容一致（模板含
    『研发流程（canonical）』），故 repair 写入后必满足该谓词（幂等收敛）。"""
    return "研发流程" in text and "canonical" in text


def check_claude_md(project_root: Path) -> dict:
    """全局场景分流铁律 + 项目 §3 研发流程在位。

    §3 项目判据按 is_self_repo 分流（bugfix #1·消 check/repair 判据分叉）：
      - 业务项目（is_self_repo=False）：§3 走**封条块内容判据**（_claude_md_section_synced·对齐
        converge_claude_md_section 覆盖收敛不动点·封条块==源才 ok·漂移/未装→missing·sentinel 损坏→broken）。
        原 _proj_claude_md_ok「关键词在位」判据漏查封条块漂移（关键词在但内容≠源 → 假阴性 ok·repair 却覆盖）。
      - 开发仓（is_self_repo=True）：§3 保持「在位」判据（_proj_claude_md_ok·**豁免漂移**·对齐
        heal_self_repo §3 豁免·开发仓 CLAUDE.md 是手写工作副本·heal 不收敛·check 也不查漂移）。
    全局段优先级不变：全局缺场景分流 → broken（先于项目判定·原逻辑保持）。
    """
    gmd = _global_claude_md()
    global_ok = gmd.exists() and "场景分流" in _read(gmd)
    proj_md = project_root / "CLAUDE.md"
    if not global_ok:
        detail = f"global_scenario=missing; project_s3=（未判·全局优先）"
        return _item("CLAUDE.md", "broken", detail,
                     "全局 ~/.claude/CLAUDE.md 缺场景分流铁律，冲突需 Qiyi 人工确认（不自动改全局）", False)
    # 开发仓：§3 在位判据（豁免漂移·对齐 heal_self_repo §3 豁免）
    if is_self_repo(Path(project_root)):
        proj_ok = proj_md.exists() and _proj_claude_md_ok(_read(proj_md))
        if proj_ok:
            return _item("CLAUDE.md", "ok",
                         "全局场景分流铁律 + 项目 §3 在位（开发仓·豁免漂移·heal_self_repo §3 不收敛）", "", True)
        # W22-S2（#2）：repairable=False（对齐 heal_self_repo §3 豁免不收敛·消 check/repair 判据分叉
        #   「永远修不好的 missing 循环」——开发仓 CLAUDE.md 是手写工作副本·heal 不自动补 §3·
        #   故 check 也报不可自愈·需人工补段后重跑·非 auto-heal 可修）。
        return _item("CLAUDE.md", "missing", "global_scenario=ok; project_s3=missing（开发仓）",
                     "开发仓 §3 缺失·heal 豁免不自动补·需人工补段（按 templates/claude-md-block.md）后重跑", False)
    # 业务项目：§3 封条块内容判据（对齐 converge_claude_md_section 覆盖收敛·判据零分叉）
    state = _claude_md_section_synced(project_root)
    detail = f"global_scenario=ok; project_s3_section={state}（封条块判据·对齐 converge 覆盖收敛）"
    if state == "synced":
        return _item("CLAUDE.md", "ok", detail, "", True)
    if state == "sentinel_broken":
        return _item("CLAUDE.md", "broken", detail,
                     "项目 CLAUDE.md §3 封条 sentinel 损坏（半/多/乱序）·人工修复块标记后重跑收敛"
                     "（不自动覆盖·避免吞块外用户内容）", False)
    if state == "source_unreadable":
        return _item("CLAUDE.md", "broken", detail,
                     "§3 封条块源 claude-md-block.md 不可读·需 Qiyi 确认（不重造）", False)
    # drifted / not_installed → missing（converge_claude_md_section 可修：覆盖收敛 / 迁移 / 首装）
    return _item("CLAUDE.md", "missing", detail,
                 "项目 CLAUDE.md §3 封条块漂移/未装（≠源），auto-heal 收敛到==源"
                 "（converge_claude_md_section·sentinel 精确替换·块外用户内容保留）", True)


# ════════════════════════════════════════════════════════════════════════
# W26-S5 DP1（N1 · DR5=A · RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §1.3 + §1.6.3.2）：
#   双级 CLAUDE.md 独立校验——全局级 + 项目级分别报告·不混为一谈。
#   全局级 ~/.claude/CLAUDE.md（影响所有项目·用户私有配置）查三段：场景分流（紧急止血/故障治根/
#     计划开发）+ RFC 唯一评审面 + 六 agent 流程。缺/冲突 → **DR5 只报告 + 给补丁建议·不动手**
#     （fail-safe·skill 不越权写全局·守红线）。
#   项目级 <项目根>/CLAUDE.md 查编排要求段（既有 check_claude_md 承担·此处只引用其结论·分级标注）。
#   报告分级标注：返回 {global_level, project_level} 两键·明确标「全局级 X / 项目级 Y」。
# ════════════════════════════════════════════════════════════════════════

# 全局级 CLAUDE.md 三段编排纪律检查锚（N1·缺任一即非 ok·只报不改）。
_GLOBAL_CLAUDE_MD_SEGMENTS = (
    ("场景分流", "场景分流铁律（紧急止血 / 故障治根 / 计划开发三类）"),
    ("RFC", "RFC 唯一评审面（用户只在 RFC 评论审核）"),
    ("六 agent", "六 agent 流程（Planner/Generator/Evaluator/Reviewer/Deployer/Orchestrator）"),
)


def check_claude_md_global(project_root: Path) -> dict:
    """N1/DR5：双级 CLAUDE.md 独立校验·全局级只报不改（W26-S5-DP1）。

    全局级 ~/.claude/CLAUDE.md（用户私有配置·影响所有项目）查三段编排纪律——场景分流
    （紧急止血/故障治根/计划开发）+ RFC 唯一评审面 + 六 agent 流程；缺任一段 → 报非 ok +
    给补丁建议·**绝不自动改全局**（DR5=A fail-safe·skill 不越权写全局·守红线）。
    项目级 <项目根>/CLAUDE.md 复用既有 check_claude_md 结论（编排要求段 + agent 来源布局）。

    报告分级标注（N1 核心·不混为一谈）：返回 dict {global_level, project_level} 两行——
      - global_level: {level:'global', status, detail, advice, auto_fixed:False}（只读·恒不动手）；
      - project_level: 复用 check_claude_md(project_root) 结论 + level:'project' 标注。

    DR5 不动手铁律（与 W9/T1=B consent 闸同精神·更严）：全局级**纯只读**——不写、不补、不收敛·
      缺段只暴露 + 给「手工补什么」建议（用户自己决定改全局·skill 绝不越权动 Qiyi 私有全局配置）。
    跨平台：_global_claude_md() 走 _home() 运行时解析·可 monkeypatch 隔离·无硬编码 HOME。
    """
    gmd = _global_claude_md()
    gmd_text = _read(gmd) if gmd.exists() else ""
    # 全局级三段检查（缺任一即非 ok·只报不改）。
    missing_segs = [desc for token, desc in _GLOBAL_CLAUDE_MD_SEGMENTS if token not in gmd_text]
    if not gmd.exists():
        global_level = {
            "level": "global", "item": "CLAUDE.md(global)", "status": "missing",
            "detail": f"全局 {gmd} 不存在（缺编排纪律·影响所有项目）",
            "advice": (f"建议手工创建 ~/.claude/CLAUDE.md 并补三段编排纪律："
                       f"①场景分流（紧急止血/故障治根/计划开发）②RFC 唯一评审面 ③六 agent 流程"
                       f"（DR5：skill 不越权写全局·请 Qiyi 手工补·或参考全局 CLAUDE.md 模板）"),
            "auto_fixed": False,  # DR5 fail-safe：全局级只报不改·恒 False
        }
    elif missing_segs:
        global_level = {
            "level": "global", "item": "CLAUDE.md(global)", "status": "missing",
            "detail": f"全局 {gmd} 缺编排纪律段：{missing_segs}（影响所有项目·只报不改）",
            "advice": (f"建议手工在 ~/.claude/CLAUDE.md 补缺段：{missing_segs}"
                       f"（DR5 fail-safe：skill 不越权写全局·请 Qiyi 手工补段后重跑）"),
            "auto_fixed": False,  # DR5 fail-safe：只报不改
        }
    else:
        global_level = {
            "level": "global", "item": "CLAUDE.md(global)", "status": "ok",
            "detail": "全局 CLAUDE.md 三段编排纪律齐（场景分流 + RFC 唯一评审面 + 六 agent）",
            "advice": "", "auto_fixed": False,
        }
    # 项目级：复用既有 check_claude_md 结论（封条块自愈 / 开发仓豁免·块外建议归 N5/DR11）。
    proj_item = check_claude_md(project_root)
    project_level = dict(proj_item)
    project_level["level"] = "project"
    return {"global_level": global_level, "project_level": project_level}


def check_bmad() -> dict:
    """关键 bmad-* skill 可用（BMAD 是全局 Claude Code 环境，非 per-project）。"""
    roots = [_home() / ".claude" / "skills", _home() / ".claude" / "plugins"]
    found = False
    for r in roots:
        if not r.exists():
            continue
        try:
            for p in r.rglob("*"):
                try:
                    if p.is_dir() and "bmad" in p.name:
                        found = True
                        break
                except OSError:
                    continue  # 坏软链/权限拒绝单条跳过，不崩溃
        except OSError:
            continue  # rglob 遍历整体异常兜底
        if found:
            break
    if found:
        return _item("BMAD", "ok", "检测到 bmad-* skill（全局环境）", "", True)
    return _item("BMAD", "missing", "未检测到 bmad-* skill（~/.claude/skills|plugins，全局环境）",
                 "缺三方 BMAD 套件，需 Qiyi 安装（不可自动装第三方 skill）", False)


def _check_ship_gate() -> dict:
    """W22-S1（F3-B·消 ship-gate check 失明）：抽出 Step1 分支的 ship-gate 检查为 helper。

    把原 Step1 内联的 gate_exists / gate_prints 检查（含 subprocess --print-prompt 探测）
    抽成独立 helper，供 check_prompts_hook 三分支（STAGE_DEV / STAGE_USAGE_NEW / Step1）
    复用——根因：W21 加 STAGE_DEV / W20 加 STAGE_USAGE_NEW 两分支提前 return 只查 agent
    维度·**漏查 ship-gate** → 开发仓 + Step2 用户跑 `--mode check` 时 ship-gate 缺失/损坏/
    无法 --print-prompt 也假绿（门禁地基缺失却无信号·all_ok=True·rc=0）。

    返回 dict（不直接产 _item·由调用方决定如何归并进 prompts_hook detail）：
      - exists: bool   ship-gate 文件存在
      - prints: bool   --print-prompt 退 0 且 stdout 非空（可输出 prompt）
      - ok:     bool   exists and prints（ship-gate 健康）
      - detail: str    "qiyi-ship-gate.py exists=... print_prompt=..."（用户可见信号·含 "ship-gate"）

    judge 零分叉：与原 Step1 内联逻辑字节级等价（exists / prints 判定 + subprocess 参数不变），
    三分支共用同一 helper → check 侧 ship-gate 判据单一来源（消三分支各写一份的分叉风险）。
    """
    gate = _ship_gate()
    gate_exists = gate.exists()
    gate_prints = False
    if gate_exists:
        try:
            r = subprocess.run([sys.executable, str(gate), "__envcheck__",
                                "--project-root", str(SKILL_ROOT), "--print-prompt"],
                               capture_output=True, text=True, timeout=20)
            gate_prints = r.returncode == 0 and bool(r.stdout.strip())
        except Exception:
            gate_prints = False
    return {
        "exists": gate_exists,
        "prints": gate_prints,
        "ok": gate_exists and gate_prints,
        "detail": f"qiyi-ship-gate.py exists={gate_exists} print_prompt={gate_prints}",
    }


def _merge_ship_gate_into(agent_item: dict, sg: dict) -> dict:
    """W22-S1（F3-B）：把 ship-gate 检查结果并入 agent 维度 prompts_hook 结果（不升第 7 项）。

    STAGE_DEV / STAGE_USAGE_NEW 两分支原只产 agent 维度 _item（漏 ship-gate）。本 helper
    把 _check_ship_gate() 结果归并进**同一** prompts_hook 项（保 W20-round3「ship-gate 归并
    prompts_hook·不升独立 check 项」决策）：
      - ship-gate detail **始终追加**进 agent_item.detail（用户可见 ship-gate 状态·含 "ship-gate"）；
      - ship-gate 异常（not sg.ok）且 agent 维度本身 ok 时 → **降级**为 broken·repairable=False
        （消假绿·fail-closed 红灯·与 Step1 末尾「ship-gate 缺失/无输出 → broken」同模式·
        与 W20-round3 edge1「sg broken 不静默吞 → all_ok=False」同精神）；
      - ship-gate 正常（sg.ok）时 → agent 维度判据原样保留（⛔ 不误降级·AC8）；
      - agent 维度本身已非 ok（missing/broken）时 → 保留更严重的 agent 状态（ship-gate 信号仍并入 detail）。
    """
    merged = dict(agent_item)
    merged["detail"] = f"{agent_item.get('detail', '')}; {sg['detail']}"
    if not sg["ok"] and agent_item.get("status") == "ok":
        # agent 正确但 ship-gate 异常 → 降级 broken（消假绿·门禁地基缺失须浮出）
        merged["status"] = "broken"
        merged["repairable"] = False
        merged["repair_action"] = (
            "qiyi-ship-gate.py 缺失或 --print-prompt 无输出（门禁地基缺失），"
            "复用既有 hook 需 Qiyi 确认（不重造）")
    return merged


def check_prompts_hook(project_root: Path, agents_dir: Path = None,
                       templates_root: Path = None, plugin_root=None) -> dict:
    """全局 ~/.claude/agents/ 装齐 7 个自建 agent + qiyi-ship-gate.py（全局 hook）可 --print-prompt。
    RFC §4.1：自建 qiyi-* agent 必须装全局（不随 cwd/worktree），故 check 目标=全局，
    与 repair_prompts_hook 同目标（消除 v1『读 project_root 写全局 → 修了还报缺』根因）。
    签名保持 (project_root)：向后兼容 AC4；project_root 此项不再用于 agent 定位。
    消 #1②：新增可选 agents_dir（默认 None→_global_agents_dir()），供 run_repair
    在注入 agents_target 时让 check 与 repair **走同一解析点**（杜绝
    check 读 _global_agents_dir() 而 repair 写 agents_target 分叉）。
    默认分支与既有行为字节级一致（向后兼容 AC4）。

    W19-S1（§4.2 内容指纹·2026-06-02 拍板 SHA-256 **替换** P2B-S3 版本号比对）：
    由「版本号比对」改为 **SHA-256 内容指纹漂移判定**（_content_drifted）——落位 agent
    存在但 SHA-256 != plugin 源 → 报 drifted（需收敛覆盖·不问 version 问字节）；
    SHA-256 == 源 → 不报（幂等跳过）。templates_root 可注入（测试隔离指向 fake 模板根；
    默认 None→AGENTS_TEMPLATE_DIR 真实 plugin 模板），与 repair_prompts_hook 同源解析
    （check 判 drifted == repair 覆盖目标，恒等不变式）。
    替换动机（RFC §4.2 v0.13）：版本号比对漏「version 没变但内容被改」「version 高但内容
    错」两类（W19-S1-AC13 专验前者）；SHA-256 不问 version 问字节，两类缺口都消除。
    向后兼容（AC12）：签名保持；缺失仍 .exists() 判定；_landed_version_outdated 函数保留
    callable（不删·仅 check/repair 改不再调用），_parse_template_version 等版本解析保留。

    W20-S2-AC10（triage round3·check/repair 对称接入 Step2·防 main rc=1 误报）：
      加 plugin_root 参数（与 repair_prompts_hook 对称·同 _detect_agent_stage 解析点）——
      Step2 形态（使用态 + plugin 有原生 agents/ → STAGE_USAGE_NEW）正确状态**反转**为
      「agents_dir 无本 skill 管理残留」：
        - agents_dir 无 MANAGED_AGENT_NAMES 残留 → status=ok（空=Step2 正确·agent 走 plugin 级·
          **非** Step1 的「查 7 agent missing」）；
        - agents_dir 有 MANAGED_AGENT_NAMES 残留 → status=missing（报残留待清·复用 repairable=True
          路径让 run_repair 据此调 repair_prompts_hook Step2 删残留·语义为「不该有残留」非「缺件」）。
      其余 stage（DEV / USAGE_STEP1 / UNCERTAIN·含 plugin_root=None 默认）→ 沿用下方 Step1 旧逻辑
      （查 7 agent 在 + SHA-256 漂移·字节级不变·W19 既有测试零破坏）。
    ⚠️ **plugin_root 默认必须 None**（W19 零破坏铁律）：W19 既有测试 + run_check 默认调法不传
      plugin_root → None → _detect_agent_stage 在使用态返回 STAGE_USAGE_OLD → 走 Step1 旧逻辑
      → 既有「7 agent 装齐报 ok / 缺报 missing / drifted 报收敛」断言字节级不变；⛔ 禁把默认改成
      自动解析真实 plugin_root（会让既有测试在「使用态 + 真实 plugin 现有原生 agents/」下反转语义）。
      只 run_repair 复检 + main 显式传真实值 → check 走 Step2 语义（与 repair 侧对称·消复检矛盾）。"""
    agents_dir = Path(agents_dir) if agents_dir is not None else _global_agents_dir()
    # W20-S2-AC10：Step2 形态（使用态 + plugin 有原生 agents/）语义反转——正确状态 = 无残留。
    #   与 repair_prompts_hook 同 _detect_agent_stage 解析点（check/repair 对称·消复检矛盾）。
    #   plugin_root=None（默认·含 run_check + W19 既有测试）→ STAGE_USAGE_OLD → 跳过本分支
    #   走下方 Step1 旧逻辑（向后兼容·W19 零破坏）。
    _stage = _detect_agent_stage(Path(project_root), plugin_root=plugin_root)
    # ── 开发仓 STAGE_DEV 分支（bugfix·补 W21-FINISH-S3 已评审 STAGE_DEV 豁免在 check 侧的落地缺口）──
    #   根因：原 check_prompts_hook 只对 STAGE_USAGE_NEW 反转·STAGE_DEV **fallthrough** 到下方
    #   Step1 老逻辑查「全局缺 7」→ 开发仓 agent 在项目级/plugin 原生（非全局）→ 假阳性 missing
    #   （all_ok=False·与 repair 侧 heal_self_repo「全局缺 agent 是开发仓正确态」L1768 矛盾·check/repair 分叉）。
    #   正确态（== heal_self_repo S6 不动点·复用 _project_agents_installed 同 helper 保 check/repair 判据零分叉）：
    #     ① 项目级 .claude/agents/ 装齐全 MANAGED + SHA-256==源；② 全局无 MANAGED 残留 → ok。
    #   源同 repair：tdir_dev = templates_root or AGENTS_TEMPLATE_DIR == converge_source_root()/agents（同一路径）。
    #   ⛔ 不查全局缺 7（开发仓 agent 不放全局·查全局缺=假阳性）。ship-gate 不在本分支查（与
    #   STAGE_USAGE_NEW 同惯例·agent stage 分支只管 agent·ship-gate 是独立维度）。
    if _stage == STAGE_DEV:
        tdir_dev = Path(templates_root) if templates_root is not None else AGENTS_TEMPLATE_DIR
        proj_installed = _project_agents_installed(project_root, tdir_dev)
        global_residual = [n for n in MANAGED_AGENT_NAMES
                           if (agents_dir / f"{n}.md").exists()]
        detail = (f"开发仓 agent 走项目级（stage={STAGE_DEV}）：项目级 .claude/agents/ 装齐"
                  f"=={proj_installed}（全 MANAGED ==源）·全局残留={global_residual or 'none'}"
                  f"（开发仓正确态=项目级齐 + 全局无残留·agent 在项目级/plugin 原生非全局·⛔ 不查全局缺 7）")
        # W22-S1（F3-B）：补 ship-gate 检查（复用 _check_ship_gate helper·归并进 prompts_hook
        #   detail·不升第 7 项）——消「STAGE_DEV 只查 agent·ship-gate 缺失/无输出也假绿」失明。
        sg = _check_ship_gate()
        if proj_installed and not global_residual:
            return _merge_ship_gate_into(_item("prompts_hook", "ok", detail, "", True), sg)
        if not proj_installed:
            # F1（round2 对抗评审）：源不全（botched checkout / 误删 templates/agents）→ broken/repairable=False
            #   （镜像 heal_self_repo gate_level==WARN→broken·L1764）。消「repairable=True 永远修不好的
            #   missing 循环」：converge_agents_to_project 对缺/空源静默 skip → 项目级永装不齐 → 下次 check
            #   仍 missing·而 repair 侧 heal 早判 WARN→broken/不可自愈 → check/repair status+repairable 分叉。
            if not _source_agents_complete(tdir_dev):
                return _merge_ship_gate_into(_item("prompts_hook", "broken", detail,
                             f"开发仓 agent 源 templates/agents 不全（缺件/空源·疑 botched checkout）·"
                             f"converge 无法装齐项目级·需人工补源后重跑（不可自愈·非 auto-heal 可修）", False), sg)
            return _merge_ship_gate_into(_item("prompts_hook", "missing", detail,
                         f"开发仓项目级 .claude/agents/ 未装齐全 MANAGED（缺件或漂移 != 源）·"
                         f"auto-heal 装项目级（converge_agents_to_project）；{RESTART_NOTICE}", True), sg)
        # proj_installed=True 但全局有残留 → 报待清（解遮蔽·== heal_self_repo S6-2 清理目标）
        return _merge_ship_gate_into(_item("prompts_hook", "missing", detail,
                     f"开发仓全局 ~/.claude/agents/ 有本 skill 管理残留 {global_residual}（遮蔽 plugin/"
                     f"项目级）·auto-heal 清全局裸名解遮蔽（_clean_global_bare_agents·精确 10 名单非泛删"
                     f" qiyi-*）；{RESTART_NOTICE}", True), sg)
    if _stage == STAGE_USAGE_NEW:
        # Step2 正确状态 = agents_dir 无本 skill 管理残留（agent 走 plugin 级·全局副本会遮蔽 → 应无）。
        #   只查 MANAGED_AGENT_NAMES 精确 10 名单残留（与 _delete_residual_managed_agents 同名单·
        #   C3 约束 1·非泛查 qiyi-*——别 skill / 用户自建 qiyi-* 不计入残留·不报待清）。
        residual = [
            n for n in MANAGED_AGENT_NAMES
            if (agents_dir / f"{n}.md").exists()
        ]
        # W20-round3 EDGE-2（半迁移安装侧·与簇 D 删除侧对称·消假绿）：除查删除侧残留外，
        #   加 plugin 全 MANAGED 在位校验（安装侧）。_plugin_has_native_agents 用 any()（plugin 有
        #   任一 qiyi-*.md 即判 Step2），半迁移态（plugin/agents/ 只迁 7 核心·缺 qiyi-rfc-* 件套·
        #   qiyi-orchestrator）+ 纯净环境 → 这 3 个 agent 既不在 plugin（没迁）又不 cp（簇 A Step2
        #   跳过 rfc-agent cp）→ 旧逻辑只查 residual·residual=[]→ok → agent 消失却假绿。
        #   missing_native = MANAGED_AGENT_NAMES 中 plugin/agents/ 缺的原生 → 缺则报 missing
        #   （非 ok·消假绿）。⛔ 不自动 cp（半迁移是发布/开发问题·plugin 原生是发布物·人工补
        #   plugin/agents/·不运行时 cp 掩盖）。对称：check Step2 = 查删除侧残留（有残留→删）+
        #   查安装侧 plugin 缺原生（缺→报 missing）。
        native_dir = Path(plugin_root) / "agents"
        missing_native = [
            n for n in MANAGED_AGENT_NAMES
            if not (native_dir / f"{n}.md").is_file()
        ]
        detail = (f"plugin 原生 agents/ 生效（stage={STAGE_USAGE_NEW}）：agent 走 plugin 级·"
                  f"~/.claude/agents/ 本 skill 管理残留={residual or 'none'}（Step2 正确状态=无残留）·"
                  f"plugin 缺原生={missing_native or 'none'}（Step2 正确状态=plugin 全 MANAGED 在位）")
        # W22-S1（F3-B）：补 ship-gate 检查（复用 _check_ship_gate helper·归并进 prompts_hook
        #   detail·不升第 7 项）——消「STAGE_USAGE_NEW 只查 agent·ship-gate 缺失/无输出也假绿」失明。
        sg = _check_ship_gate()
        if not residual and not missing_native:
            # 删除侧无残留 + 安装侧全 MANAGED 在位 = Step2 正确状态（agent 走 plugin 级）→ ok
            return _merge_ship_gate_into(_item("prompts_hook", "ok", detail, "", True), sg)
        if residual:
            # 删除侧有残留 = 遮蔽 plugin 级 → 报待清（复用 missing/repairable=True 路径·run_repair
            #   据此调 repair_prompts_hook Step2 删残留解遮蔽·语义「不该有残留」非「缺件待装 7」）。
            #   半迁移 + 有残留时 missing_native 也并入提示（安装侧未完成·一并暴露）。
            fix = (f"plugin 原生 agents/ 已生效但 ~/.claude/agents/ 仍有本 skill 管理残留 {residual}"
                   f"（遮蔽 plugin 级）·删残留解遮蔽（Step2 治根·非装 7·精确 10 名单非泛删 qiyi-*）")
            if missing_native:
                fix += f"；另 plugin 缺原生 {missing_native}（半迁移·迁移未完成·需补 plugin/agents/）"
            return _merge_ship_gate_into(_item("prompts_hook", "missing", detail, f"{fix}；{RESTART_NOTICE}", True), sg)
        # 删除侧无残留但安装侧 plugin 缺原生（半迁移）→ 报 missing（安装侧未完成·消假绿）。
        #   ⛔ 不 cp（plugin 原生是发布物·人工补 plugin/agents/·repairable=True 让 run_repair 走
        #   repair 分支·repair Step2 删残留不 cp → 复检仍 missing → all_ok=False 报「需补 plugin」不崩）。
        return _merge_ship_gate_into(_item("prompts_hook", "missing", detail,
                     f"plugin 缺原生 {missing_native}（半迁移·迁移未完成·plugin 原生是发布物·"
                     f"需人工补 plugin/agents/·不运行时 cp 掩盖）；{RESTART_NOTICE}", True), sg)
    tdir = Path(templates_root) if templates_root is not None else AGENTS_TEMPLATE_DIR
    # 缺失（原 .exists() 判定·保持向后兼容）
    missing = [n for n in AGENT_NAMES if not (agents_dir / f"{n}.md").exists()]
    # W19-S1：已存在但 SHA-256 != 源 → drifted（内容指纹漂移·缺失项不重复计入·废版本号比对）
    drifted = [
        n for n in AGENT_NAMES
        if n not in missing
        and _content_drifted(agents_dir / f"{n}.md", tdir / f"{n}.md")
    ]
    # W22-S1（F3-B）：ship-gate 检查抽 helper（三分支共用·judge 零分叉）。
    sg = _check_ship_gate()
    gate_exists, gate_prints = sg["exists"], sg["prints"]
    detail = (f"agents_missing={missing or 'none'}; "
              f"agents_drifted={drifted or 'none'}; "
              f"{sg['detail']}")
    if not missing and not drifted and gate_exists and gate_prints:
        return _item("prompts_hook", "ok", detail, "", True)
    if missing:
        return _item("prompts_hook", "missing", detail,
                     f"全局 ~/.claude/agents/ 缺 {missing}，从 skill templates/agents 装入"
                     f"（RFC §4.1/§4.5/C1 §3.x）；{RESTART_NOTICE}", True)
    if drifted:
        # W19-S1：内容漂移（SHA-256 != 源）→ 收敛覆盖（status=missing 复用既有 repairable=True
        # 路径，run_repair 据此调收敛覆盖回源；语义为「需收敛」非「缺件」·废版本号比对）。
        return _item("prompts_hook", "missing", detail,
                     f"全局 ~/.claude/agents/ 内容漂移 {drifted}（SHA-256 != 源），从 skill "
                     f"templates/agents 收敛覆盖回源（不问 version 问字节）；{RESTART_NOTICE}", True)
    return _item("prompts_hook", "broken", detail,
                 "qiyi-ship-gate.py 缺失或 --print-prompt 无输出，复用既有 hook 需 Qiyi 确认（不重造）", False)


CLAUDE_MD_BLOCK = SKILL_ROOT / "templates" / "claude-md-block.md"
AGENTS_TEMPLATE_DIR = SKILL_ROOT / "templates" / "agents"
# W26-S1（P25·DR1·RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.7/§1.6.2.2）：pack 副本退役标记。
#   实证（W25 审计 P25）：业务项目 .qiyi/pack/ 副本**零消费方**——真业务读 plugin 安装位正本
#   （templates/pack/）/ 开发仓读 code-root templates/pack/·从不读 .qiyi/pack/ 副本。装副本反成
#   冗余漂移源（与正本可能不一致）。退役 = 业务仓不装 .qiyi/pack/ 副本（读 plugin 正本）+ DR1 heal
#   主动清已建的 .qiyi/pack/ 存量副本（清前 log 回执·可审计·类比 W25 flag 去点 / W23 后缀改名）。
PACK_RETIRED = True

PACK_TEMPLATE_DIR = SKILL_ROOT / "templates" / "pack"
# W25-S2（D5·RFC XZ4NwnFJlir6rFkSaOvcwB1jnTh §1.4）：pack 必含 RFC 起草薄模板
#   rfc.tmpl.md（D7=C·结构引用收敛器不复制 + 门禁 6 要素 + 契约三键占位）。
#   清单语义：check_pack / converge_pack 走 iterdir() 自动发现，本常量是
#   「rfc.tmpl.md 是必备成员」的**显式声明**——check_pack 据此守源缺失（防漏列），
#   完好判据沿用既有内容指纹（字节级一致 / SHA-256 == 源·W19 引擎·非形同虚设）。
PACK_REQUIRED_MEMBERS = (
    "contract.tmpl.yaml",
    "flag.tmpl.yaml",
    "rfc-approved.tmpl.ini",
    "uat.tmpl.md",
    "rfc.tmpl.md",          # ← W25-S2 新增（rfc.tmpl 薄模板·随 skill 分发）
    "artifact-layout.md",   # ← W25-S3 新增（工件目录协议权威源·随 skill 分发）
    "standard-docs.md",     # ← 内置标准文档格式（BRD/PRD/SRS/UC/US/Spec/ADR）
    "architecture-patterns.md",  # ← 架构模式选型（单体/微服务/事件驱动/CQRS）
    "api-design.md",        # ← API 设计规范（RESTful/GraphQL/gRPC）
    "database-design.md",   # ← 数据库设计规范（表设计/索引/分库分表/缓存）
    "security-architecture.md",  # ← 安全架构规范（认证鉴权/脱敏/密钥/审计）
    "scenario-routing.md",
    "skill-map.md",
    "feishu-sync.md",
)
# W9 分发自包含（RFC §13 Qiyi 2026-05-19 通过）：
#   T2=C 发布集随附精简版 ship-gate（仅 4 检查+print-prompt，去内部专属编排逻辑）
#   T1=B 全局铁律段模板复用 pack 的 scenario-routing.md（经用户明确同意才追加）
SHIP_GATE_TEMPLATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
IRONLAW_TEMPLATE = PACK_TEMPLATE_DIR / "scenario-routing.md"
# W12 memory 自包含分发（RFC §2.16.3 + 决策 16 · Qiyi 2026-05-21 通过）：
#   templates/memory/feedback_rfc_traps.md → ~/.claude/projects/.../memory/
#   （同 ship-gate 自愈分发模式·已存在非空跳过保护本地手改 / 完整版）。
# W27-S4：原 W12 三件套的另两件（A 层脚本 qiyi-planner-check.py + D 层 agent
#   qiyi-reviewer.md·及 B 层 qiyi-reviewer.md）整族删——模板路径常量 +
#   落位 helper + repair_rfc_* 自愈分发一并退役；存量全局残留由 orphan denylist 清。
#   memory 不在删除清单（MEMORY_DRIFT_NAMES 漂移收敛继续管）·仅保留 memory 一件。
RFC_TRAPS_MEMORY_TEMPLATE = SKILL_ROOT / "templates" / "memory" / "feedback_rfc_traps.md"


def _rfc_traps_memory_target() -> Path:
    """W12 memory 落位路径 ~/.claude/projects/.../memory/feedback_rfc_traps.md.

    Claude Code 多项目共享 ~/.claude/projects/<project_slug>/memory/ 路径——
    无固定 slug 时落在通用兜底位置 ~/.claude/memory/feedback_rfc_traps.md
    （用户从 D 层 agent prompt 读 memory_path 时主 agent 据 cwd 解析正确路径）.
    """
    # 默认走通用兜底路径，dispatch 时主 agent 据 cwd 解析具体 project slug
    return _home() / ".claude" / "memory" / "feedback_rfc_traps.md"


def repair_claude_md(project_root: Path, block_src: Path = None) -> dict:
    """D1/D4：按 templates/claude-md-block.md 补目标项目 CLAUDE.md §3 研发流程段。
    不动全局 ~/.claude/CLAUDE.md（冲突需 Qiyi 人工，见 check_claude_md）。
    幂等：已含研发流程段则不重复追加。"""
    src = Path(block_src) if block_src else CLAUDE_MD_BLOCK
    block = _read(src)
    proj_md = Path(project_root) / "CLAUDE.md"
    cur = _read(proj_md) if proj_md.exists() else ""
    # 幂等跳过条件 == check_claude_md 判 OK 条件（同一谓词 _proj_claude_md_ok，消 #4）
    if _proj_claude_md_ok(cur):
        return _item("CLAUDE.md", "ok", "项目 §3 研发流程段已在位（幂等跳过）",
                     "无需修复", True)
    new = (cur + ("\n\n" if cur and not cur.endswith("\n") else "") + block) if cur else block
    proj_md.parent.mkdir(parents=True, exist_ok=True)
    proj_md.write_text(new, encoding="utf-8")
    r = _item("CLAUDE.md", "ok",
              "已按 templates/claude-md-block.md 补项目 CLAUDE.md §3 研发流程段",
              "已修复：claude-md-block 写入项目 CLAUDE.md", True)
    r["repaired"] = str(proj_md)
    return r


def _repair_prompts_hook_step1_copy(target: Path, tdir: Path) -> dict:
    """Step1 copy 模式专属 cp 主体（§4.4③ W20-S2 从 repair_prompts_hook 函数体移出·行为零变）。

    plugin 无原生 agents/（Step1 copy 模式）时落位 7 qiyi-* agent 到 agents target——
    旧→覆盖（SHA-256 漂移）/ 缺→装入 / 多→清理遮蔽（denylist）。逻辑逐字沿用 W19-S1
    实现（移位非改写·AC8 向后兼容：plugin_root=None 默认仍走此函数·W1-W19 测试零破坏）。

    ⚠️ W20-S2 D4：cp（模板内容 write 到 agents·`srcs[n]` 主体）逻辑住此 Step1 专属函数，
      不再住 repair_prompts_hook 函数体（AC5 条1 grep 静态断言主函数体无 srcs[n]）。

    ADV-W10-08（Round 2）：逐 agent 跳过已存在非空——与 repair_ship_gate『已存在非空跳过』
    纪律对齐。用户手改 agent / 本地完整版不被静默覆盖。回执含 repaired（已装）+ skipped
    （已存在非空跳过）+ cleaned（废弃遮蔽清理）三列表，让调用方可观测。

    W19-S1（§4.2 内容指纹·SHA-256 **替换** 版本号比对）：升级「已存在非空跳过」纪律为
    SHA-256 内容指纹收敛——已存在但 SHA-256 != plugin 源 → 覆盖回源（收敛到 == 源·治
    「旧版永驻」+「version 没变内容改」+「version 高内容错」三类漂移）；SHA-256 == 源 →
    跳过（幂等不重复写盘）。"""
    # 消 #3（高危）：原子写——先全量校验全部应装 src 存在，**再**开始写。
    # 杜绝『写了半套到真实全局 ~/.claude/agents/ 才 return broken』的
    # 不可自愈污染（broken/repairable=False 时目标目录零写入）。
    contents = {}
    for n in AGENT_NAMES:
        src = tdir / f"{n}.md"
        if not src.exists():
            return _item("prompts_hook", "broken",
                         f"agent 模板缺失 {src}（skill 自身不完整）；"
                         f"原子校验未通过，目标 0 写入（不污染全局 agents）",
                         "skill templates/agents 不全，需 Qiyi 确认（不重造）", False)
        contents[n] = src.read_text(encoding="utf-8")
    # 全部 src 就位后才落盘
    target.mkdir(parents=True, exist_ok=True)
    installed = []
    skipped = []
    for n in AGENT_NAMES:
        dst = target / f"{n}.md"
        src_path = tdir / f"{n}.md"
        # ADV-W10-08 + W19-S1（SHA-256 内容指纹收敛·废版本号比对）：已存在非空 →
        # SHA-256 内容指纹决定覆盖 or 跳过。
        #   ① 缺失/空壳 → 装（缺则装语义不变）；
        #   ② 已存在非空且 SHA-256 != 源（内容漂移）→ 覆盖回源（收敛·治旧版永驻 +
        #      version 没变内容改 + version 高内容错三类）；
        #   ③ 已存在非空且 SHA-256 == 源 → 跳过（幂等不重复写盘）。
        if dst.exists() and dst.stat().st_size > 0:
            if _content_drifted(dst, src_path):
                # W19-S1 收敛覆盖：内容漂移（SHA-256 != 源）→ 写入源（收敛到 == 源）
                dst.write_text(contents[n], encoding="utf-8")
                installed.append(n)
                continue
            # SHA-256 == 源 → 跳过（已一致·幂等不重复写盘）
            skipped.append(str(dst))
            continue
        dst.write_text(contents[n], encoding="utf-8")
        installed.append(n)
    # W19-S1（§4.1 收敛三动作之「多→清理」·round2 簇B 闭合删除）：清理落位本 skill 历史废弃
    # agent（_CONVERGE_ORPHAN_DENYLIST 内·如 qiyi-agent-watchdog）→ 解遮蔽。复用
    # _cleanup_orphan_agents（未知 qiyi-* / qiyi-rfc-* 件套 / 用户自有非 qiyi- 一律保留·不误删）。
    cleaned = _cleanup_orphan_agents(target)
    detail = (f"已装 {len(installed)} 个 qiyi-* agent → {target}"
              f"（{len(installed)}/{len(AGENT_NAMES)}; "
              f"skipped={len(skipped)} 已存在非空跳过保护; "
              f"cleaned={len(cleaned)} 废弃遮蔽清理）；{RESTART_NOTICE}")
    r = _item("prompts_hook", "ok", detail,
              f"已修复：{len(installed)} 个 qiyi-* agent 装入全局 agents 目录"
              f"（{len(skipped)} 个已存在非空跳过保护 · {len(cleaned)} 个废弃遮蔽清理）；"
              f"{RESTART_NOTICE}", True)
    r["repaired"] = [str(target / f"{n}.md") for n in installed]
    r["skipped"] = skipped
    r["cleaned"] = cleaned
    return r


def repair_prompts_hook(project_root: Path, agents_target: Path = None,
                        templates_root: Path = None, plugin_root=None) -> dict:
    """agent 落位修复（§4.1 stage_split_step2 分流壳·W20-S2 治根扩展非重写）。

    RFC §4.1：默认目标 = 全局 ~/.claude/agents/（运行时 _global_agents_dir() 解析，与
    check_prompts_hook 同目标）。agents_target 可注入（测试指向 tmp_path），或
    QIYI_AGENTS_TARGET 环境变量注入隔离；二者均未给则走真实全局默认。

    W20-S2（§4.1 自愈分流 + §4.4③·RFC v0.13 Step2）：本函数从「单一 cp 实现」升级为
    「四态分流壳」——先 _detect_agent_stage(project_root, plugin_root) 判阶段，再按阶段处置：
      - STAGE_DEV（开发态·is_self_repo=True）→ 全面豁免（§4.1 先判开发态·走 dogfood）：
        只报告·deleted=[]·不动 ~/.claude/agents/（保护 templates 源·AC7）；
      - STAGE_USAGE_NEW（使用态 + plugin 有原生 agents/）→ Step2 治根：删 ~/.claude/agents/
        本 skill 管理残留解遮蔽（_delete_residual_managed_agents 精确 10 名单·非泛删 qiyi-*·
        AC1/AC2/AC4）；⛔ **不再 cp**（plugin 级生效·治根·AC5 条2）；
      - STAGE_USAGE_OLD（使用态 + plugin 无原生 / plugin_root=None 默认）→ Step1 copy 模式
        （旧覆盖 / 缺装入 / 多清理·保留 W19 现状·_repair_prompts_hook_step1_copy·AC3）；
      - STAGE_UNCERTAIN（plugin 路径解析失败·阶段误判）→ fail-closed：只报告·deleted=[]·
        不删任何 ~/.claude/agents/ 文件（保护 > 修漂移·§8 风险表·AC6）。

    向后兼容（AC8·测试 docstring L33-36 铁律）：plugin_root=None 默认（生产 main + W19
      既有测试路径均不注入 plugin_root）→ _detect_agent_stage 在使用态返回 STAGE_USAGE_OLD
      → 沿用 Step1 copy 旧行为（W1-W19 既有测试零破坏）；只有显式注入有原生 agents/ 的
      plugin_root 才进 Step2 删残留分支（防破坏 W19 既有「7 agent 装齐 / agent 升级覆盖」断言）。

    回执 dict 加 stage（四态可观测·调用方读 rep["stage"]）+ deleted（Step2 删残留路径回执·
    其余阶段为 []）。⛔ §13 consent 闸：本函数只动 agent 模板落位物，绝不碰全局 CLAUDE.md
    铁律段（与 repair_global_ironlaw 物理隔离·不传 consent 零改全局）。"""
    tdir = Path(templates_root) if templates_root else AGENTS_TEMPLATE_DIR
    if agents_target is not None:
        target = Path(agents_target)
    else:
        # 单一解析点 _global_agents_dir()（已含 QIYI_AGENTS_TARGET 覆盖逻辑），
        # 与 check_prompts_hook 同源 → 检查目标恒等修复目标。
        target = _global_agents_dir()

    stage = _detect_agent_stage(Path(project_root), plugin_root=plugin_root)

    # STAGE_DEV：开发态全面豁免（§4.1 先判 is_self_repo·走 dogfood·不动 agents·AC7）
    if stage == STAGE_DEV:
        r = _item("prompts_hook", "ok",
                  f"开发态豁免（is_self_repo=True·stage={stage}）：不进 Step2 删残留·走 dogfood·"
                  f"agent 源在 templates/agents/（不动 {target}）",
                  "开发仓自指·agent 模板源在 templates/agents/·无需收敛全局副本（豁免保护·走 dogfood）",
                  False)
        r["stage"] = stage
        r["deleted"] = []
        return r

    # STAGE_UNCERTAIN：plugin 路径解析失败 → fail-closed 只报告不动手（§8 阶段误判守卫·AC6）
    if stage == STAGE_UNCERTAIN:
        r = _item("prompts_hook", "broken",
                  f"plugin 路径解析失败（stage={stage}·fail-closed）：阶段判定不确定·"
                  f"只报告不删除任何 {target} 文件（保护 > 修漂移）",
                  "plugin 路径解析失败·fail-closed 守卫触发·需 Qiyi 核实 plugin 根（不擅动全局副本）",
                  False)
        r["stage"] = stage
        r["deleted"] = []
        return r

    # STAGE_USAGE_NEW：plugin 有原生 agents/ → 删 ~/.claude/agents/ 本 skill 管理残留解遮蔽。
    #   ⛔ **不再 cp**（plugin 级生效·治根·AC5 条2）；只删精确 10 名单（非泛删 qiyi-*·AC4）。
    if stage == STAGE_USAGE_NEW:
        target.mkdir(parents=True, exist_ok=True)
        # W20-round2 簇 D（HIGH-2·半迁移误删护栏）：传 plugin_root → 逐 agent 配对校验（有替身才删）。
        #   _plugin_has_native_agents 用 any()（plugin 有任一即 Step2），半迁移态（plugin/agents/ 只迁 5）
        #   若无条件删全 MANAGED → 未迁移 5 个全局副本消失（plugin 无原生 + 全局删 = agent 全没）。传 plugin_root
        #   让删除引擎只删有 plugin 替身的 agent·未迁 agent 残留保留（防消失）。全迁移态全部有替身 → 全删不变。
        deleted = _delete_residual_managed_agents(target, plugin_root=plugin_root)
        detail = (f"plugin 原生 agents/ 生效（stage={stage}）：删 {len(deleted)} 个本 skill 管理"
                  f"残留解遮蔽 → {target}（精确 10 名单·非泛删 qiyi-*·半迁移逐 agent 配对有替身才删）；"
                  f"不再 cp（plugin 级生效·治根）")
        r = _item("prompts_hook", "ok", detail,
                  f"已删 {len(deleted)} 个 ~/.claude/agents/ 本 skill 管理残留解遮蔽"
                  f"（plugin 原生 agents/ 已生效·{RESTART_NOTICE}）", True)
        r["stage"] = stage
        r["deleted"] = deleted
        return r

    # STAGE_USAGE_OLD（含 plugin_root=None 默认·向后兼容 AC3/AC8）：Step1 copy 模式
    #   （旧覆盖 / 缺装入 / 多清理·保留 W19 现状·cp 主体在 _repair_prompts_hook_step1_copy）。
    r = _repair_prompts_hook_step1_copy(target, tdir)
    r["stage"] = stage
    r.setdefault("deleted", [])  # Step1 不删残留·deleted=[]（回执字段恒在·调用方可观测）
    return r


def check_pack(project_root: Path, templates_root: Path = None) -> dict:
    """pack 在位检查（W26-S1 P25/DR1 退役改造·原 check_sixpack「查装齐」）。

    P25 退役（RFC §1.6.2.2 业务仓 check 判据正本）：业务项目 **.qiyi/pack/ 不该有副本**——
    真业务读 plugin 安装位正本（templates/pack/）·.qiyi/pack/ 副本零消费方·装副本反成冗余漂移源。
    判定：
      - 业务项目（is_self_repo=False）存量 .qiyi/pack/ 副本存在 → **missing**（退役·该 DR1 清·读 plugin 正本）；
        无副本 → ok（正确态·读 plugin 正本）；
      - pack 源（templates/pack/）缺失 / 缺必备成员 → broken（防源被误删·供 repair 守源·W25-S2 D5）。

    CHORE-1（治根 2026-05-27 误装事故）：is_self_repo() 真时 pack = report-only exempt
      （开发仓有 templates/pack/ 源·绝不装 .qiyi/pack/ 副本·豁免最前置）。
    """
    # CHORE-1 guard：开发仓自指识别 → pack auto-heal 豁免（D2 a 推荐·最前置）
    if is_self_repo(Path(project_root)):
        return _item("pack", SELF_REPO_EXEMPT_MSG,
                     f"is_self_repo()=True · 三判据 AND 全 ✅ · pack auto-heal skipped · "
                     f"{SELF_REPO_EXEMPT_MSG}",
                     "开发仓自指（qiyi-aicoder-env 自身仓）· pack 模板源在 templates/pack/，"
                     "无需装 .qiyi/pack/ 副本", False)
    sdir = Path(templates_root) / "pack" if templates_root else PACK_TEMPLATE_DIR
    if not sdir.exists():
        return _item("pack", "broken", f"pack 模板源目录缺失 {sdir}",
                     "skill templates/pack 不存在，需 Qiyi 确认（不重造）", False)
    src_files = sorted(p for p in sdir.iterdir() if p.is_file())
    # W25-S2（D5）：显式守源必备成员——rfc.tmpl.md 等 PACK_REQUIRED_MEMBERS 缺源 → broken
    #   （防 pack 源被误删后 check 因 iterdir 只剩残集而「形同虚设」判 ok）。
    src_names = {p.name for p in src_files}
    src_missing = [m for m in PACK_REQUIRED_MEMBERS if m not in src_names]
    if src_missing:
        return _item("pack", "broken",
                     f"pack 源缺必备成员 {src_missing}（含 rfc.tmpl.md? 检查 {sdir}）",
                     "skill templates/pack 缺必备模板，需 Qiyi 确认（不重造）", False)
    # W26-S1 P25 退役：业务项目 .qiyi/pack/ 存量副本检查——存在即 missing（该清·读 plugin 正本）。
    target_dir = Path(project_root) / ".qiyi" / "pack"
    if target_dir.exists():
        # A1-14（W27-S2 DP9）：.qiyi/pack 为普通文件（非目录）时 is_dir+try 包护不崩——
        #   原直接 iterdir() 对普通文件抛 NotADirectoryError 裸 traceback 崩 check。
        #   异常形态报 missing（状态可读·非静默 ok）+ 可读 detail·repair_pack 可清。
        if not target_dir.is_dir():
            detail = (f"pack 异常形态（A1-14）：{target_dir} 是普通文件非目录"
                      f"（预期为目录或不存在）·该清理后回退役正确态（读 plugin 正本）")
            return _item("pack", "missing", detail,
                         "异常 .qiyi/pack 普通文件·跑 auto-heal/repair 由 repair_pack 清"
                         "（P25 退役态·读 plugin 正本·不装副本）", True)
        try:
            stale = sorted(p.name for p in target_dir.iterdir() if p.is_file())
        except OSError as e:
            # try 包护（A1-14 配套）：目录不可读等 OS 异常 → 报 broken 不裸崩
            return _item("pack", "broken",
                         f"pack 存量副本目录不可读（A1-14 包护）：{target_dir}（{e}）",
                         "目录不可读·需 Qiyi 确认（权限/损坏·不盲动）", False)
        detail = (f"pack 退役（P25·DR1）：业务项目存量 .qiyi/pack/ 副本存在 {target_dir}"
                  f"（{len(stale)} 件：{stale[:6]}）·副本零消费方·真业务读 plugin 正本（templates/pack/）")
        return _item("pack", "missing", detail,
                     f"业务项目 .qiyi/pack/ 存量副本退役（P25）·跑 auto-heal/repair 由 repair_pack 主动清"
                     f"（DR1 清存量·读 plugin 正本·不装副本）", True)
    # 无存量副本 = 正确态（读 plugin 正本·不装副本）。
    detail = (f"pack 退役态正确：业务项目无 .qiyi/pack/ 副本（{target_dir} 不存在）·读 plugin 正本"
              f"（templates/pack/·源在位 {len(src_files)} 件）")
    return _item("pack", "ok", detail, "", True)


def repair_pack(project_root: Path, templates_root: Path = None) -> dict:
    """pack DR1 清存量（W26-S1 P25/DR1 退役改造·原 repair_sixpack「装副本」）。

    P25 退役（RFC §3.7/§1.6.2.2·DR1 Qiyi 第 11 轮追问「退役要清存量」）：业务项目**不装** .qiyi/pack/
    副本（读 plugin 正本）·**主动清**已建的 .qiyi/pack/ 存量副本（清前 log 回执·可审计·类比 W25 flag
    去点 / W23 后缀改名退役清存量）。
      - 业务项目存量 .qiyi/pack/ 存在 → 清整个 .qiyi/pack/（cleaned 回执列已清文件·log 可审计）；
      - 无存量 → no-op（cleaned=[]·已是正确退役态·读 plugin 正本）。

    ⚠️ 开发仓（is_self_repo=True）：pack 源在 templates/pack/·绝不在 .qiyi/pack/ 装副本·亦无存量可清
      （exempt·与 check_pack guard 对称·防误清开发仓 templates）。
    templates_root 保留参数（向后兼容签名·退役后清存量不再用源装·仅守源存在性）。
    """
    pr = Path(project_root)
    # 开发仓豁免：pack 源在 templates/pack/·无 .qiyi/pack/ 副本·exempt 不动手（与 check_pack 对称）。
    if is_self_repo(pr):
        r = _item("pack", SELF_REPO_EXEMPT_MSG,
                  f"is_self_repo()=True · pack 退役清存量豁免 · 开发仓源在 templates/pack/ · "
                  f"无 .qiyi/pack/ 副本可清",
                  "开发仓自指·pack 源在 templates/pack/·无需清 .qiyi/pack/（豁免保持）", False)
        r["cleaned"] = []
        r["repaired"] = []
        return r
    # round2 修（medium·违 fail-soft·与 converge_pack 同口径）：原裸 shutil.rmtree(str(target_dir))
    #   对 symlink-to-dir 抛 OSError 崩溃 / 权限 / TOCTOU → 复用 _clean_stale_pack_dir robust 原语
    #   （_remove_pile_path：symlink 分流 unlink 不跟随删目标 + onerror/onexc 回调 + 失败明细可审计）。
    target_dir = pr / ".qiyi" / "pack"
    cleaned, cleaned_failed = _clean_stale_pack_dir(target_dir)
    detail = (f"pack DR1 清存量（P25 退役）：清业务项目 .qiyi/pack/ 存量副本 {len(cleaned)} 件 → {target_dir}"
              f"（读 plugin 正本 templates/pack/·不装副本）" if cleaned
              else f"pack 退役态正确：业务项目无 .qiyi/pack/ 存量副本（{target_dir} 不存在）·无需清（读 plugin 正本）")
    if cleaned_failed:
        detail += f"·⚠️ 清失败 {len(cleaned_failed)} 项（fail-soft 不崩溃·明细见 cleaned_failed）"
    r = _item("pack", "ok", detail,
              "已清 .qiyi/pack/ 存量副本（P25 退役·DR1 清存量·读 plugin 正本·不装副本）" if cleaned
              else "pack 已是退役正确态（无 .qiyi/pack/ 副本·读 plugin 正本）", True)
    r["cleaned"] = cleaned
    r["cleaned_failed"] = cleaned_failed  # fail-soft 清失败明细回执（symlink/权限/竞态·可审计）
    r["repaired"] = cleaned  # 兼容适配层 repaired 口径（DR1 清存量动作=真动手·changed 口径纳入）
    return r


# W17-S1（路 2 round 2 治根 · RFC §4 §2.5.2 + UAT-1）：dev/ 骨架接入 auto-heal。
#
# 治根：把 dev/ 骨架建立接入 run_repair（= auto-heal 唯一编排路径）。
#
# P2B-S1（A1 · RFC v0.3 §2.5 · 2026-06-01 评审通过）反转 W17-S1 自指豁免：
#   现状 is_self_repo() 真时 skip 不建 dev/——豁免本意「不污染开发仓 git」，
#   实际反让 plugin 根最脏（21 裸 untracked 散落产物）。A1 改为**自指仓也建 dev/**
#   并收编散落开发产物（破豁免盲区）。pack 豁免不变（pack 是装给业务项目的
#   备件，开发仓本就有源，装 .qiyi/pack/ 才是污染；dev/ 反之——收编后开发仓更干净）。
#
# W26-S2（DR15=A·RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.12）：dev/ 顶层一级骨架退役。
#   核实（读真代码 + artifact-layout.md 唯一权威源）：dev/ 顶层 staging/rfc-preview/subagent-share
#   = W21 老设计·W25 加 per-W（dev/{W}/）后**无消费方**（六 agent IO 全走 dev/{W}/subagent-share/·
#   顶层无消费方·呼应根因 A 来源未收敛 / C 新规范未自检：立了 per-W 没退旧骨架·文档/代码/协议三方矛盾）。
#   DR15=A 退役：DEV_SKELETON_SUBDIRS 改空 tuple（顶层三子目录不再建/查）·check_dev_skeleton 轻量化
#   为查 dev/ 根存在性（保 run_check 6 维度契约·W20-round3·只把「查顶层三子目录」改「查 dev/ 根」）·
#   per-W 子结构由固定步骤 5b repair_per_w_skeleton 建（对齐 artifact-layout.md per-W 唯一正本）。
#   配套清存量（N5·空壳 dev/staging、dev/rfc-preview 自动清归 N5/W26-S5·本 S2 只退役不再建/查）。
DEV_SKELETON_SUBDIRS = ()

# P2B-S1（A1）dev/ 收编白名单——开发**产物档案**收进 dev/ 一处（对齐 UAT L24 + RFC §2.5）。
# 范围 = UAT L24 明确列举的散落开发产物：contract*/stories.yaml/sprint-status.yaml/
#        docs/uat/.evidence/.*-staging/RESUME.md + RFC §2.5 评估档案 .rfc-preview/。
# 分两类：精确名（单文件/目录）+ glob 通配（.*-staging 类临时 staging 目录）。
#
# ⛔ 收编范围铁律（不擅自越界）：
#   1) 成品边界 6 项 + .git/.claude-plugin/skills（marketplace 发布物）—— 见 CONVERGE_DEV_NEVER；
#   2) **运行时控制信号文件不收编**——rfc-approved.ini（dev-agent 开工 gate，CLAUDE.md 明文绑
#      「项目根」·W27-S5 去点改名·兼容期双认旧名 .rfc-approved）
#      + dispatch 握手 flag（.dev-done/.unit-pass/.mock-integration-pass/.planner-done/
#      .evaluator-pass/.agent-done/.agent-heartbeat 等新旧各代名·全在 NEVER 名单）。这些是活跃运行时信号、位置语义绑定项目根，
#      收编进 dev/ 会破坏主 agent gate 检查约定（UAT L24 散落产物清单亦不含它们）。
#      ⚠️ 位置语义区分（round2 #B·与 W27-S1 _STRAY_ROOT_STALE_FLAGS 并存不矛盾）：上述 flag 的
#      「活跃握手信号」语义在现行 per-W 布局指 **dev/{W}/subagent-share/{story}/ 内的同名文件**
#      （W25-D17 起 flag 落 per-story 目录）；**项目根裸放**的旧点名六项（.dev-done/.unit-pass/
#      .mock-integration-pass/.evaluator-pass/.agent-done/.agent-heartbeat）= W25 per-W 隔离前历史
#      残留（零消费方）→ 由 N5 scan_stray_artifacts 定性「过时可清」。同名不同位定性相反·谁也不
#      覆盖谁：本铁律只管「收编绝不搬」（搬 = 破坏 gate 兼容期双认检查面），清不清归 N5 白名单
#      精确匹配另行处置（rfc-approved.ini / planner-done.ini——兼容期双认旧点名
#      .rfc-approved/.planner-done——仍是活跃信号·不在 N5 过时名单）。
CONVERGE_DEV_EXACT = (
    "contract.yaml",
    "stories.yaml", "sprint-status.yaml", "RESUME.md",
    "docs", "uat",
    ".evidence", ".rfc-preview",
)
# glob 通配类：.*-staging（如 .R2-staging / .W15-staging）+ contract-*.yaml 历史快照
# （如 contract-W13.yaml；contract-*.yaml 要求有 "-"，不误伤 contract.yaml）。
CONVERGE_DEV_GLOBS = (".*-staging", "contract-*.yaml")
# 成品边界 + 运行时控制文件——收编绝不触碰（即便误入白名单也兜底排除）。
CONVERGE_DEV_NEVER = (
    # 成品边界 6 项（§5.2）
    "SKILL.md", "selftest.py", "checks", "templates", ".gitignore", "dev",
    # marketplace 发布物 + git 元数据
    ".git", ".claude-plugin", "skills",
    # 运行时控制信号（位置绑定项目根 · 收编破坏 gate/dispatch 握手）
    # ⚠️ round2 #B 位置语义：下方旧点名 flag 列在本 NEVER 名单仅表「收编绝不搬」；其中六项
    #   （.dev-done 等·见 _STRAY_ROOT_STALE_FLAGS）**项目根裸放**形态已是 W25 per-W 隔离前
    #   历史残留（活跃握手信号在 dev/{W}/subagent-share/{story}/ 内）→ N5 另路定性「过时可清」。
    #   两名单定性相反是位置不同所致·并存不矛盾·谁也不覆盖谁。
    # W27-S5（DR8=A·RFC ZqPkwOgZSiFEIRkyWDOcwUHznCd）：.rfc-approved → rfc-approved.ini
    #   去点改名（Mac/Obsidian 可见）。gate/heal 兼容期双认（read_active_w /
    #   qiyi-ship-gate.autodetect_artifact_root 先认新名·无则回退旧名）·收编兜底两名都护·
    #   新落地一律写新名。
    ".rfc-approved", "rfc-approved.ini",
    # 旧名（无后缀 · 存量 card-bus/ai-approval/go2cloud-handle/multi-device 等历史产物）
    ".dev-done", ".unit-pass", ".mock-integration-pass",
    ".planner-done", ".evaluator-pass", ".agent-done", ".agent-heartbeat",
    # W23-S3（D4 兼容期双认 · RFC Qme7wX4e6iINS2kl9mmc67HZnGg §1.4 · 评审通过 2026-06-08）：
    #   新落地 flag 用 .yaml 后缀新名（类型末段化）· gate 兼容期同时认旧名 + 新名·避免
    #   一刀切误判存量历史产物。
    # TODO 旧名退役版本待定（N 值 RFC 未定 · 本次只双认不移除）— 退役时删上面无后缀旧名条目。
    ".dev-done.yaml", ".unit-pass.yaml", ".mock-integration-pass.yaml",
    ".planner-done.yaml", ".evaluator-pass.yaml", ".agent-done.yaml", ".agent-heartbeat.yaml",
    # W25-S7（D17 flag 去点 rename · RFC XZ4NwnFJlir6rFkSaOvcwB1jnTh §3.13 · 评审通过 2026-06-09）：
    #   去点新名（Mac/Obsidian Finder 可见）为交付态目标·新落地用新名· gate/收编兜底兼容期
    #   同时认去点新名 + 点前缀旧名（D11 grep 全仓同步散落常量·与 qiyi-ship-gate.GENERATOR_FLAG_NAMES 同源）。
    "dev-done.yaml", "unit-pass.yaml", "mock-integration-pass.yaml",
    "planner-done.yaml", "evaluator-pass.yaml", "agent-done.yaml", "agent-heartbeat.yaml",
    # W27-S5：.planner-done → planner-done.ini 去点改名（Planner 双层评估汇总 + triage 记录·
    #   现行落 dev/{W}/ 下）。收编兜底新旧双认（旧点名 .planner-done 在上方旧名行已护）·
    #   新落地一律写新名。
    "planner-done.ini",
)


def _converge_dev_artifacts(project_root: Path, dev_root: Path) -> list:
    """P2B-S1（A1）：把项目根散落开发产物收编进 dev/ 一处（幂等 · 不覆盖 · 不碰成品）。

    收编对象 = CONVERGE_DEV_EXACT 精确名 ∪ CONVERGE_DEV_GLOBS 通配命中，
    且 ∉ CONVERGE_DEV_NEVER（成品边界兜底）。

    幂等语义（AC3）：
      - 目标 dev/<name> 已存在 → 跳过该项不移动（不覆盖已收编内容、不抛）；
      - 根上已无该产物（首次已收编）→ 自然跳过（无回执）。
    返回 moved: list[str]（本轮真实移动的 dev/ 目标路径回执，喂 repaired[]）。

    跨平台：shutil.move 走 Path；不写 "/" 字面拼接。stdlib-only（NFR16）。
    """
    pr = Path(project_root)
    never = set(CONVERGE_DEV_NEVER)

    # 收集本轮待收编候选（精确名 + glob），去重 + 排除成品边界。
    candidates = []
    seen = set()
    for name in CONVERGE_DEV_EXACT:
        if name in never or name in seen:
            continue
        if (pr / name).exists():
            candidates.append(name)
            seen.add(name)
    for pattern in CONVERGE_DEV_GLOBS:
        for hit in sorted(pr.glob(pattern)):
            name = hit.name
            if name in never or name in seen:
                continue
            candidates.append(name)
            seen.add(name)

    moved = []
    for name in candidates:
        src = pr / name
        dst = dev_root / name
        if dst.exists():
            # 幂等：目标已收编 → 跳过不覆盖（AC3 不破坏已收编内容）。
            continue
        # shutil.move 跨文件/目录统一（dst 不存在时直接搬入 dev/ 下同名）。
        shutil.move(str(src), str(dst))
        moved.append(str(dst))
    return moved


# W25-S4（D9=D · RFC XZ4NwnFJlir6rFkSaOvcwB1jnTh §1.6）：per-W 子文件夹隔离接线。
#
#   现状 dev/ 一级骨架（staging/rfc-preview/subagent-share）所有 W 共用一处·历史 W 工件
#   互相覆盖（W24 编排「移动后锚指旧路径」复发根因之一）。D9=D 改为**每个 W 一个自包含
#   dev/{W}/ 子文件夹**（artifact_root=dev/{W}·源头消除覆盖·历史 W 留底不被覆盖）。
#
#   PER_W_SKELETON_SUBDIRS：dev/{W}/ 下 per-W 自包含子结构（与 artifact-layout.md 场景 A/B 对齐）。
#     contract/stories/sprint-status = Planner 写的契约 / Story 清单 / 迭代状态目录位；
#     docs = RFC 镜像；uat = UAT 骨架；subagent-share = 六 agent 协同区（{story}/{agent}/）。
#
#   DEFAULT_ARTIFACT_ROOT 与 ship-gate qiyi-ship-gate.py DEFAULT_ARTIFACT_ROOT 同源约定（"dev"）：
#     Orchestrator 传门禁 --artifact-root=per_w_artifact_root({W})（如 dev/W25·per-W 隔离接线）。
DEFAULT_ARTIFACT_ROOT = "dev"

PER_W_SKELETON_SUBDIRS = (
    "contract", "stories", "sprint-status",
    "docs", "uat", "subagent-share",
)


def project_dir_overview(project_root: Path) -> dict:
    """W26-S5（N2·DR6=A·RFC §1.3 / §3.6）：项目目录框架现状 section（check 报告新增·只读）。

    把「dev/{W} 树摘要 + 活跃 W + 工件落位 + .sky 残留」做成独立 section 暴露进 check 报告——
    让用户一眼看清项目目录框架现状（per-W 隔离落位 / 哪个 W 活跃 / 有无 .sky 身份残留），治
    「目录现状不可见·用户不知工件落哪」盲区（N2）。**真探测**文件系统·非硬编码 W 清单。

    ⚠️ 契约红线（test_project_dir_overview_in_check_report）：本 section **独立**·**绝不**进
      run_check 的 6 维度 list（CLAUDE.md/BMAD/prompts_hook/pack/dev_skeleton/global_identity）——
      run_check 仍恒返回 6 项·N2 section 由 main check-only 输出层单独并入（不污染 6 项契约）。

    返回 dict（三键·均真探测）：
      - dev_tree   : dict{W名: {has_contract, stories(子产物名 list 摘要)}}·真扫 dev/ 下 ^W\\d+$ 子目录
        （非硬编码·缺 dev/ → 空 dict）；按 W 名排序便于阅读。
      - active_w   : str·活跃 W = dev/ 下**最大编号且含 contract.yaml** 的 W（无则 ""·真探测非读
        rfc-approved.ini（双认旧名 .rfc-approved）·目录现状口径：哪个 W 真有 contract 在开发）。
      - qiyi_residue: list[str]·.qiyi/ 残留摘要（探测 root/.qiyi/ 下文件/子目录名·身份/存量副本残留
        可见·空 / 无 .qiyi/ → []）。
    跨平台：全程 Path API·只读 iterdir/is_dir/is_file·绝不写任何文件（check 只读铁律）。
    """
    pr = Path(project_root)
    dev_root = pr / "dev"
    dev_tree: dict = {}
    active_w = ""
    if dev_root.is_dir():
        # 真探测 dev/ 下 ^W\d+$ 子目录（非硬编码 W 清单）·按编号收集。
        w_entries = []
        try:
            children = sorted(dev_root.iterdir(), key=lambda p: p.name)
        except OSError:
            children = []
        for child in children:
            if not child.is_dir():
                continue
            if not re.fullmatch(r"W\d+", child.name):
                continue
            has_contract = (child / "contract.yaml").is_file()
            # 子产物摘要（per-W 落位可见·只列直接子项名·不递归全树·摘要口径）。
            try:
                sub_names = sorted(p.name for p in child.iterdir())
            except OSError:
                sub_names = []
            dev_tree[child.name] = {
                "has_contract": has_contract,
                "artifacts": sub_names,
            }
            # 活跃 W 候选：含 contract.yaml 的 W（按编号取最大）。
            if has_contract:
                w_num = int(child.name[1:])  # W26 → 26
                w_entries.append((w_num, child.name))
        if w_entries:
            active_w = max(w_entries, key=lambda t: t[0])[1]
    # .qiyi/ 残留摘要（身份 user.yaml / 存量副本 pack 等残留可见·只读探测）。
    qiyi_residue: list = []
    qiyi_dir = pr / ".qiyi"
    if qiyi_dir.is_dir():
        try:
            qiyi_residue = sorted(p.name for p in qiyi_dir.iterdir())
        except OSError:
            qiyi_residue = []
    return {
        "dev_tree": dev_tree,
        "active_w": active_w,
        "qiyi_residue": qiyi_residue,
    }


def read_active_w(project_root: Path) -> str:
    """W25-S4（D9=D）：读当前活跃 W 编号（来源 = 项目根 rfc-approved.ini 的 STORY= 字段）。

    rfc-approved.ini 是单 Story 周期 gate（CLAUDE.md 明文绑「项目根」·含 STORY=W25 行）。
    用它定位本轮 per-W 子文件夹（heal 据此建 dev/{W}/）。

    W27-S5（DR8=A）兼容双认：去点改名 .rfc-approved → rfc-approved.ini（Mac/Obsidian 可见）。
    presence 优先——先认新名 rfc-approved.ini·新名不在位才回退旧名 .rfc-approved（存量项目
    不断链）；新名在位即以其内容为准（不串读旧名内容）。新落地一律写新名。

    返回 W 编号字符串（如 "W25"）；两名皆缺 / 缺 STORY 字段 / 不可读 → 返回 ""（调用方据此
    软跳过 per-W 建骨架·不阻塞·fail-soft）。逐行精确匹配 STORY=·strip 容错空白/CRLF。

    round2 防御（W25-S4）：W 值必匹配 ^W\\d+$（纯 W + 数字·W 命名空间专属·D5 铁律）。
    非法/陈旧值（路径穿越 ../ / 带子任务后缀 W25-S1 / 非 W 前缀 EPIC-3 / 裸 W）→ 返回 ""·
    防陈旧 gate 标记取错 W + per_w_artifact_root/repair_per_w_skeleton mkdir 路径穿越逃逸隔离。

    W27-S5 round2（与 gate 侧 autodetect_artifact_root 同构）：
      A 损坏字节 fail-soft——文件存 GBK/二进制时 UnicodeDecodeError 原只捕 OSError 会穿透崩
        heal（W27-S2 M2 同型债）→ 捕获扩 (OSError, UnicodeDecodeError)（本文件既有 M2 风格）；
      B 双名并存 stderr 提示——presence 优先静默忽略旧名是调试黑洞 → 并存时告警一行
        （写 stderr 防污染 stdout JSON·单名在位不告警防噪声）。
    """
    pr = Path(project_root)
    rfc = pr / "rfc-approved.ini"
    legacy = pr / ".rfc-approved"
    if rfc.is_file():
        if legacy.is_file():
            # round2-B：双名并存提示（仍按 presence 优先读新名·行为不变·只补可见性）
            print("⚠️ 检测到 rfc-approved.ini 与 .rfc-approved 并存·已用新名·建议清旧名",
                  file=sys.stderr)
    else:
        rfc = legacy
    if not rfc.is_file():
        return ""
    try:
        text = rfc.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        # round2-A：损坏字节不穿透·fail-soft 返回 ""（调用方软跳过 per-W 建骨架）
        return ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("STORY="):
            w = stripped[len("STORY="):].strip()
            # ^W\d+$ 校验：拒绝路径穿越 / 子任务后缀 / 非 W 前缀 / 裸 W（fail-soft 返回 ""）
            if not re.fullmatch(r"W\d+", w):
                return ""
            return w
    return ""


def per_w_artifact_root(w_id: str) -> Path:
    """W25-S4（D9=D）：返回 per-W artifact_root = DEFAULT_ARTIFACT_ROOT/{W}（如 dev/W25）。

    Orchestrator 据此把门禁 qiyi-ship-gate.py 的 --artifact-root 传 dev/{W}（per-W 隔离接线）。
    DEFAULT_ARTIFACT_ROOT 当前 "dev"（与 ship-gate DEFAULT_ARTIFACT_ROOT 同源约定·D9=D）。
    返回相对路径（相对 project_root）·跨平台 Path（不写 "/" 字面拼接）。
    """
    return Path(DEFAULT_ARTIFACT_ROOT) / w_id


def repair_per_w_skeleton(project_root: Path, w_id: str) -> dict:
    """W25-S4（D9=D）auto-heal：建 dev/{W}/ per-W 子文件夹骨架（幂等·不覆盖·历史 W 留底）。

    建 dev/{W}/ + PER_W_SKELETON_SUBDIRS（contract/stories/sprint-status/docs/uat/
    subagent-share）。幂等 mkdir(exist_ok=True)：重复跑不抛、不破坏已有内容（已写工件保留）；
    只建本 W 的 dev/{W}/，**绝不碰** dev/{其他W}/（per-W 隔离·D9 源头消除覆盖）。

    返回 _item dict（item="per_w_skeleton"）：status="ok" + repaired 回执（dev/{W} 根 + 子结构）。

    W26-S2（P19·RFC §1.4·纵深防御）：**函数内补 w_id 纵深校验**（^W\\d+$ 正则）——read_active_w
    已在「读 rfc-approved.ini（双认旧名 .rfc-approved）」处校验·但 repair_per_w_skeleton 可被
    直接调用（绕过 read_active_w）→
    纵深校验防陈旧 gate 标记取错 W + mkdir 路径穿越逃逸隔离（w_id='../escape' 会 mkdir 到
    project_root 外）。非法 w_id（路径穿越 / 子任务后缀 W26-S1 / 非 W 前缀 EPIC-3 / 裸 W）→
    status="broken" fail-closed 不建（不 mkdir 逃逸·repaired=[]）。
    """
    pr = Path(project_root)
    # P19 纵深校验：w_id 必匹配 ^W\d+$（W 命名空间专属·D5 铁律）·非法拒绝（防 mkdir 路径穿越逃逸）。
    if not re.fullmatch(r"W\d+", str(w_id)):
        r = _item("per_w_skeleton", "broken",
                  f"非法 w_id '{w_id}'（须 ^W\\d+$·拒路径穿越 / 子任务后缀 / 非 W 前缀 / 裸 W）",
                  "w_id 校验失败·fail-closed 不建 per-W 骨架（防 mkdir 逃逸隔离·P19 纵深校验）", False)
        r["repaired"] = []
        return r
    w_root = pr / DEFAULT_ARTIFACT_ROOT / w_id
    w_root.mkdir(parents=True, exist_ok=True)
    built = []
    for sub in PER_W_SKELETON_SUBDIRS:
        (w_root / sub).mkdir(parents=True, exist_ok=True)
        built.append(sub)
    detail = (f"per-W 子文件夹骨架已建 → {w_root}（子结构 {built}）"
              f"；artifact_root={per_w_artifact_root(w_id)}")
    r = _item("per_w_skeleton", "ok", detail,
              f"已建 dev/{w_id}/ per-W 自包含骨架（{PER_W_SKELETON_SUBDIRS}）·历史 W 留底不覆盖",
              True)
    r["repaired"] = [str(w_root)] + [str(w_root / s) for s in built]
    return r


def check_dev_skeleton(project_root: Path) -> dict:
    """只读检查：dev/ 根存在性（W26-S2 DR15 退役顶层骨架·轻量化）。

    W26-S2（DR15=A·RFC §3.12）：退役 dev/ 顶层一级骨架（DEV_SKELETON_SUBDIRS=()·原 staging/
    rfc-preview/subagent-share 无消费方）→ check_dev_skeleton **只查 dev/ 根存在性**（保 run_check
    6 维度契约·W20-round3·只把「查顶层三子目录」改「查 dev/ 根」·不破 6 项结构）。per-W 子结构
    （dev/{W}/）heal-on-demand 由固定步骤 5b repair_per_w_skeleton 建·不进 check（对齐 artifact-layout.md）。

    P2B-S1（A1）反转 W17-S1 自指豁免：is_self_repo() 真时不再 report-only exempt——自指仓与业务
    项目统一检查 dev/ 根（破豁免盲区）。供 run_check（--mode check）与 repair_dev_skeleton 复用。

    dev/ 根在 → ok；缺 → missing（repair_dev_skeleton 可修）。
    """
    pr = Path(project_root)
    dev_root = pr / "dev"
    # DR15：DEV_SKELETON_SUBDIRS=() → missing 只可能含 "dev"（顶层三子目录已退役·不再查）。
    missing = [sub for sub in DEV_SKELETON_SUBDIRS
               if not (dev_root / sub).is_dir()]
    if not dev_root.is_dir():
        missing = ["dev"] + missing
    detail = (f"dev_skeleton root={dev_root}; "
              f"missing={missing or 'none'}（DR15 退役顶层骨架·只查 dev/ 根）")
    if not missing:
        return _item("dev_skeleton", "ok", detail, "", True)
    return _item("dev_skeleton", "missing", detail,
                 "业务项目缺 dev/ 根，跑 auto-heal/repair 由 repair_dev_skeleton 建（per-W 子结构由 5b 建）",
                 True)


def repair_dev_skeleton(project_root: Path) -> dict:
    """auto-heal：建 dev/ 根 + 收编散落产物（W26-S2 DR15 退役顶层骨架·只建 dev/ 根）。

    W26-S2（DR15=A·RFC §3.12）：退役 dev/ 顶层一级骨架（DEV_SKELETON_SUBDIRS=()）→ repair_dev_skeleton
    **只确保 dev/ 根**（不再建顶层 staging/rfc-preview/subagent-share·无消费方）。per-W 子结构
    （dev/{W}/ + contract/stories/sprint-status/docs/uat/subagent-share）由固定步骤 5b
    repair_per_w_skeleton 建（对齐 artifact-layout.md per-W 唯一正本·消文档/代码/协议三方矛盾）。

    P2B-S1（A1）收编散落开发产物**保留**（contract*/stories.yaml/docs/uat/.evidence/.*-staging/
    RESUME.md → dev/ 一处·破「豁免反让 plugin 根最脏」盲区·与顶层骨架退役正交·收编 ≠ 建顶层骨架）。
    收编经 CONVERGE_DEV_NEVER 兜底排除 6 项成品 + .git + .claude-plugin + skills。

    返回 _item dict（item="dev_skeleton"）：status="ok" + repaired 回执（dev/ 根 + 本轮收编产物路径·
    DR15 后不含顶层三子目录）。自指仓不返回 SELF_REPO_EXEMPT_MSG（A1 破豁免·统一 ok 语义）。
    """
    pr = Path(project_root)
    dev_root = pr / "dev"
    dev_root.mkdir(parents=True, exist_ok=True)
    # DR15：DEV_SKELETON_SUBDIRS=() → 不再建顶层三子目录（built 恒空·per-W 子结构由 5b 建）。
    built = []
    for sub in DEV_SKELETON_SUBDIRS:
        (dev_root / sub).mkdir(parents=True, exist_ok=True)
        built.append(sub)
    # A1 收编散落开发产物进 dev/ 一处（幂等 · 不覆盖 · 不碰成品边界·与 DR15 退役顶层骨架正交保留）。
    converged = _converge_dev_artifacts(pr, dev_root)
    detail = (f"dev/ 根已建 → {dev_root}（DR15 退役顶层骨架·只建 dev/ 根）"
              f"；收编散落产物 {len(converged)} 项")
    r = _item("dev_skeleton", "ok", detail,
              "已修复：dev/ 根建立（DR15 退役顶层 staging/rfc-preview/subagent-share·per-W 子结构由 5b 建）"
              "+ 收编散落开发产物进 dev/",
              True)
    r["repaired"] = ([str(dev_root)]
                     + [str(dev_root / s) for s in built]
                     + converged)
    return r


# W26-S5（N5·DR8=C·RFC §1.6.5 / §3.8）：目录健康分级清理——退役顶层骨架名（DR15 已退役·
#   无消费方·dev/ 顶层不该再有）。空壳 → 过时可清（自动清）；非空（有历史 W 产物误落顶层）→
#   散落待收编（给建议·不自动清·DR8=C 存疑保守）。
_RETIRED_DEV_TOP_DIRS = ("staging", "rfc-preview", "subagent-share")
# N5 四种健康状态标识（DR8=C·中文健康态·一眼可读）。
_HEALTH_OK = "✅ 正常"
_HEALTH_COLLECT = "📦 散落待收编"
_HEALTH_STALE = "⚠️ 过时可清"
_HEALTH_UNEXPECTED = "❌ 不该存在"


# W27-S1（A1-11）：OS 垃圾文件名（Finder/Explorer 自动生成·非用户产物·空壳判定忽略）。
_OS_JUNK_FILES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini", ".localized"})


def _dir_is_empty_shell(d: Path) -> bool:
    """判定目录是否为空壳（递归无任何文件·只有空子目录也算空壳）。

    DR8=C「明确过时自动清」前置：退役顶层骨架（staging/rfc-preview）只有在**空壳**时才自动清——
    一旦有文件（历史 W 产物误落）就不是空壳·改给建议（散落待收编·不自动清·保守守安全铁律）。
    W27-S1（A1-11）：空壳判定忽略 .DS_Store / Thumbs.db 等 OS 垃圾——只含 OS 垃圾的退役骨架
    仍算空壳（可自动清·清整目录时 OS 垃圾随目录一起清）；含任一真文件则非空壳（保守不自动清）。
    """
    try:
        for p in d.rglob("*"):
            if p.is_file() and p.name not in _OS_JUNK_FILES:
                return False
    except OSError:
        return False  # 不可读 → 保守当非空壳（不自动清·宁可不清不误删）
    return True


# ════════════════════════════════════════════════════════════════════════
# W27-S1（DP3·N5 接线·AC-S1-3 验收靶）：项目根已知历史残留名单。
#   白名单**精确匹配**（绝不泛扫点前缀——rfc-approved.ini 及其双认旧名 .rfc-approved 等活跃
#   运行时 gate 信号绝不报·与 W19 簇B「denylist 白名单删」同精神）。9 项验收靶按 DR8=C 分两级：
#   - 明确过时（旧点名 flag·W25-D17 去点退役·现行布局 flag 落 dev/{W}/subagent-share/
#     {story}/generator/·项目根点 flag 零消费方）→ ⚠️ 过时可清 + auto_clean（heal 自动清）；
#   - 存疑档案（历史评审/RFC 草稿/git 备份·内容不可逆）→ ❌ 不该存在·给建议·绝不自动清。
# ════════════════════════════════════════════════════════════════════════
_STRAY_ROOT_STALE_FLAGS = (
    ".agent-done", ".agent-heartbeat", ".dev-done", ".unit-pass",
    ".mock-integration-pass", ".evaluator-pass",
)
_STRAY_ROOT_SUSPECT_ARTIFACTS = (".review", ".chore-1-rfc.md", ".git.zombie-bak")


def scan_stray_artifacts(project_root: Path) -> dict:
    """W26-S5（N5·DR8=C·RFC §1.6.5）：目录检查 + 分级清理（四种健康状态·只读探测 + 自动清清单）。

    扫 dev/ 顶层 + 业务仓 .qiyi/ 存量·按四种健康状态分类（DR8=C 分级·明确过时自动清 + 存疑给建议）：
      - ✅ 正常        ：dev/{W} per-W 真产物（^W\\d+$·开发仓 dev/ 手写真产物·**绝不碰**·不进 auto_clean）；
      - 📦 散落待收编  ：退役顶层骨架非空壳（历史 W 产物误落顶层·给建议手工收编·不自动清·保守）；
      - ⚠️ 过时可清    ：退役顶层骨架空壳（DR15 退役·无消费方·自动清）+ 业务仓 .qiyi/pack 存量副本（P25 退役·可清）；
      - ❌ 不该存在    ：dev/ 顶层未知项（非 ^W\\d+$ 非退役名·存疑·给建议·不自动清·保守）。

    ⚠️ 安全铁律（两条·test_stray_artifacts_*）：
      1) **开发仓 dev/{W} 真产物绝不进 auto_clean**——dev/W26/contract.yaml 等是手写真产物·清了不可逆·
         per-W 目录一律标 ✅ 正常·绝不出现在 auto_clean（任何 /W{n} 形态都不进）。
      2) **业务仓 src/ 绝不碰**——src/ 是业务代码·本函数**根本不扫 src/**（只扫 dev/ 顶层 + .qiyi/pack）·
         src/ 永不进 items 更不进 auto_clean（绝不碰 src/ 安全边界）。
         业务仓 .qiyi/pack 存量副本（qiyi-aicoder-env 自己建的·P25 退役）才可清。

    返回 dict（只读探测·auto_clean 是「明确过时自动清清单」·调用方据此决定是否清·本函数不删）：
      - items     : list[dict{health, path, detail}]·全分类清单（四种健康态·可观测全暴露）；
      - auto_clean: list[str]·明确过时自动清清单（仅 ⚠️ 过时可清 项进·dev/{W}/src/ 绝不进·安全）。
    跨平台：全程 Path API·只读 iterdir/rglob/is_dir/is_file·绝不写任何文件（DR8 分级·清由调用方/repair 做）。
    """
    pr = Path(project_root)
    items: list = []
    auto_clean: list = []

    # ── dev/ 顶层分级（per-W 真产物 ✅ / 退役骨架空壳 ⚠️ / 退役骨架非空 📦 / 未知 ❌）──
    dev_root = pr / "dev"
    if dev_root.is_dir():
        try:
            children = sorted(dev_root.iterdir(), key=lambda p: p.name)
        except OSError:
            children = []
        for child in children:
            name = child.name
            rel = f"dev/{name}"
            if not child.is_dir():
                # round2（修复 4·可见性盲区）：dev/ 顶层散落「文件」（非目录·如历史残留
                #   dev/contract-W13.yaml / 误落 dev/notes.txt）原被 continue 直接跳过 → 在 N5
                #   健康态报告完全不可见（与 N5/DR8『目录健康可见』初衷相悖）。改为进 items 标
                #   ❌ 不该存在·可观测可见——但**绝不进 auto_clean**（保守不自动删文件·守安全
                #   铁律·历史残留/真产物文件清了不可逆·交用户人工核实或 repair 收编兜底）。
                items.append({"health": _HEALTH_UNEXPECTED, "path": rel,
                              "detail": "dev/ 顶层散落文件（非目录·存疑·建议人工核实/收编进 "
                                        "dev/{W}·不自动清·保守守安全）"})
                continue
            if re.fullmatch(r"W\d+", name):
                # 安全铁律 1：per-W 真产物 → ✅ 正常·绝不进 auto_clean（手写真产物·清不可逆）。
                items.append({"health": _HEALTH_OK, "path": rel,
                              "detail": "per-W 真产物（手写·绝不碰·DR8 安全铁律）"})
            elif name in _RETIRED_DEV_TOP_DIRS:
                if _dir_is_empty_shell(child):
                    # ⚠️ 过时可清：退役顶层骨架空壳（DR15 退役·无消费方·自动清）。
                    items.append({"health": _HEALTH_STALE, "path": rel,
                                  "detail": "退役顶层骨架空壳（DR15 退役·无消费方·明确过时可自动清）"})
                    auto_clean.append(rel)
                else:
                    # 📦 散落待收编：退役顶层骨架非空（历史 W 产物误落·给建议·不自动清·保守）。
                    items.append({"health": _HEALTH_COLLECT, "path": rel,
                                  "detail": "退役顶层骨架非空壳（历史 W 产物误落·建议手工收编进 dev/{W}·不自动清）"})
            else:
                # ❌ 不该存在：dev/ 顶层未知项（非 W 非退役名·存疑·给建议·不自动清·保守）。
                items.append({"health": _HEALTH_UNEXPECTED, "path": rel,
                              "detail": "dev/ 顶层未知项（存疑·建议人工核实·不自动清·保守守安全）"})

    # ── 业务仓 .qiyi/pack 存量副本（P25 退役·可清）——⚠️ 仅业务仓（开发仓 exempt 无存量·绝不碰 src/）──
    #   安全铁律 2：本函数根本不扫 src/（只扫 dev/ + .qiyi/pack）→ src/ 永不进 items / auto_clean。
    if not is_self_repo(pr):
        qiyi_pack = pr / ".qiyi" / "pack"
        if qiyi_pack.is_dir():
            rel = ".qiyi/pack"
            items.append({"health": _HEALTH_STALE, "path": rel,
                          "detail": "业务仓 .qiyi/pack 存量副本（P25 退役·qiyi-aicoder-env 建·读 plugin 正本·可清）"})
            auto_clean.append(rel)

    # ── 项目根已知历史残留（W27-S1·AC-S1-3 验收靶 9 项·白名单精确匹配·绝不泛扫点前缀）──
    #   rfc-approved.ini（双认旧名 .rfc-approved）/ 新名 flag 等活跃运行时信号**不在名单**
    #   → 绝不报（安全·与 W19 簇B 同精神）。
    for name in _STRAY_ROOT_STALE_FLAGS:
        target = pr / name
        if target.exists() or target.is_symlink():
            items.append({"health": _HEALTH_STALE, "path": name,
                          "detail": "项目根旧点名 flag 残留（W25-D17 去点退役·现行 flag 落 "
                                    "dev/{W}/subagent-share/{story}/generator/·零消费方·"
                                    "明确过时·建议清理·heal 可自动清）"})
            auto_clean.append(name)
    for name in _STRAY_ROOT_SUSPECT_ARTIFACTS:
        target = pr / name
        if target.exists() or target.is_symlink():
            items.append({"health": _HEALTH_UNEXPECTED, "path": name,
                          "detail": "项目根历史残留档案（存疑·内容不可逆·建议人工核实后收编进 "
                                    "dev/{W}/ 或删除·不自动清·保守守安全）"})

    return {"items": items, "auto_clean": auto_clean}


def heal_stray_artifacts(project_root: Path, failed_out=None) -> dict:
    """W27-S1（DP3·N5 heal 接线·DR8=C 分级处置）：scan + 真清 auto_clean 清单。

    分级处置（W26-DR8=C「明确过时自动清+存疑给建议」）：
      - auto_clean 清单（明确过时：退役顶层骨架空壳 / 业务仓 .qiyi/pack / 项目根旧点名 flag）
        → 真清（目录/symlink 走 _remove_pile_path：symlink 分流 unlink 不跟随 + rmtree 半删可观测；
        普通文件 → unlink）；
      - 存疑项（📦 散落待收编 / ❌ 不该存在）→ 只在 items 给建议·**绝不动手**（保守守安全·
        scan_stray_artifacts 已保证它们不进 auto_clean·本函数只消费 auto_clean）。

    参数 failed_out=None：可选失败收集器 list（半删/删失败明细 (path, 原因)·调用方可传）。
    返回 dict：scan 结构（items/auto_clean）+ cleaned（真清回执·可审计）+ clean_failed
    （失败明细字符串化·JSON 可序列化·进 main stdout 报告）。
    跨平台：Path API·_remove_pile_path 内 symlink 分流 + rmtree(onerror/onexc)。
    """
    pr = Path(project_root)
    scan = scan_stray_artifacts(pr)
    _failed = failed_out if failed_out is not None else []
    cleaned = []
    for rel in scan.get("auto_clean", []):
        target = pr / rel
        if target.is_symlink() or target.is_dir():
            ok = _remove_pile_path(target, failed_out=_failed)
        elif target.is_file():
            try:
                target.unlink()
                ok = True
            except OSError as e:
                _failed.append((str(target), e))
                ok = False
        else:
            ok = False  # 竞态：诊断后被外部删 → 跳过不计回执
        if ok:
            cleaned.append(rel)
    out = dict(scan)
    out["cleaned"] = cleaned
    # 失败明细字符串化（JSON 可序列化·原因可能是 Exception 实例）
    out["clean_failed"] = [[str(p), str(r)] for p, r in _failed]
    return out


def repair_ship_gate(gate_target: Path = None, template_src: Path = None) -> dict:
    """W9/T2=C+T3 解读1：门禁 hook 自包含——缺则从发布集随附**精简版**
    qiyi-ship-gate.py 落位 ~/.claude/scripts/；**已存在且非空一律跳过不覆盖**。

    T3 解读1 核心不变式：qiyi-aicoder-plugins 精简版是公开仓唯一权威源；用户本地
    完整版（含内部专属编排逻辑，经私仓同步）与公开精简版**物理隔离**——
    repair 只在『缺失/空壳』时落精简版，**绝不反向覆盖**已存在非空的本地版本
    （生产默认 gate_target=None→_ship_gate()=真实 ~/.claude/scripts/qiyi-ship-gate.py
    已存在非空 → 跳过，host 零污染天然成立）。

    归并进 prompts_hook 维度（RFC §7.1『提示词/hook』同一行），不新增 check 项。"""
    tmpl = Path(template_src) if template_src is not None else SHIP_GATE_TEMPLATE
    target = Path(gate_target) if gate_target is not None else _ship_gate()
    if not tmpl.exists():
        # skill 发布集不完整：不重造，0 写入（与 repair_prompts_hook 原子校验同纪律）
        return _item("prompts_hook", "broken",
                     f"精简版 ship-gate 模板缺失 {tmpl}（skill 发布集不完整）；目标 0 写入",
                     "skill templates/ship-gate 不全，需 Qiyi 确认（不重造）", False)
    # EDGE-W10-03（Round 2）：字节级幂等 + 守 T3 解读 1 物理隔离的混合判定——
    #   ① 字节级与模板一致 → 跳过（幂等，mtime 不变）
    #   ② 字节不一致但内容合法 Python（含 shebang 头）→ 跳过保护本地完整版
    #     （T3 解读1：精简版绝不反向覆盖本地完整版——本地版含 shebang 即视为合法）
    #   ③ 字节不一致且非合法 Python 头（如 Ctrl+C/磁盘满留下的 corrupted 半装字节）
    #     → 覆盖为模板版（治 EDGE-W10-03 半装永不修复缺口）
    if target.exists() and target.is_file():
        try:
            existing_bytes = target.read_bytes()
        except OSError:
            existing_bytes = b""
        template_bytes = tmpl.read_bytes()
        if existing_bytes == template_bytes:
            # ① 字节一致 → 幂等跳过
            return _item("prompts_hook", "ok",
                         f"qiyi-ship-gate.py 已字节一致（{target}），幂等跳过",
                         "无需修复（字节级一致，幂等跳过）", True)
        # ② 字节不一致 → 合法 Python 头则视为本地完整版保护
        # 合法判定：首字符是 # / 三引号 / Python 关键字开头（import/from/def/class），
        # 视为本地完整版（含 shebang / 注释 / docstring / 直接代码）。
        # corrupted 半装典型特征：以小写普通字符开头无 Python 语义（如 b"corrupted ..."）。
        head = existing_bytes[:64].lstrip()
        is_legit_python = (
            head.startswith(b"#")  # 含 shebang 与中英注释（最宽松，本地完整版常以注释起头）
            or head.startswith(b'"""') or head.startswith(b"'''")
            or head.startswith(b"import ") or head.startswith(b"from ")
            or head.startswith(b"def ") or head.startswith(b"class ")
        )
        if is_legit_python:
            return _item("prompts_hook", "ok",
                         f"qiyi-ship-gate.py 已存在非空合法 Python 头（{target}），跳过不覆盖"
                         f"（T3 解读1 物理隔离·不反向覆盖本地完整版）",
                         "无需修复（复用既有合法 Python，不覆盖）", True)
        # ③ 字节不一致且非合法 Python 头 → corrupted 半装 → 覆盖修复
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(tmpl.read_text(encoding="utf-8"), encoding="utf-8")
        r = _item("prompts_hook", "ok",
                  f"qiyi-ship-gate.py 字节不一致且非合法 Python 头（疑 corrupted 半装）→ "
                  f"已覆盖为模板版 {target}",
                  "已修复：corrupted 半装版被覆盖为模板字节级一致版", True)
        r["repaired"] = str(target)
        return r
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tmpl.read_text(encoding="utf-8"), encoding="utf-8")
    r = _item("prompts_hook", "ok",
              f"已从发布集精简版落位 qiyi-ship-gate.py → {target}（缺失/空壳→装精简版）",
              "已修复：精简版 qiyi-ship-gate.py 落位 ~/.claude/scripts/", True)
    r["repaired"] = str(target)
    return r


def _repair_w12_template(template_src: Path, target: Path,
                        item_label: str = "prompts_hook",
                        is_python: bool = True) -> dict:
    """W12 NFR16 自愈分发通用 helper（同 repair_ship_gate 模式）.

    缺则从 plugin 内备件 template_src 落位 target；**已存在且非空一律跳过不覆盖**
    （护本地手改 / 完整版）.

    返回 dict 同 repair_ship_gate；调用方据 r['repaired'] 判是否真落位.
    """
    if not template_src.exists():
        return _item(item_label, "broken",
                     f"W12 备件缺失 {template_src}（skill 发布集不完整 NFR16）；目标 0 写入",
                     f"skill {template_src.relative_to(SKILL_ROOT)} 不全，需 Qiyi 确认（不重造）",
                     False)
    # 已存在非空 → 跳过保护本地版（同 repair_ship_gate 物理隔离）
    if target.exists() and target.is_file():
        try:
            existing_bytes = target.read_bytes()
        except OSError:
            existing_bytes = b""
        template_bytes = template_src.read_bytes()
        if existing_bytes == template_bytes:
            return _item(item_label, "ok",
                         f"{target.name} 已字节一致（{target}），幂等跳过",
                         "无需修复（字节级一致）", True)
        # 字节不一致 → Python 类按合法 Python 头判，markdown 类按非空判
        if is_python:
            head = existing_bytes[:64].lstrip()
            is_legit = (
                head.startswith(b"#")
                or head.startswith(b'"""') or head.startswith(b"'''")
                or head.startswith(b"import ") or head.startswith(b"from ")
                or head.startswith(b"def ") or head.startswith(b"class ")
            )
        else:
            # markdown / memory：非空文本即视为合法本地版（用户可能手改）
            is_legit = len(existing_bytes.strip()) > 0
        if is_legit:
            return _item(item_label, "ok",
                         f"{target.name} 已存在非空合法内容（{target}），"
                         f"跳过不覆盖（保护本地手改 / 完整版）",
                         "无需修复（复用既有合法内容）", True)
        # 非合法 → 覆盖修复
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(template_src.read_text(encoding="utf-8"), encoding="utf-8")
        r = _item(item_label, "ok",
                  f"{target.name} 半装态覆盖为模板版 {target}",
                  "已修复：corrupted 半装版被覆盖为模板字节级一致版", True)
        r["repaired"] = str(target)
        return r
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(template_src.read_text(encoding="utf-8"), encoding="utf-8")
    r = _item(item_label, "ok",
              f"已从备件 {template_src} 落位 {target.name} → {target}（W12 NFR16 自愈分发）",
              f"已修复：{target.name} 落位", True)
    r["repaired"] = str(target)
    return r


# W27-S4：repair_rfc_quality_check / repair_rfc_reviewer / repair_rfc_risk_checker
#   三个 W12 自愈分发函数已随族删除（指向的模板源已删·继续保留 = 拿不存在的源装文件）。
#   存量环境残留改由 _CONVERGE_ORPHAN_DENYLIST / _SCRIPT_ORPHAN_DENYLIST 清理。


def repair_rfc_traps_memory(target: Path = None, template_src: Path = None) -> dict:
    """W12 NFR16 + contract D25：memory feedback_rfc_traps.md 自愈分发.

    缺则从 plugin 内备件 templates/memory/feedback_rfc_traps.md
    落位 ~/.claude/memory/feedback_rfc_traps.md（通用兜底；多项目共享时
    主 agent dispatch 据 cwd 拼具体 project slug 路径）.
    """
    tmpl = template_src or RFC_TRAPS_MEMORY_TEMPLATE
    tgt = target or _rfc_traps_memory_target()
    return _repair_w12_template(tmpl, tgt, item_label="prompts_hook", is_python=False)


# ─────────────────────────────────────────────────────────────────────────────
# W11 .qiyi/user.yaml 用户登记 + D-9 自愈补登记（FR53 / FR54 + NFR17 + 决策 13+14）
# 通用化铁律（NFR17）：display_name 由用户输入；禁 qiyi/ceo 硬编码；
#   marketplace 多用户分发场景必要——锁特定身份会破坏 skill 通用化.
# ─────────────────────────────────────────────────────────────────────────────


def _user_yaml_path(project_root: Path) -> Path:
    return Path(project_root) / ".qiyi" / "user.yaml"


def _iso_now() -> str:
    """ISO8601 timestamp with local tz（registered_at 字段用）."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# W11 R2 / TM2：输入校验正则
# display_name：拒含 \n / \r / 内部 : 等破坏 yaml 结构的字符；长度 1-50
_BAD_DISPLAY_NAME_CHARS = re.compile(r"[\r\n]")
# feishu_open_id：飞书规范 ou_ 开头 + 字母数字 _ - 字符；ou_ 后 6-64 字符
_FEISHU_OPEN_ID_RE = re.compile(r"^ou_[a-zA-Z0-9_-]{6,64}$")


def _yaml_safe_quote(value: str) -> str:
    """W11 R2 / TM2 — yaml 标量安全转义.

    对含 yaml 特殊字符（: # \n " 等）的值统一用双引号包裹 + 转义内嵌字符；
    简单值原样返回（节省字面噪音）.
    """
    if value is None:
        return '""'
    s = str(value)
    # 安全字符集：字母 / 数字 / 中文 / 空格 / 常见标点（不含 : # " \\ \n \r）
    # 非安全字符出现 → 用 json.dumps 安全转义（自带双引号 + \n / \" 转义）
    if (_BAD_DISPLAY_NAME_CHARS.search(s)
            or ":" in s or "#" in s or '"' in s or "\\" in s
            or s.strip() != s):
        return json.dumps(s, ensure_ascii=False)
    return s


def _validate_display_name(name: str) -> tuple[bool, str]:
    """W11 R2 / TM2 — display_name 输入校验.

    规则：长度 1-50；拒含换行 / 回车（破坏 yaml）；不强制拒 : / # / "
    （用 _yaml_safe_quote 安全转义即可）.
    返回 (valid, reason)；valid=False 时 reason 给原因.
    """
    if not name or not name.strip():
        return False, "display_name 为空（必填）"
    if len(name) > 50:
        return False, f"display_name 长度 {len(name)} 超 50 上限"
    if _BAD_DISPLAY_NAME_CHARS.search(name):
        return False, "display_name 含换行 / 回车字符（拒 yaml 注入）"
    return True, ""


def _validate_feishu_open_id(open_id: str) -> tuple[bool, str]:
    """W11 R2 / TM2 — feishu_open_id 格式校验.

    规则：必须 ^ou_[a-zA-Z0-9_-]{6,64}$（飞书 open_id 规范）；空串可（跳过 IM 推送）.
    返回 (valid, reason).
    """
    if not open_id:
        return True, ""  # 空串允许（跳过 IM 推送语义）
    if not _FEISHU_OPEN_ID_RE.match(open_id):
        return False, (
            f"feishu_open_id={open_id!r} 不符 ^ou_[a-zA-Z0-9_-]{{6,64}}$ 格式"
        )
    return True, ""


# ─────────────────────────────────────────────────────────────────────────────
# 用户级身份登记（L2 全局 global.yaml + L3 项目 .qiyi/user.yaml 逐字段覆盖）
# 锚 RFC「用户身份升级用户级登记」§4 D1-D6 · S3 已批（rfc-approved gate·时名 .rfc-approved·现名 rfc-approved.ini 兼容双认）
# 通用化铁律 NFR17 延续：display_name 由用户输入，禁硬编码 qiyi/ceo。
# ─────────────────────────────────────────────────────────────────────────────

# 身份字段全集（用户级 global.yaml 与项目级 .qiyi/user.yaml 同名，逐字段合并）
_IDENTITY_FIELDS = ("display_name", "feishu_open_id", "preferred_channel")


def _prompt_input(prompt: str) -> str:
    """默认交互输入：prompt 写 **stderr**（保 stdout 纯 JSON 不被污染），读 stdin。

    根因：main() 用 stdout 输出结果 JSON，若交互 prompt 经 input(prompt) 落 stdout
    会污染 JSON（环境 isatty 误报 True 时尤甚）。统一 prompt→stderr 杜绝该污染。
    """
    sys.stderr.write(prompt)
    sys.stderr.flush()
    return input()


def _global_yaml_path() -> Path:
    """L2 全局配置路径 ~/.claude/qiyi-aicoder-env/global.yaml（运行时解析 HOME）。"""
    return _home() / ".claude" / "qiyi-aicoder-env" / "global.yaml"


def _load_yaml_dict(path: Path) -> dict:
    """读 yaml 文件为 dict；不存在 / 损坏 / 非 dict → 空 dict（不抛）。"""
    if not path.exists():
        return {}
    try:
        import yaml as _yaml
        data = _yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_global_identity() -> dict:
    """D2：从全局 global.yaml 取身份字段子集（缺则空 dict）。"""
    data = _load_yaml_dict(_global_yaml_path())
    return {f: data[f] for f in _IDENTITY_FIELDS if data.get(f)}


def resolve_user_identity(project_root) -> dict:
    """D1：身份解析唯一入口——逐字段合并 L3 项目 > L2 全局。

    项目 .qiyi/user.yaml 有某字段（非空）就用项目级，缺则回落全局 global.yaml。
    返回恒含 3 个字段键（缺则空串）。所有用身份处（通知目标 / display_name）统一走它。
    """
    glob = _load_global_identity()
    proj = _load_yaml_dict(_user_yaml_path(Path(project_root)))
    out = {}
    for f in _IDENTITY_FIELDS:
        pv = proj.get(f)
        out[f] = pv if pv else glob.get(f, "")
    return out


def _identity_resolved_complete(project_root) -> bool:
    """D5：解析后（全局+项目合并）display_name 非空即视为已登记可用。

    feishu_open_id 可空（空=跳过 IM 推送的合法状态，AC11）；preferred_channel 有默认值。
    故以 display_name 非空为"已登记"判据（与 register_global_identity 幂等门一致，
    消评审 ADV-UIG-02『空 open_id 永不收敛』）。
    """
    return bool(resolve_user_identity(project_root).get("display_name"))


def _set_yaml_field(lines: list, key: str, value: str) -> list:
    """逐字段 patch：替换已有顶层 `key:` 行，无则追加。保留其余行（注释/其他键）。

    替换时保留该行的行内注释（值后的 ` # ...`），消评审 NEW-03『行内注释被抹』。
    只匹配顶层键（^ 无 \\s* 前缀），不误伤缩进子键。
    """
    quoted = _yaml_safe_quote(value)
    pat = re.compile(rf"^{re.escape(key)}\s*:(.*)$")
    out = list(lines)
    for i, ln in enumerate(out):
        m = pat.match(ln)
        if m:
            cm = re.search(r"(\s+#.*)$", m.group(1))  # 捕获同行行内注释
            out[i] = f"{key}: {quoted}{cm.group(1) if cm else ''}"
            return out
    out.append(f"{key}: {quoted}")
    return out


def _write_global_identity(gy: Path, info: dict) -> dict:
    """D9：把身份字段 patch 进全局 global.yaml，根治评审 round2 的全局写入安全问题。

    - 逐字段 patch 原文（不 yaml.dump 整重写）→ 保留注释 + project_kind /
      orchestration_override 等其他键（消 ADV-UIG-01 数据丢失 / ADV-UIG-04 丢注释）；
    - 损坏内容（无冒号行等）原样保留，不解析不清空（消"损坏即静默清空"）；
    - registered_at 首次保留：原文已有则不覆盖（消 ADV-UIG-06"每次刷新失真"）；
    - 原子写：写临时文件 + os.replace，进程中断不留半截损坏（消 EC-01 非原子）；
    - OSError 软失败：父路径被占 / 只读 / 磁盘满 → 回执 status=broken 不崩溃（消 EC-03）。
    """
    try:
        raw = gy.read_text(encoding="utf-8") if gy.exists() else ""
    except OSError as e:
        r = _item("global_identity", "broken",
                  f"读全局 global.yaml 失败：{e}", "检查文件权限", True)
        r["registered"] = False
        return r
    lines = raw.splitlines()
    has_registered_at = any(re.match(r"^registered_at\s*:", ln) for ln in lines)
    for f in _IDENTITY_FIELDS:
        if f in info:
            lines = _set_yaml_field(lines, f, info[f])
    if not has_registered_at:  # T3 + 首次保留：原文已有则不动
        lines = _set_yaml_field(lines, "registered_at",
                                info.get("registered_at", _iso_now()))
    new_text = "\n".join(lines).rstrip("\n") + "\n"
    try:
        gy.parent.mkdir(parents=True, exist_ok=True)
        # 唯一 tmp 名（tempfile.mkstemp）避免并发进程互相覆盖同一 .tmp（消 EC-01/NEW-02
        # last-write-wins）；失败清理 tmp 不残留（消 N3）；os.replace 同目录原子替换。
        fd, tmp_name = tempfile.mkstemp(dir=str(gy.parent),
                                        prefix=gy.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(new_text)
            os.replace(tmp_name, gy)
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as e:
        r = _item("global_identity", "broken",
                  f"写全局 global.yaml 失败：{e}（软失败不阻主流程）",
                  "检查 ~/.claude/qiyi-aicoder-env 目录权限 / 是否被占为文件", True)
        r["registered"] = False
        return r
    r = _item("global_identity", "ok",
              f"已登记全局身份 → {gy}（L2，所有项目复用；保留注释与其他键）",
              "已登记：用户身份写全局 global.yaml", True)
    r["repaired"] = str(gy)
    r["registered"] = True
    return r


def register_global_identity(input_provider=None, confirm_provider=None) -> dict:
    """D3：把用户身份登记到 L2 全局 global.yaml（首次 establish 问一次后写全局）。

    身份登记唯一入口（FR54 项目级自愈已废止）：写全局 global.yaml，不写项目 .qiyi/user.yaml。
      - env 注入（QIYI_USER_DISPLAY_NAME + QIYI_USER_OPEN_ID）→ 据 env 写全局（T1：只写全局）；
      - 交互 → input_provider 问 3 字段 + confirm_provider 确认 → 写全局；
      - 非交互且无 env → 软跳过（registered=False, status=ok），不阻塞主流程。
    NFR17：display_name 一律取自用户输入 / env，无默认 qiyi/ceo。
    """
    gy = _global_yaml_path()
    # 幂等：全局已有 display_name 即视为已登记 → 跳过不二次询问。
    # 仅以 display_name 为准（feishu_open_id 可空=跳过 IM 推送的合法状态），
    # 消评审 ADV-UIG-02『只填称呼时永不收敛、每次重复询问』。
    glob = _load_global_identity()
    if glob.get("display_name"):
        r = _item("global_identity", "ok",
                  f"全局 global.yaml 已有身份（{gy}），幂等跳过", "无需登记（已在位）", True)
        r["registered"] = False
        return r

    env_display = os.environ.get("QIYI_USER_DISPLAY_NAME", "").strip()
    env_open_id = os.environ.get("QIYI_USER_OPEN_ID", "").strip()
    # N2 治根：env 只设 display_name（open_id 空）也登记——与交互路径 / AC11
    # 『display_name-only 合法』一致；open_id 空=跳过 IM 推送的合法状态。
    if env_display:
        ok1, why1 = _validate_display_name(env_display)
        ok2, why2 = _validate_feishu_open_id(env_open_id)
        if not (ok1 and ok2):
            r = _item("global_identity", "missing", f"env 注入校验失败：{why1 or why2}",
                      "检查 QIYI_USER_DISPLAY_NAME / QIYI_USER_OPEN_ID 合法性", False)
            r["registered"] = False
            return r
        info = {"display_name": env_display, "feishu_open_id": env_open_id,
                "preferred_channel": os.environ.get("QIYI_USER_PREFERRED_CHANNEL", "feishu_im"),
                "registered_at": _iso_now()}
        return _write_global_identity(gy, info)

    non_interactive = os.environ.get("QIYI_AUTO_HEAL_NONINTERACTIVE", "0") == "1"
    has_injected = input_provider is not None
    skip_stdin = non_interactive or (not has_injected and not sys.stdin.isatty())
    if skip_stdin:
        r = _item("global_identity", "ok",
                  "非交互且无 QIYI_USER_** env，全局身份暂不登记（软跳过不阻 all_ok）",
                  "设 QIYI_USER_DISPLAY_NAME + QIYI_USER_OPEN_ID 或交互模式重跑", True)
        r["registered"] = False
        return r

    if input_provider is None:
        input_provider = _prompt_input  # prompt→stderr，保 stdout 纯 JSON
    if confirm_provider is None:
        def confirm_provider(info):
            return _prompt_input("\n以上信息确认登记到全局？(y/N): ").strip().lower() in ("y", "yes")

    # stdin EOF 健壮性：某些环境（如 MSYS /dev/null）isatty 误报 True 进交互分支，
    # 但 input() 立即 EOF → 软跳过不崩溃（非交互终端等价"暂不登记"，不阻塞主流程）。
    try:
        display_name = input_provider("用户称呼 display_name（如 张三 / Alice）: ").strip()
        feishu_open_id = input_provider("飞书 open_id（如 ou_xxxx，留空可跳过 IM 推送）: ").strip()
        channel_raw = input_provider("通道偏好 preferred_channel（默认 feishu_im）: ").strip()
    except EOFError:
        r = _item("global_identity", "ok",
                  "stdin EOF（非真交互终端），全局身份暂不登记（软跳过不阻 all_ok）",
                  "交互模式重跑或设 QIYI_USER_DISPLAY_NAME + QIYI_USER_OPEN_ID env", True)
        r["registered"] = False
        return r
    info = {"display_name": display_name, "feishu_open_id": feishu_open_id,
            "preferred_channel": channel_raw or "feishu_im", "registered_at": _iso_now()}
    if not confirm_provider(info):
        r = _item("global_identity", "ok", "用户未确认，全局身份暂不登记",
                  "用户拒绝，软失败不阻断（下次 skill 调用可再补）", True)
        r["registered"] = False
        return r
    ok1, why1 = _validate_display_name(display_name)
    if not ok1:
        r = _item("global_identity", "missing", f"display_name 校验失败：{why1}",
                  "重新登记（拒含换行 / 长度 1-50）", True)
        r["registered"] = False
        return r
    ok2, why2 = _validate_feishu_open_id(feishu_open_id)
    if not ok2:
        r = _item("global_identity", "missing", f"feishu_open_id 校验失败：{why2}",
                  "应符合 ^ou_[a-zA-Z0-9_-]{6,64}$", True)
        r["registered"] = False
        return r
    return _write_global_identity(gy, info)


# ─────────────────────────────────────────────────────────────────────────────
# W16-S1: 业务类型 catalog——5 enum 探测启发式 + 三态自愈 + redetect 命令
# RFC D3-G/H/I/O（v0.2.0）· contract.yaml DP-S1-01 ～ DP-S1-12
# ─────────────────────────────────────────────────────────────────────────────

# DP-S1-01 · DP-S1-05 ～ DP-S1-08：5 enum 合法值常量集合
VALID_PROJECT_KINDS = frozenset({
    "skill_natural_language",
    "skill_with_python",
    "cron_task",
    "java_backend",
    "java_vue_fullstack",
})


def find_nearest_user_yaml(cwd: Path) -> "Path | None":
    """DP-S1-09 · G1 cwd-based 自下而上爬取最近 .qiyi/user.yaml 的 helper 函数（D3-L）。

    从 cwd 向上逐级查找 .qiyi/user.yaml，直到 git root（或到达文件系统根）。
    找到即返回该路径；都不匹配时返回 None。

    签名：def find_nearest_user_yaml(cwd: Path) -> Optional[Path]
    （contract.yaml find_nearest_user_yaml_fn 镜像）
    """
    current = Path(cwd).resolve()
    while True:
        candidate = current / ".qiyi" / "user.yaml"
        if candidate.exists():
            return candidate
        # 检查是否到达 git root（含 .git 目录）
        if (current / ".git").exists():
            # 已到 git root 且未找到，停止
            return None
        parent = current.parent
        if parent == current:
            # 到达文件系统根
            return None
        current = parent


def detect_project_kind(project_root: Path) -> str:
    """DP-S1-02 · 探测启发式主函数——扫项目特征推断 project_kind（RFC §2.1.3）。

    优先级（高→低）：
      1. 读 .qiyi/user.yaml 的 project_kind 字段（用户覆盖 = 最高优先级）
      2. 启发式推断（按特征文件/目录）：
         - plugin.json 存在 + 有 .py → skill_with_python
         - plugin.json 存在 + 无 .py → skill_natural_language
         - crontab/cronjob/schedule 命名文件或目录 → cron_task
         - pom.xml 存在 + 有前端目录/vue.config.js → java_vue_fullstack
         - pom.xml 存在 → java_backend
         - 兜底 → skill_natural_language

    签名：def detect_project_kind(project_root: Path) -> str
    （contract.yaml detect_project_kind_fn 镜像）
    不抛异常，兜底返回 skill_natural_language。
    """
    root = Path(project_root)

    # 优先级 1：读 .qiyi/user.yaml 用户覆盖（D3-O）
    user_yaml_path = root / ".qiyi" / "user.yaml"
    if user_yaml_path.exists():
        try:
            import yaml as _yaml
            text = user_yaml_path.read_text(encoding="utf-8", errors="replace")
            data = _yaml.safe_load(text)
            if isinstance(data, dict):
                kind = data.get("project_kind", "")
                if kind and kind in VALID_PROJECT_KINDS:
                    return str(kind)
        except Exception:
            pass  # yaml 损坏或解析失败 → 继续启发式推断

    # 优先级 2：启发式推断
    # DP-S1-03 · plugin.json 判断 skill 类型
    has_plugin_json = (root / "plugin.json").exists()
    if has_plugin_json:
        # 扫描是否有 .py 文件（浅层扫描，不递归进 .qiyi/）
        try:
            has_py = any(
                p.suffix == ".py"
                for p in root.iterdir()
                if p.is_file()
            )
        except OSError:
            has_py = False
        if has_py:
            return "skill_with_python"
        return "skill_natural_language"

    # cron_task 探测：crontab/cronjob/schedule 命名文件或目录
    try:
        root_entries = list(root.iterdir())
    except OSError:
        root_entries = []
    for item in root_entries:
        name_lower = item.name.lower()
        if item.is_file():
            # *.cron / *.cronjob / *.schedule 后缀，或以 crontab/cronjob/schedule 命名
            stem_lower = item.stem.lower()
            suffix_lower = item.suffix.lower().lstrip(".")
            if suffix_lower in ("cron", "cronjob", "schedule"):
                return "cron_task"
            if stem_lower in ("crontab", "cronjob", "schedule", "cron"):
                return "cron_task"
        elif item.is_dir():
            if name_lower in ("cron", "cronjob", "crontab", "schedule"):
                return "cron_task"

    # DP-S1-04 · pom.xml 判断 java 类型
    if (root / "pom.xml").exists():
        # 检查是否含前端目录或 vue.config.js → java_vue_fullstack
        try:
            frontend_files = any(
                p.name in ("package.json", "vite.config.js", "vite.config.ts",
                           "webpack.config.js", "nuxt.config.js")
                for p in root.iterdir()
                if p.is_file()
            )
        except OSError:
            frontend_files = False
        has_frontend = (
            (root / "vue.config.js").exists()
            or (root / "frontend").exists()
            or (root / "web").exists()
            or (root / "ui").exists()
            or frontend_files
        )
        if has_frontend:
            return "java_vue_fullstack"
        return "java_backend"

    # 兜底
    return "skill_natural_language"


def validate_project_kind_field(project_root: Path, user_yaml: Path) -> dict:
    """DP-S1-12 · DP-S1-11（三态自愈 D3-I）：校验并处置 user.yaml 的 project_kind 字段。

    # three-state heal（三态自愈）注释锚点
    三态处置：
      - 字段缺失 → 自动写入探测值（自愈），status='healed'
      - 字段值不在 VALID_PROJECT_KINDS → warning + 列合法值（blocked），status='blocked'
      - YAML 损坏 → 停手报错，status='corrupted'
      - 字段值合法 → 直接使用，status='ok'

    def validate_project_kind(project_root, user_yaml) — 与 contract.yaml DP-S1-12 对齐。
    注：此函数同时满足 DP-S1-11「三态自愈」和 DP-S1-12「def validate_project_kind」锚点。
    """
    root = Path(project_root)
    yaml_path = Path(user_yaml)

    if not yaml_path.exists():
        # 文件不存在 → 缺失态自愈
        detected = detect_project_kind(root)
        _write_project_kind_to_user_yaml(yaml_path, detected)
        return {"status": "healed", "kind": detected,
                "message": f"project_kind 字段缺失，已自动写入探测值 {detected}"}

    # 读取并解析 yaml
    try:
        text = yaml_path.read_text(encoding="utf-8", errors="replace")
        import yaml as _yaml
        data = _yaml.safe_load(text)
    except Exception as e:
        return {"status": "corrupted", "kind": None,
                "message": f"user.yaml YAML 语法损坏，停手报错：{e}"}

    if not isinstance(data, dict):
        # safe_load 返回 None（空文件）或非 dict → 视为缺失
        detected = detect_project_kind(root)
        _write_project_kind_to_user_yaml(yaml_path, detected)
        return {"status": "healed", "kind": detected,
                "message": f"user.yaml 内容为空或非 dict，已自动写入探测值 {detected}"}

    kind = data.get("project_kind")

    if kind is None:
        # 字段缺失 → 自愈
        detected = detect_project_kind(root)
        _write_project_kind_to_user_yaml(yaml_path, detected, existing_data=data)
        return {"status": "healed", "kind": detected,
                "message": f"project_kind 字段缺失，已自动写入探测值 {detected}"}

    if kind not in VALID_PROJECT_KINDS:
        # 不合法 → 阻塞 + 列合法值
        valid_list = ", ".join(sorted(VALID_PROJECT_KINDS))
        return {"status": "blocked", "kind": kind,
                "message": (f"project_kind={kind!r} 不在合法值列表中。"
                             f"合法值：{valid_list}。请修改 user.yaml 后重试。")}

    # 合法 → 直接使用
    return {"status": "ok", "kind": kind,
            "message": f"project_kind={kind!r} 合法，直接使用"}


def _write_project_kind_to_user_yaml(yaml_path: Path, kind: str,
                                     existing_data: dict = None) -> None:
    """将 project_kind 写入 user.yaml，保留已有字段。"""
    yaml_path.parent.mkdir(parents=True, exist_ok=True)
    if existing_data is not None:
        # 追加或更新字段
        existing_data["project_kind"] = kind
        lines = []
        try:
            text = yaml_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            text = ""
        # 简单追加（保持原有格式，避免 yaml.dump 重排）
        if "project_kind:" in text:
            # 替换已有行
            import re as _re
            new_text = _re.sub(r"^project_kind:.*$", f"project_kind: {kind}",
                               text, flags=_re.MULTILINE)
            yaml_path.write_text(new_text, encoding="utf-8")
        else:
            yaml_path.write_text(text.rstrip("\n") + f"\nproject_kind: {kind}\n",
                                 encoding="utf-8")
    else:
        # 新建或覆盖
        yaml_path.write_text(f"project_kind: {kind}\n", encoding="utf-8")


def check_project_kind(project_root: Path, user_yaml: Path) -> dict:
    """check 模式下检查 project_kind 与探测结果是否一致（只读，不修改文件）。

    返回：
      - status='ok'：user.yaml 声明值与探测值一致
      - status='mismatch'：不一致，报告但不修改
      - status='missing'：user.yaml 无 project_kind 字段
      - status='corrupted'：YAML 损坏
    """
    root = Path(project_root)
    yaml_path = Path(user_yaml)

    if not yaml_path.exists():
        return {"status": "missing", "kind": None,
                "message": "user.yaml 不存在"}

    try:
        text = yaml_path.read_text(encoding="utf-8", errors="replace")
        import yaml as _yaml
        data = _yaml.safe_load(text)
    except Exception as e:
        return {"status": "corrupted", "kind": None,
                "message": f"user.yaml YAML 语法损坏：{e}"}

    if not isinstance(data, dict):
        return {"status": "missing", "kind": None,
                "message": "user.yaml 内容为空或非 dict"}

    kind = data.get("project_kind")
    if kind is None:
        return {"status": "missing", "kind": None,
                "message": "user.yaml 缺 project_kind 字段"}

    # 探测值（忽略 user.yaml 中的 project_kind，只用启发式）
    # 临时移除 user.yaml 影响，重新只做启发式探测
    detected = _detect_by_heuristic(root)

    if kind == detected:
        return {"status": "ok", "kind": kind,
                "message": f"project_kind={kind!r} 与探测结果一致"}
    return {"status": "mismatch", "kind": kind,
            "message": (f"user.yaml 声明 project_kind={kind!r}，"
                        f"探测结果={detected!r}，不一致（check 模式只报告不修改）")}


def _detect_by_heuristic(root: Path) -> str:
    """只用启发式推断（不读 user.yaml），供 check_project_kind 使用。"""
    root = Path(root)

    has_plugin_json = (root / "plugin.json").exists()
    if has_plugin_json:
        try:
            has_py = any(
                p.suffix == ".py"
                for p in root.iterdir()
                if p.is_file()
            )
        except OSError:
            has_py = False
        if has_py:
            return "skill_with_python"
        return "skill_natural_language"

    try:
        root_entries = list(root.iterdir())
    except OSError:
        root_entries = []
    for item in root_entries:
        name_lower = item.name.lower()
        if item.is_file():
            stem_lower = item.stem.lower()
            suffix_lower = item.suffix.lower().lstrip(".")
            if suffix_lower in ("cron", "cronjob", "schedule"):
                return "cron_task"
            if stem_lower in ("crontab", "cronjob", "schedule", "cron"):
                return "cron_task"
        elif item.is_dir():
            if name_lower in ("cron", "cronjob", "crontab", "schedule"):
                return "cron_task"

    if (root / "pom.xml").exists():
        try:
            frontend_files = any(
                p.name in ("package.json", "vite.config.js", "vite.config.ts",
                           "webpack.config.js", "nuxt.config.js")
                for p in root.iterdir()
                if p.is_file()
            )
        except OSError:
            frontend_files = False
        has_frontend = (
            (root / "vue.config.js").exists()
            or (root / "frontend").exists()
            or (root / "web").exists()
            or (root / "ui").exists()
            or frontend_files
        )
        if has_frontend:
            return "java_vue_fullstack"
        return "java_backend"

    return "skill_natural_language"


def redetect_project_kind(project_root: Path, user_yaml: Path) -> dict:
    """DP-S1-10 · --mode redetect-project-kind：重新探测 + 更新 .qiyi/user.yaml（D3-H 触发点 3）。

    重新探测（忽略 user.yaml 现有 project_kind，纯启发式）→ 写入 user.yaml。
    """
    root = Path(project_root)
    yaml_path = Path(user_yaml)

    # 纯启发式探测（不读 user.yaml 的 project_kind 覆盖）
    detected = _detect_by_heuristic(root)

    # 读取现有 user.yaml 数据（若存在）
    existing_data = None
    if yaml_path.exists():
        try:
            import yaml as _yaml
            text = yaml_path.read_text(encoding="utf-8", errors="replace")
            data = _yaml.safe_load(text)
            if isinstance(data, dict):
                existing_data = data
        except Exception:
            pass

    # 写入探测值
    _write_project_kind_to_user_yaml(yaml_path, detected, existing_data=existing_data)

    return {"status": "ok", "kind": detected,
            "message": f"已重新探测并更新 project_kind={detected!r} → {yaml_path}"}


# ════════════════════════════════════════════════════════════════════════
# W26-S5 DP6（DR14=A · RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.11）：
#   project_kind 未定 / 自动探测存疑（多特征冲突 / 兜底默认）→ 列 5 类编号菜单让用户选/确认。
#   非交互环境软跳过用探测值（呼应身份登记 isatty 兜底·复用 _prompt_input 输出 stderr·防污染
#     stdout JSON）。5 类 enum = VALID_PROJECT_KINDS（固定顺序菜单·编号 1-5 键盘易输入）。
# ════════════════════════════════════════════════════════════════════════

# DR14 5 类编号菜单固定顺序（与 VALID_PROJECT_KINDS 同集·有序供菜单编号 1-5·键盘易输入）。
PROJECT_KIND_MENU = (
    "skill_natural_language",
    "skill_with_python",
    "cron_task",
    "java_backend",
    "java_vue_fullstack",
)


def prompt_project_kind(project_root: Path) -> str:
    """DR14：project_kind 未定/探测存疑 → 列 5 类编号菜单让用户选；非交互软跳过用探测值。

    业务逻辑（W26-S5-DP6·RFC §3.11）：
      1. 先 detect_project_kind 探测（读 .qiyi/user.yaml 覆盖 + 启发式·已 W16 实现）；
      2. 列 5 类编号菜单（PROJECT_KIND_MENU·编号 1-5·**写 stderr** 防污染 stdout JSON）·
         默认项 = 探测值（用户直接回车则用探测值）；
      3. 读用户输入：
         - 键入 1-5 → 返回对应 enum（用户确认/改正探测）；
         - 空输入（回车）→ 用探测值（默认）；
         - 非交互（QIYI_AUTO_HEAL_NONINTERACTIVE=1 或 stdin 非 tty·**前置守门不碰 input
           不打菜单**；isatty 误报 True 时 input 抛 EOFError/OSError 兜底）→ **软跳过返回
           探测值**（不阻塞·与身份登记 register_global_identity 同款守门·NFR17 软项语义）；
         - 非法输入（非 1-5 数字 / 越界）→ 退回探测值（fail-safe 不死循环·非交互友好）。
      返回值恒 ∈ VALID_PROJECT_KINDS（探测兜底 skill_natural_language 保证·DR14 全 5 类）。

    DR14 不污染铁律：所有 prompt / 菜单文本经 _prompt_input 写 **stderr**（main 用 stdout 输出
      结果 JSON·菜单落 stdout 会污染 JSON·统一 stderr 杜绝）。
    跨平台：Path API·无 HOME 依赖（探测走 detect_project_kind 内部解析）。
    """
    detected = detect_project_kind(Path(project_root))
    # W27 round2 #A（high·triage）：非交互守门**前置**——与身份登记 register_global_identity
    #   同款判据（QIYI_AUTO_HEAL_NONINTERACTIVE=1 或 stdin 非 tty → 不碰 input 直接返探测值）。
    #   仅靠下方 input 抛 EOFError 兜底治不了「stdin 打开但无数据的非 tty 管道」（subprocess
    #   stdin=PIPE 不关 / cron）：该形态 input() 会**阻塞挂死**而非抛 EOFError。守门前置后
    #   非交互环境零菜单零阻塞（菜单只在真交互终端出现）；下方 EOFError/OSError 兜底保留——
    #   防 isatty 误报 True 的环境（MSYS /dev/null 等·与身份登记同款双保险）。
    if (os.environ.get("QIYI_AUTO_HEAL_NONINTERACTIVE", "0") == "1"
            or not sys.stdin.isatty()):
        return detected
    # 构造 5 类编号菜单文本（写 stderr·DR14 防污染 stdout JSON）。
    lines = ["请选择项目类型 project_kind（直接回车用探测值·非交互自动跳过）："]
    for i, kind in enumerate(PROJECT_KIND_MENU, start=1):
        mark = "（探测值·默认）" if kind == detected else ""
        lines.append(f"  {i}. {kind}{mark}")
    prompt = "\n".join(lines) + f"\n输入编号 1-{len(PROJECT_KIND_MENU)}（默认 {detected}）："
    try:
        raw = _prompt_input(prompt)  # _prompt_input 把 prompt 写 stderr·读 stdin
    except (EOFError, OSError):
        # 非交互环境（stdin 非 tty / 关闭）→ 软跳过用探测值（不阻塞·DR14 非交互兜底）。
        return detected
    raw = (raw or "").strip()
    if not raw:
        return detected  # 空输入（回车）→ 探测值默认
    # round2（修复 3·EDGE·对齐 _normalize_version L1095）：`'²'.isdigit()`==True 但 `int('²')`
    #   抛 ValueError——只判 isdigit() 会放行上标 ²/带圈 ①/全角 等 Unicode 数字 → 下行 int() 穿透
    #   崩溃·绕过 docstring『非法输入 → fail-safe 退回探测值』契约。加 `and raw.isascii()` 把非
    #   ASCII 数字统一落进既有 fail-safe（return detected）·与同库 _normalize_version EDGE-4 防护对齐。
    if raw.isdigit() and raw.isascii():
        idx = int(raw)
        if 1 <= idx <= len(PROJECT_KIND_MENU):
            return PROJECT_KIND_MENU[idx - 1]  # 用户选定的 enum
    # 非法输入（非 1-5 数字 / 越界 / 乱输 / 非 ASCII 数字）→ fail-safe 退回探测值（不死循环·非交互友好）。
    return detected


def report_project_kind(project_root: Path) -> dict:
    """W27-S1（DP4/DR14 接线）：project_kind 现状只读报告（探测值 + 声明值 + 存疑标记）。

    只读评估（check 模式直接挂报告·repair/establish/auto-heal 据 uncertain 决定是否触发
    prompt_project_kind 5 类菜单）：
      - kind     ：detect_project_kind 探测值（含 user.yaml 覆盖优先·恒 ∈ VALID_PROJECT_KINDS）；
      - declared ：user.yaml 声明值（无则 None）；
      - status   ：check_project_kind 四态（ok / mismatch / missing / corrupted·只读）；
      - uncertain：未定/存疑标记（status != ok 即 True——缺声明 missing / 声明与启发式探测不一致
        mismatch / YAML 损坏 corrupted 都算「未定或存疑」·DR14 触发口径）；
      - message  ：人读说明。
    ⛔ 本函数零写入零交互（check 只读铁律）；持久化归 --mode redetect-project-kind /
    validate_project_kind_field 既有路径（且 .qiyi/user.yaml 会被 S6-3 身份清理删除·此处不写盘）。
    """
    pr = Path(project_root)
    user_yaml = find_nearest_user_yaml(pr) or (pr / ".qiyi" / "user.yaml")
    st = check_project_kind(pr, user_yaml)  # 只读四态（ok/mismatch/missing/corrupted）
    detected = detect_project_kind(pr)      # 含 user.yaml 覆盖优先 + 启发式（恒合法 enum）
    return {
        "kind": detected,
        "declared": st.get("kind"),
        "status": st["status"],
        "uncertain": st["status"] != "ok",
        "message": st.get("message", ""),
    }


# ─────────────────────────────────────────────────────────────────────────────

def repair_global_ironlaw(consent: bool, global_md_target: Path = None,
                          block_src: Path = None) -> dict:
    """W9/T1=B：全局场景分流铁律段自包含——但**默认守 §7.1『不自动改全局』**。

    consent 闸（『经用户每次明确同意』在主 agent 层把关，脚本仅在收到显式
    consent=True 时才动全局）：
      - consent=False → 绝不碰全局，报人工（repairable=False），不静默吞；
      - consent=True 且全局**缺**『场景分流』段 → 追加铁律模板（缺段才动，
        用户原内容保留在前，不覆盖既有正文）；
      - consent=True 且**已含完整**铁律段 → 幂等跳过；
      - consent=True 但含『场景分流』字样却非标准铁律段（疑用户自定义冲突）
        → 报人工不覆盖（守『内容冲突仍报 Qiyi 不覆盖』）。

    归并进 CLAUDE.md 维度（RFC §7.1『CLAUDE.md』行），不新增 check 项。"""
    gmd = Path(global_md_target) if global_md_target is not None else _global_claude_md()
    if not consent:
        return _item("CLAUDE.md", "missing",
                     "全局缺场景分流铁律段（consent=False 未授权追加）",
                     "全局 ~/.claude/CLAUDE.md 缺场景分流铁律段；需 Qiyi 明确同意"
                     "（--consent-global-ironlaw）后追加，或手动加（默认不自动改全局）",
                     False)
    # EDGE-W10-01（Round 2）：consent 仅授权『追加段』而非『创建文件』
    # （§7.1 / §13 T1=B『不自动改全局』中『改』含『创建』语义）。
    # 全局 CLAUDE.md 不存在 → 返回 broken/repairable=False，让用户手工建文件后重试。
    # 首次安装 / 纯净 CI 场景：避免 skill 静默新建空全局 CLAUDE.md 形成意外副作用。
    if not gmd.exists():
        return _item("CLAUDE.md", "broken",
                     f"全局 {gmd} 不存在；consent 仅授权追加段而非创建文件",
                     "全局 ~/.claude/CLAUDE.md 不存在；--consent-global-ironlaw 仅授权"
                     "追加铁律段，未授权创建文件——请手动新建该文件后重试",
                     False)
    src = Path(block_src) if block_src is not None else IRONLAW_TEMPLATE
    block = _read(src)
    cur = _read(gmd)
    has_marker = "场景分流" in cur
    # 完整在位判定：模板 scenario-routing.md 含『场景分流』+『S2』+『RFC』
    present = has_marker and "S2" in cur and ("RFC" in cur or "故障驱动" in cur)
    if present:
        return _item("CLAUDE.md", "ok",
                     "全局场景分流铁律段已在位（consent=True 幂等跳过）",
                     "无需修复（已在位）", True)
    if has_marker:
        # 有『场景分流』字样但非标准铁律段 → 疑用户自定义冲突，不覆盖
        return _item("CLAUDE.md", "broken",
                     "全局含『场景分流』字样但非标准铁律段（疑用户自定义冲突）",
                     "全局 ~/.claude/CLAUDE.md 场景分流段疑冲突，需 Qiyi 人工确认"
                     "（不覆盖既有正文）", False)
    # 缺段才追加：用户原内容保留在前，仅尾部追加铁律段（文件已存在前置已守）
    new = (cur.rstrip("\n") + "\n\n" + block) if cur.strip() else block
    gmd.write_text(new, encoding="utf-8")
    r = _item("CLAUDE.md", "ok",
              f"已经用户明确同意追加全局场景分流铁律段 → {gmd}（缺段才追加，原内容保留）",
              "已修复：scenario-routing.md 追加到全局 ~/.claude/CLAUDE.md", True)
    r["repaired"] = str(gmd)
    return r


def run_check(project_root: Path, agents_target: Path = None,
              plugin_root=None) -> list:
    """**唯一只读检查编排路径**（W2：与 run_repair 对称分离，消除 main
    带 --check-only 时内联裸 3 项 check list 死代码——旧内联漏 pack 且
    与 repair 分支 4 项不对称）。

    与 run_repair 对称（消评审 F3『check 漏 global_identity 不对称』）：
      1) 覆盖 6 项（CLAUDE.md / BMAD / prompts_hook / pack / dev_skeleton / global_identity·
         与函数体 return list 一一对应·W17-S1 加 dev_skeleton 后实 6 项）；
      2) prompts_hook 走同一解析点（注入 agents_target 时传同参，
         与 run_repair 单一解析点不变式一致）；
      3) **零写入**——只调 check_*，绝不调任何 repair_*（带 --check-only
         的语义铁律：只检不改，§8 选项 2）。

    W20-round2 簇 B（F1·check 侧 Step2 语义适配·与 run_repair plugin_root 对称）：
      加 plugin_root 参数透传给 check_prompts_hook——main check-only 传真实 plugin 根
      （SKILL_ROOT.parent.parent）→ Step2 形态（使用态 + plugin 有原生 agents/）check 认
      「无残留=ok」非 Step1「查 7 missing」→ 消 round3 不对称遗漏（repair 侧已传·check 侧漏
      → Step2 check 误报 missing → all_ok=false → main rc=1 误报）。
    ⚠️ **plugin_root 默认必须 None**（W19 零破坏铁律）：W19 既有测试调 run_check(pr) 不传
      plugin_root → None → check_prompts_hook 在使用态走 Step1 旧逻辑（查 7 missing/drifted）
      → 既有断言字节级不变；⛔ 禁把默认改成自动解析真实 plugin_root（会让既有测试在
      「使用态 + 真实 plugin 现有原生 agents/」下反转语义）。只 main check-only 显式传真实值。

    返回 list[dict]，每项为 check_* 真实 status，无 repaired 回执。"""
    pr = Path(project_root)
    agents_dir = Path(agents_target) if agents_target is not None else None
    return [
        check_claude_md(pr),
        check_bmad(),
        check_prompts_hook(pr, agents_dir=agents_dir, plugin_root=plugin_root),
        check_pack(pr),
        check_dev_skeleton(pr),
        check_global_identity(pr),
    ]


def check_global_identity(project_root: Path) -> dict:
    """只读检查用户级身份（解析后 display_name 在否）。

    软项：缺身份返回 status=ok + 提示（与 register_global_identity 非交互软跳过
    同语义，不阻 all_ok）——身份是用户登记、check 模式无法代填，仅做信息暴露。
    消评审 F3：check 不再漏 global_identity，且给 _identity_resolved_complete 真实调用方。
    """
    if _identity_resolved_complete(project_root):
        ident = resolve_user_identity(project_root)
        return _item("global_identity", "ok",
                     f"身份已解析 display_name={ident.get('display_name')!r} "
                     f"open_id={'set' if ident.get('feishu_open_id') else 'empty'}",
                     "", True)
    return _item("global_identity", "ok",
                 "全局/项目均无 display_name 身份（通知推送将跳过；非阻塞）",
                 "establish 交互登记或设 QIYI_USER_DISPLAY_NAME + QIYI_USER_OPEN_ID", True)


# ════════════════════════════════════════════════════════════════════════
# W21-FINISH-S3（主路径接线·适配层 · Qiyi 方案 D · 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb）：
#   heal_self_repo / heal_business_project 的**嵌套 dict 回执** → run_repair/main 期望的
#   **by_item 5 键扁平 list**（CLAUDE.md / prompts_hook / pack / dev_skeleton / global_identity）。
#   把 heal_* 多维度回执合并/映射进 5 键·满足 4 硬约束（防 W19-S1 len==1 RED + 身份 registered
#   子字段保留 + §3/规则归并单 CLAUDE.md + 多维度可观测）。
# ════════════════════════════════════════════════════════════════════════

# status 严重性序（合并多回执时取最差·broken > missing > ok·其余/未知按 ok 宽松）。
_STATUS_SEVERITY = {"broken": 3, "missing": 2, SELF_REPO_EXEMPT_MSG: 1, "ok": 0}


def _worst_status(*statuses) -> str:
    """合并多回执 status 取最差（broken > missing > self-repo exempt > ok）。

    未知 status（如 failsafe/corrupted）按 broken 级保守对待（>missing·防静默吞异常态）。
    """
    worst = "ok"
    worst_sev = -1
    for s in statuses:
        if s is None:
            continue
        sev = _STATUS_SEVERITY.get(s, 3)  # 未知 status 当 broken 级（保守·不静默）
        if sev > worst_sev:
            worst_sev = sev
            worst = s
    return worst


def _adapt_heal_result(heal: dict, *, register_result: dict,
                       ship_gate_result: dict, dev_skeleton_result: dict,
                       claude_md_result: dict,
                       prompts_hook_recheck: dict = None) -> dict:
    """heal_* 嵌套回执 → by_item 5 键（4 硬约束·主路径适配层·W21-FINISH-S3）。

    入参：
      - heal：heal_self_repo / heal_business_project 返回的嵌套 dict（agent_hook / pack /
        treatment / S6 子回执 等）；
      - register_result：register_global_identity 回执（固定步骤·带 registered·硬约束 2）；
      - ship_gate_result：repair_ship_gate 回执（固定步骤·prompts_hook 维度·repaired 并入）；
      - dev_skeleton_result：repair_dev_skeleton 回执（固定步骤·dev_skeleton 项）；
      - claude_md_result：CLAUDE.md 铁律 consent 闸处理后的 cm（固定步骤·与 §3 收敛归并·硬约束 3）；
      - prompts_hook_recheck：heal 后 check_prompts_hook 真复检回执（None 跳过·主路径传入）——
        据其 status 校准 prompts_hook 项（半迁移 STAGE_USAGE_NEW plugin 缺原生 → missing「需补
        plugin」信号·W20-round3 EDGE-2；Step1 装齐后复检 ok；真复检不变式·消主路径假绿）。

    返回 by_item dict（键 = item label·每键唯一·硬约束 1）：
      CLAUDE.md / prompts_hook / pack / dev_skeleton / global_identity。

    4 硬约束：
      1) 每 item 键最多一项：agent 多回执（agent_hook + ship_gate + orphan/项目级删）合并单
         prompts_hook（status 取最差·repaired/cleaned/deleted 列表合并）。
      2) global_identity 带 register 的 registered（heal 身份回执 _ensure_global_yaml/_clean_user_yaml
         作子字段并入·⛔ 别平铺覆盖 registered）。
      3) §3（claude_md_converged/exempt）+ 通用规则（common_rules_converged）归并单 CLAUDE.md 项。
      4) 多维度（scripts/memory/worktree/cache/冗余）映射进 prompts_hook.heal_treatment 子字段（可观测）。
    """
    by_item: dict = {}

    # ── 硬约束 3：CLAUDE.md 项（铁律 consent 闸 cm + §3 收敛/豁免 + 通用规则·归并单项）──────
    cm = dict(claude_md_result) if claude_md_result else _item("CLAUDE.md", "ok", "", "", True)
    cm["item"] = "CLAUDE.md"
    # §3 收敛（business：claude_md_converged）或豁免（self：claude_md_exempt）——取较差 status 并入
    s3 = heal.get("claude_md_converged") or heal.get("claude_md_exempt") or {}
    common = heal.get("common_rules_converged") or {}
    cm["status"] = _worst_status(cm.get("status"), s3.get("status"), common.get("status"))
    # 可观测子字段：§3 + 通用规则收敛回执并入（不平铺覆盖 cm·挂 heal_* 子字段）
    cm["heal_claude_md"] = s3
    cm["heal_common_rules"] = common
    # §3 收敛 repaired（真写盘）回填 cm.repaired（主路径 restart_required 据 repaired·可观测）
    if s3.get("repaired") and not cm.get("repaired"):
        cm["repaired"] = s3["repaired"]
    by_item["CLAUDE.md"] = cm

    # ── 硬约束 1+4：prompts_hook 项（agent 四态壳 + ship-gate + orphan/项目级删·合并单项）─────
    agent_hook = dict(heal.get("agent_hook") or _item("prompts_hook", "ok", "", "", True))
    agent_hook["item"] = "prompts_hook"
    # ship-gate repaired 并入（固定步骤·repair_ship_gate 归并 prompts_hook 维度·broken 也并入）
    sg = ship_gate_result or {}
    agent_hook["status"] = _worst_status(agent_hook.get("status"), sg.get("status"))
    if sg.get("repaired") and not agent_hook.get("repaired"):
        agent_hook["repaired"] = sg["repaired"]
    if sg.get("status") == "broken" and sg.get("detail"):
        # ship-gate broken 信号并入 detail（不静默吞·与 run_repair 既有 EDGE-1 同精神）
        if sg["detail"] not in (agent_hook.get("detail") or ""):
            agent_hook["detail"] = f"{agent_hook.get('detail','')}；ship-gate：{sg['detail']}"
        agent_hook["repairable"] = False
    # 业务侧 orphan 清理 + 项目级删并入 cleaned/deleted（可观测·合并·非平铺多条）
    tb = heal.get("treatment_business") or {}
    cleaned = list(agent_hook.get("cleaned", []))
    cleaned.extend(tb.get("global_orphans_cleaned", []))
    cleaned.extend(tb.get("project_agents_deleted", []))  # 项目级遮蔽清理（解遮蔽·并入 cleaned 可观测）
    agent_hook["cleaned"] = cleaned
    # 真复检校准（W20-round3 EDGE-2 半迁移「需补 plugin」+ Step1 装齐复检 ok·消主路径假绿）：
    #   据 check_prompts_hook 真复检 status 取最差（heal repair 自报 ok·但半迁移 plugin 缺原生
    #   check 报 missing → 主路径必须暴露·非静默假绿）。detail 也并入复检信号（plugin 缺原生提示）。
    #   ⚠️ 开发仓豁免（stage=STAGE_DEV）：开发仓 agent 走**项目级**·check_prompts_hook 查**全局**
    #     → 全局缺 agent 是开发仓正确态（agents 在项目级·非缺陷）·**跳过复检下调**（否则误报 missing·
    #     §5 开发仓自指豁免：pack=missing 才该忽略·prompts_hook 不该因「全局缺=项目级在」误红）。
    if prompts_hook_recheck is not None and agent_hook.get("stage") != STAGE_DEV:
        rc = prompts_hook_recheck
        agent_hook["status"] = _worst_status(agent_hook.get("status"), rc.get("status"))
        # 复检 detail 含 plugin 缺原生 / 残留信号 → 并入（W20-round3 EDGE-2 断言 detail 含 "plugin"）
        rc_detail = rc.get("detail") or ""
        if rc_detail and rc_detail not in (agent_hook.get("detail") or ""):
            agent_hook["detail"] = f"{agent_hook.get('detail','')}；复检：{rc_detail}"
        # 复检 missing/broken → repairable 据复检（半迁移需人工补 plugin·repairable 透传可观测）
        if rc.get("status") in ("missing", "broken"):
            agent_hook["repairable"] = rc.get("repairable", agent_hook.get("repairable", True))
    # 硬约束 4：多维度处置（scripts/memory/worktree/冗余）挂 heal_treatment 子字段（可观测）
    agent_hook["heal_treatment"] = heal.get("treatment") or {}
    # F4（round2·HIGH 真假绿修）：source 缺失 fail-closed 标红信号 surface 到 prompts_hook.status——
    #   heal_* 的 health.red（agent/scripts/memory 三类源缺失总开关·heal_self_repo 产）+
    #   source_missing/source_missing_scripts/source_missing_memory 各自 .red（源损坏需人工补·
    #   botched checkout / 误删 templates / 0 字节坏源）。原适配层**完全不读** → 接主路径后整套
    #   fail-closed 标红 dormant·源损坏 main all_ok=True 假绿（源坏却说健康·破 all_ok 真实性契约）。
    #   修：任一 red=True → agent_hook.status 降为 broken（_worst_status·让 main all_ok=False 捕获）+
    #   并入各 source_missing.report 到 detail（可观测哪类源缺·需人工补）。
    _src_missing_keys = (
        ("health", heal.get("health") or {}),               # heal_self_repo 三类总开关
        ("source_missing", heal.get("source_missing") or {}),         # agent 类（self_repo）
        ("source_missing_scripts", heal.get("source_missing_scripts") or {}),  # 脚本类
        ("source_missing_memory", heal.get("source_missing_memory") or {}),    # memory 类
    )
    _any_source_red = any(bool(v.get("red")) for _, v in _src_missing_keys)
    if _any_source_red:
        agent_hook["status"] = _worst_status(agent_hook.get("status"), "broken")
        agent_hook["repairable"] = False  # 源缺失非自愈可修（需人工补源·非装/覆盖能解）
        # 并入各类源缺失 report（可观测·维护者看得到「源缺失 XX 需人工补」）
        for _k, _v in _src_missing_keys:
            if _v.get("red") and _v.get("report"):
                _rep = _v["report"]
                if _rep not in (agent_hook.get("detail") or ""):
                    agent_hook["detail"] = f"{agent_hook.get('detail', '')}；{_rep}"
    by_item["prompts_hook"] = agent_hook

    # ── pack 项（heal 的 pack 回执·self-repo exempt / business converge·直映射）────────
    sp = dict(heal.get("pack") or _item("pack", "ok", "", "", True))
    sp["item"] = "pack"
    by_item["pack"] = sp

    # ── dev_skeleton 项（固定步骤·repair_dev_skeleton 直映射）────────────────────────────────
    ds = dict(dev_skeleton_result or _item("dev_skeleton", "ok", "", "", True))
    ds["item"] = "dev_skeleton"
    by_item["dev_skeleton"] = ds

    # ── 硬约束 2：global_identity 项（register 回执主体·带 registered·heal 身份子回执并子字段）──
    gi = dict(register_result or _item("global_identity", "ok", "", "", True))
    gi["item"] = "global_identity"
    gi.setdefault("registered", False)  # 硬约束 2：registered 子字段恒在（别被 heal 身份回执覆盖）
    # heal 身份子回执（_ensure_global_yaml / _clean_project_user_yaml）作子字段并入（可观测·不覆盖 registered）
    _gy = heal.get("global_yaml_ensured") or {}
    _uy = heal.get("user_yaml_cleaned") or {}
    gi["heal_global_yaml"] = _gy
    gi["heal_user_yaml_cleaned"] = _uy
    # F3（round2·HIGH 真假绿修）：heal 身份子回执 status **并入** gi.status（取最差·与 CLAUDE.md/
    #   prompts_hook 维度对称——原唯独 global_identity 漏 _worst_status → user_yaml broken
    #   (unlink OSError 真实可触发) / global_yaml failsafe(tpl 不可读) 被静默吞·main all_ok 假绿·
    #   破 run_repair「broken 不静默」不变式）。⛔ registered 子字段仍不被覆盖（gi 已 dict(register)·
    #   此处只改 status·_worst_status 未知 status[failsafe] 当 broken 级保守·身份单点失败必 surface）。
    gi["status"] = _worst_status(gi.get("status"), _gy.get("status"), _uy.get("status"))
    # 身份失败信号并入 detail（可观测·维护者看得到「身份单点没装上 / 项目级残留没清」）
    for _sub_label, _sub in (("身份单点", _gy), ("项目级身份清理", _uy)):
        if _sub.get("status") and _sub.get("status") != "ok" and _sub.get("detail"):
            if _sub["detail"] not in (gi.get("detail") or ""):
                gi["detail"] = f"{gi.get('detail', '')}；{_sub_label}：{_sub['detail']}"
    by_item["global_identity"] = gi

    return by_item


def run_repair(project_root: Path, agents_target: Path = None,
               gate_target: Path = None, consent_global_ironlaw: bool = False,
               global_md_target: Path = None, plugin_root=None) -> list:
    """**唯一修复编排路径**（消 #1：main 复用此函数，不再内联重复编排）。

    W20-S2-AC9（triage round2·防主路径空转·[[main-agent-selfverify-blindspot]]）：
      加 plugin_root 参数贯通主路径——main 传真实 plugin 根（SKILL_ROOT.parent.parent）→
      run_repair 透传给 repair_prompts_hook → _detect_agent_stage 使用态 + plugin 有原生
      agents/ → STAGE_USAGE_NEW → 删 ~/.claude/agents/ 本 skill 残留解遮蔽（生产真生效）。
    ⚠️ **plugin_root 默认必须 None**（W19 零破坏铁律）：W19 既有测试调 run_repair 不传
      plugin_root → None → _detect_agent_stage 使用态返回 STAGE_USAGE_OLD → Step1 copy
      → 既有「7 agent 装齐 / agent 升级覆盖」断言字节级不变；⛔ 禁把默认改成自动解析真实
      plugin_root（会让既有测试在「使用态 + 真实 plugin 现有原生 agents/」下误走 Step2 删残留）。
      只 main 显式传真实值 → 生产走 Step2。

    三条不变式（消 #1①②②、#2）：
      1) 真复检：每项 repair 后**重跑对应 check 取真实 status**（禁 repair
         自报 ok 直接入 results）；
      2) 单一解析点：check 与 repair 用**同一解析点**——注入 agents_target
         时，复检 check_prompts_hook 也传同一 agents_target（消除
         check 读 _global_agents_dir() / repair 写 agents_target 分叉，
         与 main/默认分支恒等不变式全路径成立）；
      3) pack 同等约束：repair_pack 后重跑 check_pack 真复检，
         纳入 all_ok 闭环（与 claude_md/prompts_hook 同等）。

    返回 list[dict]，每项含真复检 status；可修项带 repaired 回执。

    W21-FINISH-S3（主路径接线·用户方案 D · 飞书 MJZ2w0fdPimEc6knuppcQPQYnAb）：
      run_repair 顶层 is_self_repo 分流到 heal_self_repo / heal_business_project，让 W21 的
      heal_* 基线收敛真接进主路径（W21 从 dormant 变 live）。heal_* 接管「agent 四态壳 +
      scripts/memory 收敛 + §3(self 豁免/business 收敛) + pack + 身份单点/通用规则 +
      冗余/堆积」；固定步骤（全局 CLAUDE.md 铁律 consent 闸 + register_global_
      identity + ship-gate + dev_skeleton）仍由 run_repair 直跑（原步骤 2「rfc 三件套
      W12」W27-S4 已整族退役·见体内固定步骤 2 注释）。适配层 _adapt_heal_result
      把 heal_* 嵌套回执 → by_item 5 键（4 硬约束）。
      ⚠️ Qiyi 方案 D 消 W19/W20 vs heal_business 冲突：heal_business agent = 先装(四态壳·
        plugin_root=None→Step1 装/覆盖·W19 就地收敛·绝不删全局；真 plugin→Step2 删残留·W20)
        + 清项目级遮蔽。agent 四态壳 == repair_prompts_hook（同 plugin_root）→ 字节级同 W19/W20 旧路径。"""
    pr = Path(project_root)
    # 单一解析点：注入 agents_target 时，check 与 repair 均指向它；
    # 未注入则二者均走 _global_agents_dir()（check 默认参数）。
    agents_dir = Path(agents_target) if agents_target is not None else None

    # ── 固定步骤 1：全局 CLAUDE.md 铁律 consent 闸（W9/T1=B·仅用户明确同意且全局缺铁律段才介入）──
    #   consent_global_ironlaw=False → 整块跳过 → 既有行为字节级不变（零回归）。
    #   先跑铁律 consent 闸（改全局文件）·真复检 / 补段产物落盘后由「heal 后真复检」反映·
    #   仅 broken（用户自定义冲突·不覆盖）须显式记下传播（弱谓词 check 复检会覆成 ok）。
    cm_consent_broken = None
    cm_base = check_claude_md(pr)
    if (consent_global_ironlaw and cm_base["status"] != "ok"
            and "global_scenario=missing" in cm_base.get("detail", "")):
        ir = repair_global_ironlaw(True, global_md_target=global_md_target)
        if ir["status"] == "broken":
            cm_consent_broken = ir  # 疑用户自定义冲突 → 报人工不覆盖（broken 须传播·下方覆盖 cm_post）
    # 开发态 / 全局缺补（非 usage-mode·§3 收敛归 heal_self_repo 豁免）：保留 repair_claude_md 缺补语义。
    #   ⚠️ usage-mode §3 body 收敛归 heal_business（claude_md_converged·适配层归并）——此处只兜
    #   「开发仓项目 §3 缺补 / 全局缺铁律」非 usage §3 body 漂移（避免与 heal 双收敛）。落盘后由
    #   「heal 后真复检」反映·此处不缓存陈旧 cm_base（heal 的 §3 处置在后·复检才是最新真相）。
    if not _is_usage_mode(pr) and cm_base["status"] != "ok" and cm_base["repairable"]:
        repair_claude_md(pr)

    # ── 固定步骤 2 已退役（W27-S4）：原「rfc 三件套 agent 自愈分发」整族删——
    #   W21-FINISH-S4 已删 A 脚本 + memory install-if-missing（与 S8 SHA-256 收敛语义相反·
    #   heal four_treatments 接管 scripts/memory）；W27-S4 再删余下两个 rfc agent 的分发
    #   （repair_rfc_reviewer / repair_rfc_risk_checker·11 个 W 零真实使用·agent 模板已删）。
    #   存量环境的 qiyi-rfc-* 残留由 _CONVERGE_ORPHAN_DENYLIST 经 orphan 清理路径清掉。

    # ── 固定步骤 3：用户级身份登记（RFC D3·establish/auto-heal 缺全局身份问一次写全局·T1 只写全局）──
    #   非交互由 QIYI_AUTO_HEAL_NONINTERACTIVE / isatty 兜底软跳过不阻塞。带 registered（硬约束 2）。
    register_result = register_global_identity()

    # ── 固定步骤 4：ship-gate 无条件装（W20-round2 簇 A·装环境即门禁就绪·幂等·broken 不静默吞）──
    ship_gate_result = repair_ship_gate(gate_target=gate_target)

    # ── 主路径分流到 heal_*（W21-FINISH-S3·用户方案 D·W21 live）──────────────────────────────
    #   开发仓 → heal_self_repo（agent converge 项目级 + 清全局裸名 + §3 豁免 + pack 豁免 +
    #     scripts/memory 收敛 + 身份单点 + 通用规则）；
    #   业务项目 → heal_business_project（agent 四态壳先装 + 清项目级遮蔽 + §3 收敛 + pack 装 +
    #     scripts/memory 收敛 + 身份单点 + 通用规则）。
    #   agents_target 透传（None → heal 走 _global_agents_dir()·honors QIYI_AGENTS_TARGET·W19 注入隔离）；
    #   plugin_root 透传（None → Step1 装/覆盖·W19 零破坏；真 plugin → Step2 删残留·W20）。
    if is_self_repo(pr):
        heal = heal_self_repo(pr, agents_target=agents_target, plugin_root=plugin_root)
    else:
        heal = heal_business_project(pr, agents_target=agents_target, plugin_root=plugin_root)

    # ── 固定步骤 5：dev_skeleton（W17-S1·所有项目含自指仓都建 dev/ 骨架·P2B-S1 反转自指豁免）──
    dev_skeleton_result = repair_dev_skeleton(pr)

    # ── 固定步骤 5b：per-W 子文件夹骨架（W25-S4·D9=D·源头消除覆盖）──────────────────────────
    #   读 rfc-approved.ini（W27-S5 双认旧名 .rfc-approved）STORY= → 建 dev/{W}/ per-W 自包含
    #   子结构（artifact_root=dev/{W}）。
    #   fail-soft：无活跃 W（两名皆缺 / 缺 STORY）→ 软跳过不阻塞（一级 dev/ 骨架已建）。
    _active_w = read_active_w(pr)
    if _active_w:
        repair_per_w_skeleton(pr, _active_w)

    # ── CLAUDE.md 真复检（heal §3 处置后·反映最新真相·消「陈旧 cm_base 报 missing 而 §3 已收敛」）──
    #   heal_business 的 converge_claude_md_section 已装 §3 / heal_self_repo 开发态 §3 豁免（开发仓
    #   自带 §3）→ 复检后 project_s3=ok（除非源异常）。consent 闸 broken（用户自定义冲突）须覆盖传播。
    cm_post = check_claude_md(pr)
    if cm_consent_broken is not None:
        cm_post = cm_consent_broken  # broken 传播（不被弱谓词 check 复检覆成 ok·W9 consent 冲突报人工）

    # ── prompts_hook 真复检（heal agent 四态壳处置后·单一解析点·消主路径假绿·W20 真复检不变式）──
    #   Step1 装齐 → 复检 ok；半迁移 STAGE_USAGE_NEW plugin 缺原生 → 复检 missing「需补 plugin」
    #   （W20-round3 EDGE-2）；与 heal 同 agents_dir/plugin_root 解析点（注入态恒等）。
    ph_recheck = check_prompts_hook(pr, agents_dir=agents_dir, plugin_root=plugin_root)

    # ── 适配层：heal_* 嵌套回执 + 固定步骤回执 → by_item 5 键扁平 list（4 硬约束·W21-FINISH-S3）──
    by_item = _adapt_heal_result(
        heal,
        register_result=register_result,
        ship_gate_result=ship_gate_result,
        dev_skeleton_result=dev_skeleton_result,
        claude_md_result=cm_post,
        prompts_hook_recheck=ph_recheck,
    )
    # 与既有 run_repair 返回顺序对齐（CLAUDE.md / prompts_hook / global_identity / pack / dev_skeleton）：
    #   main 据 item label 取项（by_item.get）·顺序不影响 all_ok（all() 与序无关）·但保稳定顺序便于调试。
    return [
        by_item["CLAUDE.md"],
        by_item["prompts_hook"],
        by_item["global_identity"],
        by_item["pack"],
        by_item["dev_skeleton"],
    ]


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _item(item, status, detail, repair_action, repairable) -> dict:
    return {"item": item, "status": status, "detail": detail,
            "repair_action": repair_action, "repairable": repairable}


def main() -> int:
    ap = argparse.ArgumentParser()
    # W3：--mode 单真相源映射 §8 菜单语义——
    #   check=选项2(只检不改) / repair=选项3(按检查补缺修坏) /
    #   establish=选项1(建立·幂等装齐)。repair 与 establish 同一 W1 能力
    #   （run_repair 幂等：缺则装=建立，坏则修=修复），仅语义标注区分，
    #   不开第二份编排（消 #1 单一修复编排路径不变式延续）。
    # W10/T2=B：新增 auto-heal——等价 check + 缺则装（幂等；全环境产物都自愈，
    # 包括 ship-gate / global_ironlaw 维度——但 global 仍守 §13 T1=B consent 闸
    # 不绕过：不传 --consent-global-ironlaw 时 auto-heal 绝不动全局 CLAUDE.md）。
    # 既有 check/repair/establish 三模式行为字节级不变（W10-AC8 向后兼容）。
    ap.add_argument("--mode",
                    choices=["check", "repair", "establish", "auto-heal",
                             "redetect-project-kind"],
                    default=None)
    # --check-only 保留为 --mode check 的向后兼容别名（调用方无需立即迁移）
    ap.add_argument("--check-only", action="store_true")
    # W9/T1=B：全局场景分流铁律段经用户**明确同意**才追加（缺段才动·
    # 已有跳过·疑冲突报人工不覆盖）。不传 = 默认守 §7.1 不自动改全局。
    ap.add_argument("--consent-global-ironlaw", action="store_true")
    ap.add_argument("--project-root", default=".")
    args = ap.parse_args()
    pr = Path(args.project_root).resolve()
    # 归一：--check-only → mode=check；--mode 未给且无 --check-only → 默认 repair
    # （保持旧『不带 --check-only 即修复』默认行为字节级兼容）。
    if args.mode is not None:
        mode = args.mode
    elif args.check_only:
        mode = "check"
    else:
        mode = "repair"
    # W16-S1：redetect-project-kind 单独处理，不走 check/repair 编排
    if mode == "redetect-project-kind":
        user_yaml = find_nearest_user_yaml(pr) or (pr / ".qiyi" / "user.yaml")
        result = redetect_project_kind(pr, user_yaml)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "ok" else 1

    check_only = mode == "check"
    repaired = []
    if check_only:
        # W2：复用 run_check（唯一只读编排路径，与 run_repair 对称覆盖 4 项·
        # 含 pack）。消除旧内联裸 3 项 list 死代码（漏 pack 且不对称）。
        # QIYI_AGENTS_TARGET 注入由 _global_agents_dir() 单一解析点统一处理。
        #
        # W20-round2 簇 B（F1·check 侧 Step2 语义适配·与 repair 侧 run_repair 对称）：
        #   check-only 也传**真实 plugin 根** = SKILL_ROOT.parent.parent（与 repair 侧 L2540
        #   同解析点）。使用态 + plugin 已迁原生 agents/ → check_prompts_hook 认「无残留=ok」
        #   非 Step1「查 7 missing」→ 消 round3 不对称遗漏（check 侧漏传 → Step2 check 误报
        #   missing → all_ok=false → rc=1 误报·实际 agent 走 plugin 级正常）。
        checks = run_check(pr, plugin_root=SKILL_ROOT.parent.parent)
        # W27-S1（DP5·M4/DR11）：pack 项 advice 在 check 输出可见（原仅 heal 路径有）。
        #   挂在 checks 内 item==pack 项上（与 heal 路径 pack["advice"] 同位对称·加键不改 6 维度）。
        for _c in checks:
            if _c.get("item") == "pack":
                _c["advice"] = _pack_advice_text(pr)
    else:
        # 消 #1③：main 复用 run_repair（**唯一修复编排路径**，
        # 不再内联各 repair_*，消除两份并行编排）。QIYI_AGENTS_TARGET
        # 注入由 _global_agents_dir() 单一解析点统一处理（不在此再分叉）。
        #
        # W10/T2=B auto-heal 语义：等价 check + 缺则装——复用 run_repair
        # 单一编排路径（run_repair 本身即幂等『已 ok 跳过、缺/坏则修』，恰是
        # 『check + 缺则装』语义不变式，无第二份编排）。auto-heal 与 establish/
        # repair 共用同一编排，仅 mode 字段语义标注区分；全局铁律段仍受
        # args.consent_global_ironlaw 闸控制（不绕过 §13 T1=B）。
        #
        # W20-S2-AC9（triage round2·防主路径空转·[[main-agent-selfverify-blindspot]]）：
        #   main 显式传**真实 plugin 根** = SKILL_ROOT.parent.parent（脚本所在 plugin 根·
        #   安装位 source/qiyi-aicoder-env/ 或开发仓同位）。使用态 + plugin 已迁原生 agents/
        #   → run_repair → repair_prompts_hook → STAGE_USAGE_NEW → 删 ~/.claude/agents/
        #   本 skill 残留解遮蔽（生产 auto-heal 真生效·非 round1 空转）。
        #   ⚠️ 只 main 传真实值；run_repair 默认 plugin_root=None（W19 既有测试不传 → Step1
        #   零破坏·铁律见 run_repair docstring）。SKILL_ROOT = Path(__file__).parent.parent
        #   （code-root skills/qiyi-aicoder-env/）→ .parent.parent = plugin 根。
        #
        # W27-S1（DP4·DR14 入口接线）：establish/repair/auto-heal 三入口（共用本 else 分支）
        #   在 project_kind 未定/存疑（uncertain：missing/mismatch/corrupted）时触发
        #   prompt_project_kind 5 类编号菜单（菜单写 stderr 防污染 stdout JSON·非交互
        #   由函数内**前置守门**软跳过用探测值——env/isatty 判据不碰 input 不打菜单·
        #   EOFError 仅余 isatty 误报兜底·不挂死·round2 #A）；已定且一致 → 不打扰
        #   （prompted=False）。prompted=True 语义 = 入口真触发了 prompt_project_kind
        #   （函数内软跳过也算触发·可观测回执）。
        #   先于 run_repair 跑（入口语义：project_kind 是编排输入·先确认再修复）。
        #   ⛔ 不写盘：.qiyi/user.yaml 会被 run_repair 内 S6-3 身份清理删除（持久化归
        #   --mode redetect-project-kind 既有命令·本接线只确认值进回执）。
        _pk_report = report_project_kind(pr)
        if _pk_report["uncertain"]:
            _pk_report["kind"] = prompt_project_kind(pr)
            _pk_report["prompted"] = True
        else:
            _pk_report["prompted"] = False
        rr = run_repair(pr, consent_global_ironlaw=args.consent_global_ironlaw,
                        plugin_root=SKILL_ROOT.parent.parent)
        by_item = {r["item"]: r for r in rr}
        # bmad 非 run_repair 范畴（不可自动装第三方）：单独检查后并入
        # 身份登记结果（global_identity）必入 main checks list，否则其 fix 漏出口
        # （run_repair 已 append register_global_identity 结果，main 取第 5 项；
        # by_item.get 防 KeyError，filter None 项兼容旧 run_repair 未串入场景）
        checks_raw = [by_item.get("CLAUDE.md"), check_bmad(),
                      by_item.get("prompts_hook"), by_item.get("pack"),
                      by_item.get("dev_skeleton"), by_item.get("global_identity")]
        checks = [c for c in checks_raw if c is not None]
        for c in checks:
            if c.get("repaired"):
                repaired.append({"item": c["item"], "repaired": c["repaired"]})
    all_ok = all(c["status"] == "ok" for c in checks)
    out = {
        "checks": checks,
        "all_ok": all_ok,
        "project_root": str(pr),
        "mode": mode,
        "check_only": check_only,
        "restart_required": bool(repaired) and not check_only,
        # W4 落点3：人类可读重启提示——restart_required 时给文案，否则空串
        # （check 模式无修复恒空）。与 restart_required 双字段，D10 锚此。
        "restart_hint": (RESTART_NOTICE if (bool(repaired) and not check_only) else ""),
        "repaired": repaired,
        # W9/T1=B：回显 consent 闸状态（True=用户已明确同意追加全局铁律段；
        # check 模式只读不改，按 flag 原值回显，一般 False）。
        "consent_global_ironlaw": bool(args.consent_global_ironlaw),
    }
    # W26-S5（N2·DR6·round2 修复 1·治根因 E 半处理）：把「项目目录框架现状」section
    #   并入 **check-only** 输出层——project_dir_overview 函数+单测早就有、但零调用点
    #   （main out dict 不含其结果·用户跑 `--mode check` 看不到目录 section·正是 RFC 自诊的
    #   根因 E『findings 半处理』在本 W 自身复发）。此处接线让用户跑 check 真看到目录现状。
    #   ⚠️ 契约红线：dir_overview 独立 section·**绝不进 run_check 6 维度 list**（checks 恒 6 项·
    #   project_dir_overview docstring L3929 明文「独立·绝不进 6 维度」）；只读探测·不写文件。
    #   只 check-only 并入（N2 docstring「由 main check-only 输出层单独并入」·repair/establish/
    #   auto-heal 不附目录现状·避免修复回执混入只读现状摘要）。
    if check_only:
        out["dir_overview"] = project_dir_overview(pr)
        # ═══ W27-S1 兑现批（H1 死代码接线·DR3=A §1.3 表·治根因 E「函数实现但零调用点」）═══
        #   以下 4 个 section 仿 dir_overview 模式：独立 section·**绝不进 run_check 6 维度 list**
        #   （checks 恒 6 项契约不动·新 section 是加键）；check 模式全部只读（零写入零交互）。
        # N1（DP1）：双级 CLAUDE.md 独立校验——全局级缺段+补丁建议·只报不写（DR5 fail-safe）。
        out["global_claude_md"] = check_claude_md_global(pr)
        # N4（DP2）：plugin cache 多版本残留报出（do_heal=False 只读·stale 清单可见）。
        out["plugin_cache"] = scan_plugin_cache_versions()
        # N5（DP3）：目录健康四态分类 + 项目根 9 历史残留扫出（只读·auto_clean 仅是建议清单·不删）。
        out["stray_artifacts"] = scan_stray_artifacts(pr)
        # DR14（DP4）：project_kind 只读报告（探测值 + 存疑标记·check 不交互不写盘）。
        out["project_kind"] = report_project_kind(pr)
        # M4/DR11（DP5）：claude_md_exempt.advice 在 check 输出可见（原仅 heal 路径有）。
        out["claude_md_exempt"] = report_claude_md_exempt(pr)
    else:
        # ═══ W27-S1 兑现批·写路径（repair/establish/auto-heal 共用）═══
        # DR14（DP4）：project_kind 回执（prompt 已在 run_repair 前触发·prompted 可观测）。
        out["project_kind"] = _pk_report
        # N4（DP2）：heal 清旧版（只删 < installed 当前版·fail-closed·cleaned 回执 + failed_out 半删可观测）。
        _pc_failed = []
        out["plugin_cache"] = scan_plugin_cache_versions(do_heal=True, failed_out=_pc_failed)
        # N5（DP3）：DR8=C 分级处置（明确过时 auto_clean 真清 + 存疑只给建议·cleaned 回执可审计）。
        out["stray_artifacts"] = heal_stray_artifacts(pr)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# W16-S3 DP-S1-13: deep_merge_orchestration
# ---------------------------------------------------------------------------

def deep_merge_orchestration(l1: dict, l2: dict, l3: dict) -> dict:
    """三层 schema deep_merge，优先级 L3 > L2 > L1。

    L1=出厂默认（templates/orchestration/{kind}.yaml），
    L2=全局偏好（global.yaml.orchestration_override），
    L3=项目级（.qiyi/user.yaml.orchestration_override）。

    合并规则：
    - dict 值递归深合并（L2 覆盖 L1，L3 覆盖 L2+L1）
    - 非 dict 值（list、str、int、bool 等）整体替换，不合并元素
    """
    import copy
    l1 = l1 or {}
    l2 = l2 or {}
    l3 = l3 or {}
    result = copy.deepcopy(l1)
    for layer in (l2, l3):
        if not layer:
            continue
        for key, value in layer.items():
            if isinstance(value, dict) and isinstance(result.get(key), dict):
                result[key] = deep_merge_orchestration(result[key], {}, value)
            else:
                result[key] = value
    return result


# ---------------------------------------------------------------------------
# W16-S3 DP-S1-14: inject_orchestration_to_contract
# ---------------------------------------------------------------------------

def inject_orchestration_to_contract(contract_path: Path, orchestration: dict) -> None:
    """将 deep_merge 结果注入 contract.yaml.orchestration 字段。

    幂等：重复调用覆盖旧值，其他字段保留不丢。
    """
    import yaml as _yaml
    contract_path = Path(contract_path)
    if not contract_path.exists():
        raise FileNotFoundError(f"contract.yaml not found: {contract_path}")
    try:
        text = contract_path.read_text(encoding="utf-8")
        data = _yaml.safe_load(text) or {}
    except (OSError, Exception) as e:
        raise IOError(f"Failed to read contract.yaml: {e}") from e
    data["orchestration"] = orchestration
    contract_path.write_text(
        _yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False),
        encoding="utf-8",
    )

