"""W19-S3 AC1+AC2 — 文档/提示词同步（grep substring 静态检查 · 方案 d）。

机械绑 contract.yaml acceptance（W19-S3-AC1 / W19-S3-AC2）+ uat/W19-S3.md test_id。
权威源：飞书 RFC v0.12《使用态漂移收敛》Step 1
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
  §5 影响面（SKILL.md 幂等语义改写 + #16 取消回写 prd/arch 配套·3 处发布物）。

方案 d（D3 改 agent/文档纪律）：提示词/文档语义类，grep substring 静态检查兜底，
不依赖运行实例（语义类靠 grep 锚 + review + 复盘）。

被测发布物（均 code-root = skills/qiyi-aicoder-env/）：
- SKILL.md（AC1 幂等语义 · W19-S1 D4 提前满足 → 回归保护断言）
- templates/agents/qiyi-orchestrator.md（AC2 #16 取消回写·9→8 阶段）
- templates/claude-md-block.md（AC2 #16 取消回写·7→6 阶段·sentinel 内 L12）
- templates/pack/feishu-sync.md（AC2 #16 取消回写·阶段步删回写保定位）

⛔ 铁律（W15 D1-F）：`assert X or Y` 二选一断言禁用；多判据一律拆独立全断言。
约束串：stdlib-only（pathlib），LF + UTF-8 无 BOM。
"""
from __future__ import annotations

from pathlib import Path

# tests/W19-S3/ → parent.parent.parent = skill root（与 W19-S1/S2 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent

SKILL_MD = SKILL_ROOT / "SKILL.md"
ORCHESTRATOR_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"
CLAUDE_MD_BLOCK = SKILL_ROOT / "templates" / "claude-md-block.md"
FEISHU_SYNC_MD = SKILL_ROOT / "templates" / "pack" / "feishu-sync.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# AC1 — SKILL.md 幂等语义 = 「内容指纹收敛到 == 源」+ §4 agent 安装说明对齐使用态收敛
#
# ⚠️ 此 AC 的实现已被 W19-S1 ship 的 D4 同步提前满足（SKILL.md L20/L67 已是
#    「SHA-256 内容指纹收敛」语义）。本测试 = 回归保护断言（验既有正确语义在位·
#    防未来回归），非 TDD「先红」（实现已存在）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s3_skillmd_idempotent_semantics_is_content_fingerprint_converge():
    """AC1（回归保护）：SKILL.md 幂等语义已为「内容指纹收敛」+ §4 agent 安装对齐收敛。

    实现状态：W19-S1 D4 同步提前满足（L20 幂等约束 / L67 agent 安装说明）。
    本测试断言既有正确语义在位、防回归到旧「存在即跳过」措辞。

    独立断言（⛔ 禁 assert X or Y · 全断言）：
      1. 含「内容指纹」（§4.2 收敛幂等核心词·现 L20/L67 命中）。
      2. §4 agent 安装说明含使用态收敛语义（漂移/旧版 → 覆盖到 == 源）。
      3. 现状无误导旧措辞：不再把「§13.3 已存在非空 → 跳过不覆盖」表述为
         agent/六件套/CLAUDE.md 段的幂等约束（精确锚「§13.3 跳过不覆盖」字面不作
         幂等约束·勿误伤 L111「目标已存在跳过不覆盖」= dev/ 散落产物收编语义）。
    """
    content = _read(SKILL_MD)

    # 1) 含「内容指纹」收敛幂等核心词（§4.2）
    assert "内容指纹" in content

    # 2) §4 agent 安装说明对齐使用态收敛语义（旧版漂移 → 覆盖到 == 源·非存在即跳过放过旧版）
    assert "漂移/旧版→覆盖到 == 源" in content

    # 3a) 现状无旧措辞：SKILL.md 不再把「§13.3 已存在非空 → 跳过不覆盖」作幂等约束
    #     （精确锚字面：旧 L20 措辞「沿用 §13.3『已存在非空 → 跳过不覆盖』」整串已移除）
    assert "沿用 §13.3" not in content
    # 3b) 旧「存在即跳过」单纯放过语义不再作为收敛幂等约束（精确锚「存在即跳过」字面缺位）
    assert "存在即跳过" not in content


# ═════════════════════════════════════════════════════════════════════════════
# AC2 — #16 取消回写 prd/arch（扩范围验 3 处发布物·严格 TDD 现状有回写 → 先红）
#
# 现状（左移自检）：qiyi-orchestrator.md L15 / claude-md-block.md L12 /
#   feishu-sync.md L5 三处发布物均编排「回写 prd/arch」→ 与 RFC #16「取消回写」冲突。
# 每处发布物独立断言（⛔ 禁 or 二选一）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s3_orchestrator_md_cancel_writeback_prd_arch():
    """AC2：3 处发布物都按 #16「取消回写 prd/arch」改写（语义同步）。

    独立断言（每处发布物独立全断言·⛔ 禁 assert A or B）：
      1. qiyi-orchestrator.md 不再表述「回写 prd/architecture」（负向·#16 字面被改写）。
      2. qiyi-orchestrator.md 阶段骨架是 8 阶段体系（标题不再「阶段 1-9」·新流程在位）。
      3. claude-md-block.md 不再表述「回写 prd/arch」（L12 取消回写）。
      4. claude-md-block.md 新流程表述在位（Planner 紧接 RFC 评审·无回写步）。
      5. feishu-sync.md 不再把「回写本地 docs/prd.md」作为阶段步骤（取消回写）。
      6. feishu-sync.md 保留「prd/arch 非评审面/设计来源」定位语义（信息不丢）。

    反例（fail）：#16 已取消回写但发布物仍编排回写 → 文档/行为不一致。
    """
    orch = _read(ORCHESTRATOR_MD)
    block = _read(CLAUDE_MD_BLOCK)
    feishu = _read(FEISHU_SYNC_MD)

    # ── 发布物 1：qiyi-orchestrator.md（9 → 8 阶段）────────────────────────────
    # 1) 负向：#16 取消回写 → 「回写 prd/architecture」字面被改写删除
    assert "回写 prd/architecture" not in orch
    # 2) 阶段骨架 8 阶段体系：标题不再「阶段 1-9」；改写后骨架表述在位
    assert "阶段 1-9" not in orch
    assert "§3 阶段 1-8" in orch
    # 改写后 8 阶段骨架关键流程表述在位（Deployer 重排到阶段 8）
    assert "阶段 8 dispatch qiyi-deployer ship" in orch
    # Deployer 阶段引用同步为阶段 8（原 L86「Deployer 阶段 9」改写）
    assert "Deployer 阶段 9" not in orch
    assert "Deployer 阶段 8" in orch

    # ── 发布物 2：claude-md-block.md（7 → 6 阶段·sentinel 内 L12）──────────────
    # 3) 负向：L12 取消回写 → 「回写 prd/arch」字面删除
    assert "回写 prd/arch" not in block
    # 4) 新流程表述在位：Planner 紧接 RFC 评审、无回写步（6 阶段体系）
    assert "阶段3 Planner 产 epic/story" in block
    assert "阶段6 Deployer 上线" in block
    # sentinel 严格配对未被破坏（绝不碰 BEGIN/END 两行本身）
    assert "SKY-AICODER-ENV:CLAUDE-MD-BLOCK:BEGIN" in block
    assert "SKY-AICODER-ENV:CLAUDE-MD-BLOCK:END" in block

    # ── 发布物 3：feishu-sync.md（取消回写步·保 prd/arch 定位）────────────────
    # 5) 不再把「回写本地 docs/prd.md」作为阶段步骤（取消回写）
    assert "回写本地 docs/prd.md" not in feishu
    # 6) 保留「prd/arch 非评审面/设计来源」定位语义（信息不丢）
    assert "非评审面" in feishu
    # 改写后明示「不回写」（取消回写正向语义在位）
    assert "不回写" in feishu
