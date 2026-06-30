"""P2B-S1 — A1 dev/ 收敛（自指仓也建 dev/ 破豁免盲区）+ A3 外层仓 .gitignore 兜底。

机械绑 contract.yaml acceptance（uat/P2B-S1.md · 禁 assert X or Y 浅断言）：
  - AC1 test_p2b_s1_self_repo_builds_dev_skeleton          —— 反转 self-repo skip：也建 dev/
  - AC2 test_p2b_s1_dev_converges_scattered_artifacts      —— dev/ 收编散落开发产物
  - AC3 test_p2b_s1_dev_converge_idempotent                —— 幂等（重复跑一致/不破坏/不抛）
  - AC4 test_p2b_s1_outer_gitignore_has_source_rule_keeps_plugin —— 外层 .gitignore 三锚独立断言

被测：checks/qiyi_env_check.py
  - repair_dev_skeleton(project_root)  : A1 反转——is_self_repo 真时也建 dev/ + 收编散落产物
  - is_self_repo(root)                 : 三判据 AND（fixture 模拟自指）

约束：NFR16 stdlib-only / tmp_path + self_repo fixture 隔离（不真移开发仓产物）/
      跨设备 LF+UTF-8 无 BOM / 幂等。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/P2B-S1/ → parent.parent.parent = skill root（与 tests/W17-S1 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_p2b_s1", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# dev/ 一级骨架子目录（§2.5.2 · 与生产 DEV_SKELETON_SUBDIRS 同源）
DEV_SUBDIRS = ("staging", "rfc-preview", "subagent-share")


@pytest.fixture
def self_repo(tmp_path):
    """模拟开发仓自指（is_self_repo() 三判据 AND 全真）：

    判据 #1 basename == qiyi-aicoder-env
    判据 #2 templates/agents/qiyi-generator.md 文件指纹存在
    判据 #3 templates/pack/ 目录存在
    → is_self_repo()=True。

    A1 反转后：自指仓**也**建 dev/（不再 skip），破豁免盲区。
    隔离 tmp_path，绝不真移开发仓产物。
    """
    root = tmp_path / "qiyi-aicoder-env"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest\n", encoding="utf-8")
    (root / "checks").mkdir()
    agents = root / "templates" / "agents"
    agents.mkdir(parents=True)
    (agents / "qiyi-generator.md").write_text("# generator\n", encoding="utf-8")
    (root / "templates" / "pack").mkdir(parents=True)
    (root / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵（is_self_repo 新判据 #2/#3）
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    return root


def _seed_scattered_artifacts(root: Path):
    """在项目根铺散落开发产物（A1 收编对象）——对齐 UAT L24 + §2.5。

    覆盖：单文件（contract.yaml/stories.yaml/sprint-status.yaml/RESUME.md）+
    目录（docs/ uat/ .evidence/ .rfc-preview/）+ .*-staging/ 通配类。
    """
    (root / "contract.yaml").write_text("contract: v1\n", encoding="utf-8")
    (root / "contract-W13.yaml").write_text("contract: old\n", encoding="utf-8")
    (root / "stories.yaml").write_text("stories: []\n", encoding="utf-8")
    (root / "sprint-status.yaml").write_text("sprint: x\n", encoding="utf-8")
    (root / "RESUME.md").write_text("# resume\n", encoding="utf-8")
    docs = root / "docs"
    docs.mkdir()
    (docs / "rfc-final.md").write_text("# rfc\n", encoding="utf-8")
    uat = root / "uat"
    uat.mkdir()
    (uat / "P2B-S1.md").write_text("# uat\n", encoding="utf-8")
    ev = root / ".evidence"
    ev.mkdir()
    (ev / "x.txt").write_text("ev\n", encoding="utf-8")
    rp = root / ".rfc-preview"
    rp.mkdir()
    (rp / "p.md").write_text("preview\n", encoding="utf-8")
    staging = root / ".W15-staging"
    staging.mkdir()
    (staging / "s.txt").write_text("staging\n", encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# AC1 — 自指仓（is_self_repo=True）跑 repair 也建 dev/（反转现状 skip）
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s1_self_repo_builds_dev_skeleton(self_repo):
    """A1 反转：is_self_repo()=True 时 repair_dev_skeleton 也建 dev/ 骨架。

    现状（反转前）：self-repo 返回 SELF_REPO_EXEMPT_MSG 且不建 dev/（豁免盲区）。
    A1 后：dev/ + 三子目录被建立，status != SELF_REPO_EXEMPT_MSG（破盲区）。
    """
    # 前置自检：fixture 确实满足 is_self_repo()（三判据 AND）
    assert ec.is_self_repo(self_repo) is True

    r = ec.repair_dev_skeleton(self_repo)

    # dev/ 被建出（不再 skip）
    dev_root = self_repo / "dev"
    assert dev_root.exists()
    assert dev_root.is_dir()

    # 三子目录逐项独立断言（禁 assert X or Y）
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建

    # 回执 item == dev_skeleton，status 不再是 self-repo exempt（A1 破豁免）
    assert r["item"] == "dev_skeleton"
    assert r["status"] != ec.SELF_REPO_EXEMPT_MSG
    # 自指仓建成功 → 正常 ok 语义（UAT AC1：转为正常 ok/missing 语义）
    assert r["status"] == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# AC2 — dev/ 收编散落开发产物（contract*/stories.yaml/docs/uat/.evidence 等归 dev/）
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s1_dev_converges_scattered_artifacts(self_repo):
    """A1：项目根散落开发产物被收编进 dev/ 一处（plugin 根不再裸 untracked）。"""
    _seed_scattered_artifacts(self_repo)

    r = ec.repair_dev_skeleton(self_repo)
    dev_root = self_repo / "dev"

    # 散落产物收编进 dev/（逐项独立断言：在 dev/ 下 + 不再在根）
    assert (dev_root / "contract.yaml").exists()
    assert not (self_repo / "contract.yaml").exists()

    assert (dev_root / "contract-W13.yaml").exists()
    assert not (self_repo / "contract-W13.yaml").exists()

    assert (dev_root / "stories.yaml").exists()
    assert not (self_repo / "stories.yaml").exists()

    assert (dev_root / "sprint-status.yaml").exists()
    assert not (self_repo / "sprint-status.yaml").exists()

    assert (dev_root / "RESUME.md").exists()
    assert not (self_repo / "RESUME.md").exists()

    assert (dev_root / "docs").is_dir()
    assert not (self_repo / "docs").exists()

    assert (dev_root / "uat").is_dir()
    assert not (self_repo / "uat").exists()

    assert (dev_root / ".evidence").is_dir()
    assert not (self_repo / ".evidence").exists()

    assert (dev_root / ".rfc-preview").is_dir()
    assert not (self_repo / ".rfc-preview").exists()

    assert (dev_root / ".W15-staging").is_dir()
    assert not (self_repo / ".W15-staging").exists()

    # 收编内容未被破坏（抽样校验文件内容随迁移保留）
    assert (dev_root / "contract.yaml").read_text(encoding="utf-8") == "contract: v1\n"
    assert (dev_root / "docs" / "rfc-final.md").read_text(encoding="utf-8") == "# rfc\n"

    # repaired[] 含 dev_skeleton + 收编路径回执（UAT AC2）
    assert r["item"] == "dev_skeleton"
    assert "repaired" in r
    repaired_joined = "\n".join(r["repaired"])
    assert "contract.yaml" in repaired_joined
    assert "stories.yaml" in repaired_joined

    # 成品 6 项绝不被收编（成品边界铁律：不碰 SKILL.md/selftest.py/checks/templates/.gitignore）
    assert (self_repo / "SKILL.md").exists()
    assert not (dev_root / "SKILL.md").exists()
    assert (self_repo / "selftest.py").exists()
    assert not (dev_root / "selftest.py").exists()
    assert (self_repo / "checks").is_dir()
    assert not (dev_root / "checks").exists()
    assert (self_repo / "templates").is_dir()
    assert not (dev_root / "templates").exists()
    assert (self_repo / ".gitignore").exists()
    assert not (dev_root / ".gitignore").exists()


# ─────────────────────────────────────────────────────────────────────────────
# AC3 — 幂等（重复跑 dev/ 收敛结果一致 · 不重复移动 · 不破坏 · 不抛）
# ─────────────────────────────────────────────────────────────────────────────
def test_p2b_s1_dev_converge_idempotent(self_repo):
    """A1 幂等：dev/ 收敛后再跑一次不重复移动、不破坏已收编内容、不抛。"""
    _seed_scattered_artifacts(self_repo)

    # 第一次收敛
    ec.repair_dev_skeleton(self_repo)
    dev_root = self_repo / "dev"
    assert (dev_root / "contract.yaml").exists()

    # 在已收编内容里放哨兵 + dev/ 下放手工产物（模拟收敛后的真实开发态）
    sentinel = dev_root / "contract.yaml"
    sentinel.write_text("MANUAL-EDIT-AFTER-CONVERGE\n", encoding="utf-8")
    # W26-S2 DR15 退役顶层 subagent-share·哨兵改放 dev/ 根（顶层骨架已退役·不再建子目录）
    keep = dev_root / "keep.txt"
    keep.write_text("keep\n", encoding="utf-8")

    # 第二次收敛——不抛（无异常即通过此句）
    r2 = ec.repair_dev_skeleton(self_repo)

    # 不破坏已收编内容（哨兵内容未被二次移动覆盖）
    assert sentinel.read_text(encoding="utf-8") == "MANUAL-EDIT-AFTER-CONVERGE\n"
    # dev/ 下手工产物保留（幂等 mkdir exist_ok 同纪律）
    assert keep.exists()
    assert keep.read_text(encoding="utf-8") == "keep\n"

    # 二次跑不重复移动：根上已无散落产物（首次已收编），不应再产生收编回执项
    moved_again = [p for p in r2.get("repaired", []) if "contract.yaml" in p]
    assert moved_again == []

    # 三子目录仍在（幂等不破骨架）
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建


# ─────────────────────────────────────────────────────────────────────────────
# AC4 — 外层仓 .gitignore 含 source/*/ 规则 + 保留 skills/ 与 .claude-plugin/
# ─────────────────────────────────────────────────────────────────────────────
# 外层 marketplace 仓根（code-root 之外，design_point file 留空回退全扫）。
# SKILL_ROOT = source/qiyi-aicoder-env/skills/qiyi-aicoder-env
#   .parent          = .../skills
#   .parent.parent   = .../qiyi-aicoder-env（plugin 根 = source/qiyi-aicoder-env）
#   parents[3]       = .../source
#   parents[4]       = qiyi-aicoder-plugins（外层 marketplace 仓根）
OUTER_REPO_GITIGNORE = SKILL_ROOT.parents[3] / ".gitignore"


def test_p2b_s1_outer_gitignore_has_source_rule_keeps_plugin():
    """A3：外层仓 ~/dev/qiyi-aicoder-plugins/.gitignore 三锚独立断言（⛔ 禁 assert A or B）。

    锚 1：含 source/*/ 开发产物排除规则（收散落产物不进 git）
    锚 2：保留 skills/（成品边界不被误排）—— 反排除规则覆盖 skills/
    锚 3：保留 .claude-plugin/（成品边界）—— 反排除规则覆盖 .claude-plugin/
    """
    assert OUTER_REPO_GITIGNORE.exists(), (
        f"外层仓 .gitignore 不存在：{OUTER_REPO_GITIGNORE}"
    )
    text = OUTER_REPO_GITIGNORE.read_text(encoding="utf-8")

    # 锚 1：source/*/ 排除规则（独立断言）
    assert "source/*/" in text, "缺 source/*/ 开发产物排除规则"

    # 锚 2：保留 skills/（独立断言 · 反排除 source/*/skills/ 或等价）
    assert "!source/*/skills/" in text, "缺 skills/ 成品反排除（会误排成品）"

    # 锚 3：保留 .claude-plugin/（独立断言 · 反排除 source/*/.claude-plugin/ 或等价）
    assert "!source/*/.claude-plugin/" in text, (
        "缺 .claude-plugin/ 成品反排除（会误排 plugin manifest）"
    )
