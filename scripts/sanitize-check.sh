#!/usr/bin/env bash
# 推送前敏感信息门禁
# 严禁：真凭证、个人绝对路径、客户 PII
set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

EXCLUDE='--exclude-dir=.git --exclude=sanitize-check.sh'

fail=0

scan() {
    local label="$1"
    local pattern="$2"
    local matches
    matches=$(grep -r -n -E $EXCLUDE "$pattern" . 2>/dev/null || true)
    if [ -n "$matches" ]; then
        echo "[FAIL] ${label}:"
        echo "$matches" | sed 's/^/    /'
        fail=$((fail + 1))
    else
        echo "[OK]   ${label}"
    fi
}

echo "=== sanitize-check ==="

# 真·凭证（绝不能 commit）
scan "app_secret 形态"         "app_secret[[:space:]]*[:=]"
scan "encrypt_key 形态"        "encrypt_key[[:space:]]*[:=]"
scan "user_access_token"       "u-[a-zA-Z0-9_-]{40,}"
scan "tenant_access_token"     "t-[a-zA-Z0-9_-]{40,}"
scan "阿里云 AccessKey"        "LTAI[0-9A-Za-z]{12,}"
scan "AWS AccessKey"           "AKIA[0-9A-Z]{16}"
scan "GitHub PAT"              "ghp_[A-Za-z0-9]{36}"
scan "JWT Token"               "eyJ[A-Za-z0-9_-]+\\.eyJ[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+"
scan "私钥 PEM"                "BEGIN (RSA |DSA |EC |OPENSSH |PGP )?PRIVATE KEY"

# 个人绝对路径（非凭证，但影响跨设备复用）
scan "Windows 用户绝对路径"    "C:\\\\Users\\\\[a-zA-Z]"
scan "Linux 用户绝对路径"      "/home/[a-zA-Z]"
scan "Mac 用户绝对路径"        "/Users/[a-zA-Z]"

# 客户 PII
scan "身份证号"                "\\b[1-9][0-9]{16}[0-9Xx]\\b"
scan "手机号明文"              "(^|[^0-9])1[3-9][0-9]{9}([^0-9]|$)"

# 内部系统残留
scan "内部 git 地址"           "git\\.517la\\.com"
scan "内部飞书域名"            "k34w0rqi63\\.feishu\\.cn"

echo ""
if [ $fail -eq 0 ]; then
    echo "SANITIZE PASS"
    exit 0
else
    echo "SANITIZE FAIL: ${fail} 项命中"
    exit 1
fi
