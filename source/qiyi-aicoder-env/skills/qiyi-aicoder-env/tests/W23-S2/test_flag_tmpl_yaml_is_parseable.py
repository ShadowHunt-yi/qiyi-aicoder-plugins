"""W23-S2 — flag.tmpl.yaml 整文件可 yaml.safe_load 解析（首行 # 注释不破坏解析）。

机械绑 contract.yaml acceptance::test_flag_tmpl_yaml_is_parseable（W23-S2-DP1）+
uat/W23-S2.md AC1/AC2/AC3。

D3 重定义（查实事实2）：flag.tmpl 改名后 flag.tmpl.yaml 首行已是 `# .{phase}-pass — …`
（合法 YAML 注释）·意图（.yaml 高亮无瑕疵）已达成 → 本 Story = 钉死整文件可解析回归护栏。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

from pathlib import Path

import yaml

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent


def test_flag_tmpl_yaml_is_parseable():
    flag_text = (SKILL_ROOT / "templates" / "pack" / "flag.tmpl.yaml").read_text(
        encoding="utf-8"
    )
    first_line = flag_text.splitlines()[0]
    assert first_line.startswith("#")  # 首行 YAML 注释·非裸文本描述
    parsed = yaml.safe_load(flag_text)
    assert isinstance(parsed, dict)  # 整文件合法 YAML（首行注释不破坏解析）
    assert "out_sha256" in parsed  # 证据块字段保留（改名前后稳定锚）
