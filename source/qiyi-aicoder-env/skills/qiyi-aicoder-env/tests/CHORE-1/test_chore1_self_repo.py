"""CHORE-1 v0.3 TDD — qiyi_env_check.py 开发仓自指识别 + pack auto-heal skip。

绑 contract.yaml CHORE-1 段（CHORE1-D1~D6 + CHORE1-AC1~AC7）+ docs/uat/CHORE-1.md
（TC-CHORE1-01 ~ TC-CHORE1-07）v0.3 版本。

v0.3 关键变化（飞书 RFC 2026-05-28 评审通过）：
- 判据 #2 由 git remote.origin.url 含 "qiyi-aicoder-env"
  改为 templates/agents/qiyi-generator.md 仓内文件指纹存在（脱开 git 状态依赖）。
- 测试中**不再 mock** read_git_remote_origin_url（该 helper v0.3 已删）；
  改为**真建** templates/agents/qiyi-generator.md + templates/pack/ 目录。
- 治根：Evaluator v0.2 真集成在主开发仓发现 git remote 空（Syncthing 不同步 .git/）
  → 原判据 #2 永远 False → guard 不触发 → 复现 5/27 .sky/pack/ 误装事故。

铁律：
- ⛔ `assert X or Y` 二选一断言禁用（W15 D1-F · check_c BoolOp 机制级识别）
- ⛔ 不破业务项目 auto-heal 契约（CHORE1-AC6 验 · business_project fixture 必装 7 件套）
- ✅ 跨平台 Path 不写 "/" 字符串拼接
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

# 同既有 tests/test_qiyi_env_check.py 模式：sys.path 注入 checks/ 后 import
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CHECKS_DIR = _PROJECT_ROOT / "checks"
if str(_CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(_CHECKS_DIR))

import qiyi_env_check  # noqa: E402  (after sys.path injection)
from qiyi_env_check import is_self_repo  # noqa: E402

SCRIPT = _CHECKS_DIR / "qiyi_env_check.py"
TEMPLATES_PACK_SRC = _PROJECT_ROOT / "templates" / "pack"


# ---------------------------------------------------------------------------
# fixture（v0.3 · 绑 docs/uat/CHORE-1.md fixture 设计参考段）
# ---------------------------------------------------------------------------

def _seed_templates_pack(repo: Path) -> None:
    """让 repo/templates/pack/ 至少装 7 件套占位（与真实 templates/pack/
    7 文件对齐：contract.tmpl.yaml / feishu-sync.md / flag.tmpl.yaml / rfc-approved.tmpl.ini
    / scenario-routing.md / skill-map.md / uat.tmpl.md）。

    AC6 断言 business_project 装齐 7 件套 → 业务项目 fixture 用真实 templates/pack/
    源拷贝（沿用 W1-AC3 / W10-AC1 既有语义）；self_repo fixture 仅需该目录存在
    满足判据 #3。
    """
    src = TEMPLATES_PACK_SRC
    dst = repo / "templates" / "pack"
    dst.mkdir(parents=True, exist_ok=True)
    if src.exists():
        for p in src.iterdir():
            if p.is_file():
                (dst / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")


def _seed_self_repo_fingerprint(repo: Path) -> None:
    """v0.3 判据 #2 仓内文件指纹：真建 templates/agents/qiyi-generator.md
    （替换原 v0.2 git remote 判据 · 脱开 git 状态依赖）。
    """
    agent_dir = repo / "templates" / "agents"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "qiyi-generator.md").write_text(
        "# qiyi-generator agent fixture (v0.3 fingerprint)",
        encoding="utf-8",
    )


@pytest.fixture
def self_repo_fixture(tmp_path, monkeypatch):
    """v0.3 三判据全 ✅ 的 self-repo mock（真建仓内文件指纹）。

    判据 #1 cwd basename == "qiyi-aicoder-env"
    判据 #2 (v0.3) templates/agents/qiyi-generator.md 存在（真建文件指纹）
    判据 #3 templates/pack/ 目录存在（装 7 件套源，让 self_repo 也具备
            auto-heal 可达态——用于反证 guard 真生效而非"templates/pack 缺源所以无装"）。
    """
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_self_repo_fingerprint(repo)
    _seed_templates_pack(repo)
    (repo / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵（is_self_repo 新判据 #2/#3）
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def business_project_fixture(tmp_path, monkeypatch):
    """v0.3 三判据其一 ❌ 的业务项目 mock（如 sky-policy-review）。

    差异：
      - cwd basename = "sky-policy-review" 判据 #1 ❌
      - 不建 templates/agents/qiyi-generator.md 判据 #2 ❌（业务项目本就无此路径）
      - templates/pack/ 仍装齐源（业务项目装环境时由 skill 提供模板源），
        用于断言 auto-heal 正常装 7 件套到 .sky/pack/。
    """
    repo = tmp_path / "sky-policy-review"
    repo.mkdir()
    _seed_templates_pack(repo)
    monkeypatch.chdir(repo)
    return repo


def _run_script(project_root: Path, mode: str = "check", extra_env: dict | None = None):
    """子进程跑 qiyi_env_check.py，HOME 隔离到 tmp_path 防污染 host。"""
    import os as _os
    iso_home = project_root.parent / "_iso_home"
    iso_home.mkdir(exist_ok=True)
    (iso_home / ".claude").mkdir(exist_ok=True)
    (iso_home / ".claude" / "agents").mkdir(exist_ok=True)
    (iso_home / ".claude" / "scripts").mkdir(exist_ok=True)
    env = {k: v for k, v in _os.environ.items() if k != "SKY_AGENTS_TARGET"}
    env["HOME"] = str(iso_home)
    if extra_env:
        env.update(extra_env)
    args = [sys.executable, str(SCRIPT), "--mode", mode,
            "--project-root", str(project_root)]
    r = subprocess.run(args, capture_output=True, text=True, env=env)
    return r


# ---------------------------------------------------------------------------
# TC-CHORE1-01：CHORE1-AC1 — 三判据全 ✅ → is_self_repo() 返回 True
# ---------------------------------------------------------------------------

def test_chore1_self_repo_three_predicates_all_true_returns_true(
    tmp_path, monkeypatch
):
    """v0.3 三判据全 ✅ (basename + templates/agents/qiyi-generator.md + templates/pack/) → True。

    v0.3 关键变化：不再 mock read_git_remote_origin_url（已删 helper）；
    真建 templates/agents/qiyi-generator.md 文件指纹。
    """
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    # 判据 #2 (v0.3)：仓内文件指纹
    (repo / "templates" / "agents").mkdir(parents=True)
    (repo / "templates" / "agents" / "qiyi-generator.md").write_text(
        "# qiyi-generator agent", encoding="utf-8",
    )
    # 判据 #3：templates/pack/ 目录
    (repo / "templates" / "pack").mkdir(parents=True)
    # W21-S1：明牌哨兵（新判据 #2/#3 取代旧家具）
    (repo / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(repo)
    assert is_self_repo(repo) is True


# ---------------------------------------------------------------------------
# TC-CHORE1-02：CHORE1-AC2 — 三判据任一 ❌ → False（3 子用例 · ⛔ 禁 or 断言）
# ---------------------------------------------------------------------------

def test_chore1_self_repo_any_predicate_false_returns_false(tmp_path):
    """v0.3 三判据任一缺 → False。3 子用例独立 assert，⛔ 禁 `assert X or Y`。"""
    # ---- 子用例 a：判据 #1 ❌（cwd basename != "qiyi-aicoder-env"）----
    repo_a = tmp_path / "other-name"
    repo_a.mkdir()
    (repo_a / "templates" / "agents").mkdir(parents=True)
    (repo_a / "templates" / "agents" / "qiyi-generator.md").write_text("# x", encoding="utf-8")
    (repo_a / "templates" / "pack").mkdir(parents=True)
    assert is_self_repo(repo_a) is False  # 独立断言

    # ---- 子用例 b (v0.3)：判据 #2 ❌（无 templates/agents/qiyi-generator.md 仓内文件指纹）----
    repo_b = tmp_path / "b-parent" / "qiyi-aicoder-env"
    repo_b.mkdir(parents=True)
    (repo_b / "templates" / "pack").mkdir(parents=True)
    # 故意不建 templates/agents/qiyi-generator.md
    assert is_self_repo(repo_b) is False  # 独立断言

    # ---- 子用例 c：判据 #3 ❌（无 templates/pack/ 目录）----
    repo_c = tmp_path / "c-parent" / "qiyi-aicoder-env"
    repo_c.mkdir(parents=True)
    (repo_c / "templates" / "agents").mkdir(parents=True)
    (repo_c / "templates" / "agents" / "qiyi-generator.md").write_text("# x", encoding="utf-8")
    # 故意不建 templates/pack/
    assert is_self_repo(repo_c) is False  # 独立断言


# ---------------------------------------------------------------------------
# TC-CHORE1-03：CHORE1-AC3 — self_repo fixture → pack auto-heal skipped
# ---------------------------------------------------------------------------

def test_chore1_self_repo_skips_pack_autoheal(self_repo_fixture):
    """self_repo 下跑 auto-heal mode：不应装 .sky/pack/，repaired[] 无 pack。"""
    project_root = self_repo_fixture
    r = _run_script(project_root, mode="auto-heal")
    assert r.returncode in (0, 1), f"unexpected exit {r.returncode}: {r.stderr}"
    data = json.loads(r.stdout)

    # 核心断言 1：.sky/pack/ 目录绝不被装
    pack_install_dir = project_root / ".sky" / "pack"
    assert not pack_install_dir.exists(), (
        f"self_repo 不应装 .sky/pack/，实际存在：{list(pack_install_dir.iterdir())}"
        if pack_install_dir.exists() else "should not exist"
    )

    # 核心断言 2：repaired[] 中无 pack item
    pack_repaired = [r for r in data.get("repaired", []) if r["item"] == "pack"]
    assert pack_repaired == [], f"self_repo 不应有 pack repair 回执，实际：{pack_repaired}"


# ---------------------------------------------------------------------------
# TC-CHORE1-04：CHORE1-AC4 — self_repo fixture → pack 输出含 "self-repo exempt"
# ---------------------------------------------------------------------------

def test_chore1_self_repo_pack_status_exempt_message(self_repo_fixture):
    """self_repo 下 check 模式：pack item 的 status / detail 含 "self-repo exempt"。"""
    project_root = self_repo_fixture
    r = _run_script(project_root, mode="check")
    data = json.loads(r.stdout)
    pack_items = [c for c in data["checks"] if c["item"] == "pack"]
    assert len(pack_items) == 1, f"checks 应含且只含一项 pack，实际：{pack_items}"
    pack = pack_items[0]
    haystack = (pack.get("status", "") + " " + pack.get("detail", ""))
    assert "self-repo exempt" in haystack, (
        f"pack 项 status/detail 应含 'self-repo exempt'，实际：status={pack.get('status')!r} "
        f"detail={pack.get('detail')!r}"
    )


# ---------------------------------------------------------------------------
# TC-CHORE1-05：CHORE1-AC5 — self_repo fixture → 其他 check 项仍正常跑
# ---------------------------------------------------------------------------

def test_chore1_self_repo_other_checks_still_run(self_repo_fixture):
    """self_repo 下 CLAUDE.md / BMAD / prompts_hook 等真业务 check 项仍正常跑 +
    不被错误标 "self-repo exempt"（D2 a 核心契约：只跳"给业务项目装的副本"类项）。

    P2B-S1（A1 · 反转 W17-S1）：self-repo 自指豁免集收窄为 {pack} 一项——
    dev_skeleton 不再豁免（A1 改为自指仓也建 dev/ + 收编散落产物，破豁免盲区）。
    其余真业务 check（CLAUDE.md/BMAD/prompts_hook/global_identity/dev_skeleton）一律
    正常跑、绝不 exempt（dev_skeleton 在自指仓走正常 ok/missing 语义）。"""
    project_root = self_repo_fixture
    r = _run_script(project_root, mode="check")
    data = json.loads(r.stdout)
    items = [c["item"] for c in data["checks"]]
    # 三个核心 check 项必在
    assert "CLAUDE.md" in items, f"CLAUDE.md check 缺失，实际 items={items}"
    assert "BMAD" in items, f"BMAD check 缺失，实际 items={items}"
    assert "prompts_hook" in items, f"prompts_hook check 缺失，实际 items={items}"
    # 自指豁免白名单（给业务项目装的产物类）：仅 pack（P2B-S1 A1 移除 dev_skeleton）
    SELF_REPO_EXEMPT_ITEMS = {"pack"}
    # 白名单外的真业务项 status 绝不为 self-repo exempt
    non_exempt = [c for c in data["checks"]
                  if c["item"] not in SELF_REPO_EXEMPT_ITEMS]
    for check in non_exempt:
        assert check["status"] != "self-repo exempt", (
            f"真业务项 {check['item']} status 不应为 'self-repo exempt'，"
            f"实际：{check['status']}"
        )


# ---------------------------------------------------------------------------
# TC-CHORE1-06：CHORE1-AC6 — business_project fixture → pack 正常装 7 件套
# ---------------------------------------------------------------------------

def test_chore1_business_project_normal_autoheal_pack(business_project_fixture):
    """业务项目跑 auto-heal：W26-S1 P25/DR1 退役——不装 .sky/pack 副本（读 plugin 正本）。

    ⚠️ W26-S1 P25/DR1 退役适配（RFC §3.7）：原验「pack 7 件套正常装齐 .sky/pack」（装副本契约）·
    该契约已退役（.sky/pack 副本零消费方·读 plugin 正本）。退役后业务项目 auto-heal 不装副本·
    本测试改验退役语义（不装副本 + pack item 非 exempt + 退役态 ok）。
    """
    project_root = business_project_fixture
    r = _run_script(project_root, mode="auto-heal")
    data = json.loads(r.stdout)

    # 核心断言 1：W26 退役——业务项目不装 .sky/pack/ 副本（读 plugin 正本）
    pack_dir = project_root / ".sky" / "pack"
    assert not pack_dir.exists(), (
        f"P25 退役：业务项目不装 .sky/pack/ 副本（读 plugin 正本）。stdout: {r.stdout[:500]}"
    )

    # 核心断言 2：业务项目下 pack item 绝不是 exempt（业务项目走退役检查·非开发仓豁免）
    pack_items = [c for c in data["checks"] if c["item"] == "pack"]
    assert len(pack_items) == 1
    assert pack_items[0]["status"] != "self-repo exempt", (
        f"业务项目 pack 不应 exempt，实际 status={pack_items[0]['status']}"
    )

    # 核心断言 3：退役正确态——无 .sky/pack 副本 → pack item status==ok（读 plugin 正本）
    assert pack_items[0]["status"] == "ok", (
        f"P25 退役：业务项目无 .sky/pack 副本应 ok（退役正确态），实际 {pack_items[0]['status']}"
    )


# ---------------------------------------------------------------------------
# TC-CHORE1-07：CHORE1-AC7 — symlink 终点 basename == "qiyi-aicoder-env" 识别
# ---------------------------------------------------------------------------

def test_chore1_symlink_basename_recognized(tmp_path, monkeypatch):
    """cwd 是 symlink，终点 basename == "qiyi-aicoder-env" → D1 「或 symlink 终点 basename」生效。

    v0.3：判据 #2 改真建 templates/agents/qiyi-generator.md（不再 mock git remote）。
    """
    real_repo = tmp_path / "lanes-shared" / "lane3-agent" / "qiyi-aicoder-env"
    real_repo.mkdir(parents=True)
    # 判据 #2 (v0.3)：真建文件指纹
    (real_repo / "templates" / "agents").mkdir(parents=True)
    (real_repo / "templates" / "agents" / "qiyi-generator.md").write_text("# x", encoding="utf-8")
    # 判据 #3
    (real_repo / "templates" / "pack").mkdir(parents=True)
    # W21-S1：明牌哨兵（symlink 终点 real_repo 挂牌）
    (real_repo / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    symlink_parent = tmp_path / "dev"
    symlink_parent.mkdir()
    # symlink basename 故意不同（"linked-as-other"），证明「终点 basename」子句生效
    symlink_path = symlink_parent / "linked-as-other"
    symlink_path.symlink_to(real_repo, target_is_directory=True)
    # 经 symlink 路径调 is_self_repo：判据 #1 「basename != qiyi-aicoder-env」直觉为 False，
    # 但 D1 「或 symlink 终点 basename == qiyi-aicoder-env」子句应生效 → True
    assert is_self_repo(symlink_path) is True
