#!/usr/bin/env python3
"""overwrite-verdict.py — 固化覆写 reviewer json 的 verdict 字段（W25-S6 D14）.

替代主 agent triage 手工改 json（手改易漏字段 / 破 json）。只改 verdict 取值，
其余字段（route / findings / reviewer / ts 等）原样保留；写回前用 json 序列化保证不破 json。

用法:
    overwrite-verdict.py <reviewer.json> --verdict <approved|changes_requested> [--reason "triage 读码核实属实"]

边界（D12·呼应 orch-scaffold.sh 红线）：本工具只做「覆写 verdict 取值」确定性动作；
triage 是否该覆写、覆写成什么值，是主 agent 的流程决策——本脚本不替主 agent 判断真伪。

退出码: 0 成功覆写 / 2 输入错误（文件不存在 / verdict 非法 / json 损坏）·失败时不破坏原文件。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

# 与门禁 qiyi-ship-gate.VALID_VERDICTS 单一正本对齐（词表外非法·D5=B triage 覆写仍限两值）
VALID_VERDICTS = ("approved", "changes_requested")


def overwrite_verdict(path: Path, verdict: str, reason: str | None) -> dict:
    """读 reviewer json → 覆写 verdict（保其余字段）→ 写回. 返回新 dict。

    fail-closed：verdict 非法 / 文件不存在 / json 损坏一律抛 → 调用方退 2 且不写回。
    """
    if verdict not in VALID_VERDICTS:
        raise ValueError(
            f"verdict 非法: {verdict!r}（须 ∈ {VALID_VERDICTS}·与门禁词表正本对齐）"
        )
    if not path.is_file():
        raise FileNotFoundError(f"reviewer json 不存在: {path}")

    # 先解析（json 损坏 → JSONDecodeError 抛·原文件不动）
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"reviewer json 顶层非 object: {path}")

    data["verdict"] = verdict  # 只改 verdict 取值·其余字段原样保留（不漏字段）
    if reason is not None:
        data["triage_reason"] = reason  # triage 覆写理由留痕（追加·不覆盖既有字段）

    # 原子写：先写同目录临时文件 → os.replace 原子替换（崩溃中途不留半截 json·round2 #4）.
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, str(path))  # 同文件系统内原子替换
    except BaseException:
        # 失败清理临时文件·不留残骸（原文件保持不动·fail-closed）
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return data


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="覆写 reviewer json 的 verdict 字段")
    parser.add_argument("json_path", help="reviewer json 路径")
    parser.add_argument("--verdict", required=True, help="覆写值 (approved|changes_requested)")
    parser.add_argument("--reason", default=None, help="triage 覆写理由（留痕·可选）")
    args = parser.parse_args(argv)

    try:
        data = overwrite_verdict(Path(args.json_path), args.verdict, args.reason)
    except (ValueError, FileNotFoundError, json.JSONDecodeError, OSError) as e:
        print(f"⛔ {e}", file=sys.stderr)
        return 2

    print(f"✅ verdict → {data['verdict']}（其余字段保留·json 完好）: {args.json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
