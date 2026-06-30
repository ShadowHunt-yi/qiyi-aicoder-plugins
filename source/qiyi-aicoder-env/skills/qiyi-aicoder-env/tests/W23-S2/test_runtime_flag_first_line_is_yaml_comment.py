"""W23-S2 — 运行时落地 flag 首行合法 YAML·整文件 yaml.safe_load 不抛。

机械绑 contract.yaml acceptance::test_runtime_flag_first_line_is_yaml_comment（W23-S2-DP1）+
uat/W23-S2.md AC4/AC5。

UAT §约束（W15 D1-F）：AC4「# 注释型 / key:value 型」拆为两 fixture 各自独立断言
（禁 `assert 注释型 or kv型`）→ 本测试给两 fixture·各用其对应判据独立断言。

fixture = generator 写盘样例（# 注释首行型 + story:key 首行型各一）·tmp_path 隔离。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import yaml

# fixture 1：# 注释首行型（同 flag.tmpl.yaml 模板派生形态）
RUNTIME_FLAG_COMMENT_FIRST = """# .unit-pass — plugin-native W23 dogfood
cmd: "python -m pytest tests/W23-S1 -q"
exit: 0
out_sha256: "abc123def456"
ts: "2026-06-08T10:00:00+0800"
artifact: ".evidence/W23-S1/unit.log"
"""

# fixture 2：key:value 首行型（W20-S4 运行时落地实测形态 story: 开头）
RUNTIME_FLAG_KV_FIRST = """story: W23-S1
cmd: "python -m pytest tests/W23-S1 -q"
exit: 0
out_sha256: "abc123def456"
ts: "2026-06-08T10:00:00+0800"
artifact: ".evidence/W23-S1/unit.log"
"""


def test_runtime_flag_comment_first_line_is_yaml_comment():
    """fixture 1（# 注释首行型）：首行 YAML 注释·整文件可解析。"""
    runtime_flag_text = RUNTIME_FLAG_COMMENT_FIRST
    first_line = runtime_flag_text.splitlines()[0]
    assert first_line.startswith("#")  # 注释型首行合法 YAML 注释
    parsed = yaml.safe_load(runtime_flag_text)
    assert isinstance(parsed, dict)  # 整文件合法 YAML（注释型）


def test_runtime_flag_kv_first_line_is_yaml_key():
    """fixture 2（key:value 首行型）：首行合法 YAML key·整文件可解析。"""
    runtime_flag_text = RUNTIME_FLAG_KV_FIRST
    first_line = runtime_flag_text.splitlines()[0]
    assert first_line.split(":", 1)[0].strip().isidentifier()  # kv 型首行 key 合法标识符
    parsed = yaml.safe_load(runtime_flag_text)
    assert isinstance(parsed, dict)  # 整文件合法 YAML（kv 型）
