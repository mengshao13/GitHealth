"""analyzers/secret_check.py 离线单元测试。

全部使用虚构测试密钥；核心断言：完整密钥绝不出现在任何结果字段。
"""
from __future__ import annotations

import json

import pytest

from analyzers.secret_check import (
    MAX_HITS_PER_FILE,
    analyze_secrets,
    mask_secret,
)

# ---- 虚构测试密钥（非真实凭据） ----
FAKE_AWS = "AKIA" + "Q" * 16
FAKE_GHP = "ghp_" + "B" * 36
FAKE_API = "sk_live_51H8fakeKEYvalue123456"  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
FAKE_BEARER = "eyJhbGciOiJIUzI1NiJ9.FAKEPAYLOAD.FAKESIG"
FAKE_DB_PASS = "s3cr3tPass"
FAKE_DB_URI = f"postgres://admin:{FAKE_DB_PASS}@db.internal:5432/app"  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
FAKE_PASSWORD = "hunter2secret"


def dump(result):
    return json.dumps(result.issues, ensure_ascii=False)


def test_aws_key_high_and_masked():
    r = analyze_secrets({"cfg.py": f'key = "{FAKE_AWS}"\n'})
    assert any(i["rule"] == "SEC-001" and i["severity"] == "high" for i in r.issues)
    assert FAKE_AWS not in dump(r)


def test_private_key_marker():
    r = analyze_secrets({"id_rsa": "-----BEGIN RSA PRIVATE KEY-----\nMIIfake...\n"})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert any(i["rule"] == "SEC-002" and i["severity"] == "high" for i in r.issues)


def test_github_token_masked():
    r = analyze_secrets({"cfg.py": f'token = "{FAKE_GHP}"\n'})
    assert any(i["rule"] == "SEC-008" for i in r.issues)
    assert FAKE_GHP not in dump(r)


def test_api_key_assignment():
    r = analyze_secrets({"cfg.py": f'api_key = "{FAKE_API}"\n'})
    assert any(i["rule"] == "SEC-003" and i["severity"] == "high" for i in r.issues)
    assert FAKE_API not in dump(r)


@pytest.mark.parametrize("line", [
    'api_key = "your_api_key_here"',
    'api_key = "${API_KEY}"',
    'api_key = os.getenv("API_KEY")',
    'API_KEY = "<your-key>"',
    'api_key = "aaaaaaaaaaaaaaaaaaaa"',
])
def test_api_key_placeholders_not_flagged(line):
    r = analyze_secrets({"cfg.py": line + "\n"})
    assert not any(i["rule"] == "SEC-003" for i in r.issues)


def test_bearer_token_masked():
    r = analyze_secrets({"req.py": f'h = {{"Authorization": "Bearer {FAKE_BEARER}"}}\n'})
    assert any(i["rule"] == "SEC-004" for i in r.issues)
    assert FAKE_BEARER not in dump(r)


@pytest.mark.parametrize("line", [
    'h = {"Authorization": f"Bearer {token}"}',
    "Authorization: Bearer YOUR_TOKEN_HERE",
    "Authorization: Bearer <token>",
])
def test_bearer_placeholders_not_flagged(line):
    r = analyze_secrets({"req.py": line + "\n"})
    assert not any(i["rule"] == "SEC-004" for i in r.issues)


def test_hardcoded_password_medium():
    r = analyze_secrets({"cfg.py": f'password = "{FAKE_PASSWORD}"\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    issue = next(i for i in r.issues if i["rule"] == "SEC-005")
    assert issue["severity"] == "medium"
    assert FAKE_PASSWORD not in dump(r)


@pytest.mark.parametrize("line", [
    'password = "changeme"',
    'password = ""',
    'password = "${DB_PASS}"',
    'password = "your_password"',
])
def test_password_placeholders_not_flagged(line):
    r = analyze_secrets({"cfg.py": line + "\n"})
    assert not any(i["rule"] == "SEC-005" for i in r.issues)


def test_db_credentials_masked():
    r = analyze_secrets({"db.py": f'DSN = "{FAKE_DB_URI}"\n'})
    assert any(i["rule"] == "SEC-006" and i["severity"] == "high" for i in r.issues)
    assert FAKE_DB_PASS not in dump(r)


def test_db_without_credentials_not_flagged():
    r = analyze_secrets({"db.py": 'DSN = "postgres://localhost:5432/db"\n'})
    assert not any(i["rule"] == "SEC-006" for i in r.issues)


def test_real_env_is_high():
    r = analyze_secrets({".env": "SECRET=whatever\n"}, paths=[".env", "main.py"])
    issue = next(i for i in r.issues if i["rule"] == "SEC-007")
    assert issue["severity"] == "high"
    assert issue["file"] == ".env"
    # 不逐行枚举 .env 内容
    assert "whatever" not in dump(r)


@pytest.mark.parametrize("name", [".env.example", ".env.sample", ".env.template"])
def test_env_templates_not_leak(name):
    r = analyze_secrets({name: "API_KEY=your_key\n"}, paths=[name])
    assert r.issues == []
    assert name in r.env_example_files


def test_env_production_is_real():
    r = analyze_secrets({}, paths=[".env.production"])
    assert any(i["rule"] == "SEC-007" for i in r.issues)


def test_nested_env_detected():
    r = analyze_secrets({}, paths=["config/.env"])
    assert any(i["rule"] == "SEC-007" and i["file"] == "config/.env" for i in r.issues)


def test_dot_environment_not_env():
    r = analyze_secrets({}, paths=[".environment"])
    assert r.issues == []


def test_no_full_secret_anywhere():
    files = {
        "a.py": f'k1 = "{FAKE_AWS}"\nk2 = "{FAKE_GHP}"\napi_key = "{FAKE_API}"\n',
        "b.py": f'DSN = "{FAKE_DB_URI}"\npassword = "{FAKE_PASSWORD}"\n',
        "c.py": f'h = "Bearer {FAKE_BEARER}"\n',
    }
    r = analyze_secrets(files)
    blob = dump(r)
    for secret in (FAKE_AWS, FAKE_GHP, FAKE_API, FAKE_DB_PASS, FAKE_PASSWORD, FAKE_BEARER):
        assert secret not in blob
    assert r.suspected_count >= 6
    assert r.high_count >= 5


def test_line_numbers():
    r = analyze_secrets({"a.py": f'x = 1\nk = "{FAKE_AWS}"\n'})
    assert next(i for i in r.issues if i["rule"] == "SEC-001")["line"] == 2


def test_per_file_cap():
    files = {"spam.py": "".join(f'k{i} = "{FAKE_AWS}"\n' for i in range(50))}
    r = analyze_secrets(files)
    assert r.suspected_count == MAX_HITS_PER_FILE
    assert any("截断" in n for n in r.notes)


def test_clean_file():
    r = analyze_secrets({"main.py": "import os\nkey = os.environ['API_KEY']\n"})
    assert r.suspected_count == 0


def test_mask_function():
    assert mask_secret("short") == "****"
    masked = mask_secret(FAKE_AWS)
    assert masked.startswith("AKIA")
    assert masked.endswith("QQ")
    assert "*" in masked
    assert FAKE_AWS not in masked


# ---- SEC-009/010：独立出现的 sk- / AKID 密钥（邮件题目点名场景） ----
FAKE_OPENAI = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
FAKE_STRIPE = "sk_" + "live_" + "51H8fakeKEYvalue1234567890"
FAKE_AKID = "AKID" + "Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4"


def test_standalone_openai_key():
    r = analyze_secrets({"cfg.py": f'token = "{FAKE_OPENAI}"\n'})
    assert any(i["rule"] == "SEC-009" and i["severity"] == "high" for i in r.issues)
    assert FAKE_OPENAI not in dump(r)


def test_standalone_stripe_key():
    r = analyze_secrets({"cfg.py": f'key = "{FAKE_STRIPE}"\n'})
    assert any(i["rule"] == "SEC-009" for i in r.issues)
    assert FAKE_STRIPE not in dump(r)


def test_standalone_akid_key():
    r = analyze_secrets({"cfg.py": f'secret_id = "{FAKE_AKID}"\n'})
    assert any(i["rule"] == "SEC-010" and i["severity"] == "high" for i in r.issues)
    assert FAKE_AKID not in dump(r)


def test_bare_key_in_comment():
    # 注释/文档中裸出现的密钥也要抓
    r = analyze_secrets({"notes.md": f'调试用 {FAKE_OPENAI} 勿外传\n'})
    assert any(i["rule"] == "SEC-009" for i in r.issues)


def test_short_sk_prefix_not_flagged():
    r = analyze_secrets({"a.py": 'x = "sk-short"\n'})
    assert not any(i["rule"] == "SEC-009" for i in r.issues)


# ---- 行内豁免标注机制（githealth:allow）----
def test_allow_marker_skips_line():
    line = 'key = "' + "sk-" + "proj-" + 'A1b2C3d4E5f6G7h8I9j0K1l2"  # githealth:allow 虚构 fixture'
    r = analyze_secrets({"t.py": line + chr(10)})
    assert r.suspected_count == 0


def test_unannotated_secret_still_detected():
    val = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2"
    lines = 'a = "' + val + '"  # githealth:allow' + chr(10) + 'b = "' + val + '"' + chr(10)
    r = analyze_secrets({"t.py": lines})
    assert r.suspected_count == 1  # 仅豁免标注行，其余照常检测（无目录级盲区）
