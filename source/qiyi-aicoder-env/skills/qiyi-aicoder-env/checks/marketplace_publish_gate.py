#!/usr/bin/env python3
"""marketplace 发布门禁（W13 引入 · W27-S4 改自含结构校验）。

W27-S4 改造：原本脚本是「发布前端到端验证脚本」（checks/ 下·已删）的结论接入点
（subprocess 委托 + 透传其 green 结论）。该验证脚本经审计确认不在发布链路
（bump.sh 0 引用·六次 ship 零真跑·断言已与生产相反）已随 W12 评估族删除——
本门禁改为**自含的发布包结构校验**（stdlib only·不再委托外部验证脚本）：

  发布包结构断言全过 → 门禁放行（exit 0），允许 marketplace 发布；
  任一断言不过       → 门禁拦截（exit 1），禁止 marketplace 发布。

结构断言（发布包 = skill code-root·对应 `/plugin install` 后用户拿到的东西）：
  ① SKILL.md 在且非空（skill 清单·CC 识别入口）；
  ② checks/qiyi_env_check.py 在且可编译（核心引擎·语法坏=发布即坏）；
  ③ templates/ship-gate/qiyi-ship-gate.py 在且可编译（门禁分发件）；
  ④ templates/agents/ 含 ≥1 个 qiyi-*.md（六 agent 体系源·全空=发布包残缺）；
  ⑤ selftest.py 在且可编译（用户侧自检入口）。

退出码：
  0  门禁放行 — 结构断言全过，允许 marketplace 发布。
  1  门禁拦截 — 任一断言不过，禁止 marketplace 发布。

stdout（末行单行 JSON·保持 W13 输出契约形状）：
  {"publish_allowed": bool, "verify": {"green": bool, "asserts": [...], "missing": [...]}}

用法：
  marketplace_publish_gate.py [--release-pkg PATH]
  --release-pkg  待发布的发布包路径（默认 = 本 skill 仓根）。

W27-S4 移除（随端到端验证脚本删除一并退役）：
  --carrier local/docker 载体选择 + W13_REQUIRE_DOCKER 强制 Docker——二者服务于
  已删的端到端验证（隔离 HOME / 容器内装包），结构校验无载体概念；保留只会变成
  接受却不生效的「谎言参数」。旧调用方若仍传 --carrier 会得到 argparse 明确报错
  （fail-loud 优于静默吞掉）。
"""
import argparse
import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def _compiles(path: Path) -> bool:
    """py 文件可编译探测（语法级·不执行·stdlib compile）。"""
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        return True
    except (OSError, SyntaxError, ValueError):
        return False


def gate(release_pkg: Path) -> dict:
    """发布包结构校验（自含·只读·不装不跑）。

    返回 {publish_allowed: bool, verify: {green, asserts, missing}}——
    publish_allowed == green == 结构断言全过（保持 W13 输出契约形状·消费方不破）。
    """
    pkg = Path(release_pkg)
    asserts = []
    missing = []

    def _check(item: str, ok: bool, detail: str):
        asserts.append({"item": item, "pass": bool(ok), "detail": detail})
        if not ok:
            missing.append(f"{item}: {detail}")

    skill_md = pkg / "SKILL.md"
    _check("skill_md",
           skill_md.is_file() and skill_md.stat().st_size > 0,
           f"{skill_md}（skill 清单在且非空）")

    env_check = pkg / "checks" / "qiyi_env_check.py"
    _check("env_check_compiles",
           env_check.is_file() and _compiles(env_check),
           f"{env_check}（核心引擎在且可编译）")

    ship_gate = pkg / "templates" / "ship-gate" / "qiyi-ship-gate.py"
    _check("ship_gate_compiles",
           ship_gate.is_file() and _compiles(ship_gate),
           f"{ship_gate}（门禁分发件在且可编译）")

    agents_dir = pkg / "templates" / "agents"
    try:
        agent_count = (len(list(agents_dir.glob("qiyi-*.md")))
                       if agents_dir.is_dir() else 0)
    except OSError:
        agent_count = 0
    _check("agents_present", agent_count >= 1,
           f"{agents_dir} 含 {agent_count} 个 qiyi-*.md（agent 体系源非空）")

    selftest = pkg / "selftest.py"
    _check("selftest_compiles",
           selftest.is_file() and _compiles(selftest),
           f"{selftest}（自检入口在且可编译）")

    green = all(a["pass"] for a in asserts)
    return {"publish_allowed": green,
            "verify": {"green": green, "asserts": asserts, "missing": missing}}


def main() -> int:
    ap = argparse.ArgumentParser(
        description="marketplace 发布门禁（W13 引入·W27-S4 自含结构校验）")
    ap.add_argument("--release-pkg", default=None,
                    help="待发布的发布包路径（默认 = 本 skill 仓根）")
    args = ap.parse_args()
    release_pkg = (Path(args.release_pkg).resolve()
                   if args.release_pkg else SKILL_ROOT)
    result = gate(release_pkg)
    print(json.dumps(result, ensure_ascii=False))
    # 放行 exit 0 / 拦截 exit 1——发布脚本据此决定是否继续 publish。
    return 0 if result["publish_allowed"] else 1


if __name__ == "__main__":
    sys.exit(main())
