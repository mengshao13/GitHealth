"""core/github_client.py 离线单元测试（httpx MockTransport，不消耗真实 API 配额）。

覆盖：URL 校验（含 SSRF 用例）、错误分类、元数据/SHA/Tree 解析、
文件读取的安全跳过、Token 注入。全部使用虚构数据。
"""
from __future__ import annotations

import base64

import httpx
import pytest

from core.github_client import (
    FileContent,
    GitHubClient,
    GitHubError,
    InvalidRepoURL,
    is_binary_path,
    looks_binary,
    parse_repo_url,
)

# ---------------------------------------------------------------- URL 校验


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.com/octocat/Hello-World", ("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World.git", ("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World/", ("octocat", "Hello-World")),
        ("https://www.github.com/octocat/Hello-World", ("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World?tab=readme", ("octocat", "Hello-World")),
        ("  https://github.com/octocat/Hello-World  ", ("octocat", "Hello-World")),
    ],
)
def test_parse_valid(url, expected):
    assert parse_repo_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        None,
        "http://github.com/o/r",                      # 非 https
        "ftp://github.com/o/r",                       # 非 https
        "https://gitlab.com/o/r",                     # 其他主机
        "https://github.com.evil.com/o/r",            # 伪装子域（SSRF）
        "https://evil.com/?next=github.com/o/r",      # 其他主机（SSRF）
        "https://127.0.0.1/o/r",                      # 内网 IP（SSRF）
        "https://user:pass@github.com/o/r",           # 内嵌凭据
        "https://github.com:8080/o/r",                # 非标准端口
        "https://github.com/o/r/tree/main",           # 子路径
        "https://github.com/o",                       # 缺少 repo
        "https://github.com/",                        # 空路径
    ],
)
def test_parse_invalid(url):
    with pytest.raises(InvalidRepoURL):
        parse_repo_url(url)


# ---------------------------------------------------------------- 测试工具

REPO_PAYLOAD = {
    "name": "Hello-World",
    "full_name": "octocat/Hello-World",
    "description": "虚构测试仓库",
    "language": "Python",
    "default_branch": "main",
    "html_url": "https://github.com/octocat/Hello-World",
    "updated_at": "2026-01-01T00:00:00Z",
    "pushed_at": "2026-01-02T00:00:00Z",
    "size": 42,
}


def make_client(handler) -> GitHubClient:
    # token="" 显式禁用环境变量 Token，保证测试离线可复现
    return GitHubClient(token="", transport=httpx.MockTransport(handler))


def ok(payload):
    return lambda request: httpx.Response(200, json=payload)


# ---------------------------------------------------------------- 元数据 / SHA / Tree


def test_repo_info():
    client = make_client(ok(REPO_PAYLOAD))
    info = client.get_repo_info("octocat", "Hello-World")
    assert info.full_name == "octocat/Hello-World"
    assert info.language == "Python"
    assert info.default_branch == "main"
    assert info.size_kb == 42
    client.close()


def test_latest_commit_sha():
    client = make_client(ok([{"sha": "abc123def456"}]))
    assert client.get_latest_commit_sha("o", "r", "main") == "abc123def456"
    client.close()


def test_latest_commit_sha_empty_branch():
    client = make_client(ok([]))
    with pytest.raises(GitHubError) as ei:
        client.get_latest_commit_sha("o", "r", "main")
    assert ei.value.kind == "not_found"
    client.close()


def test_latest_commit_sha_single_object():
    # 真实 API：/commits/{ref} 返回单个提交对象而非数组（真实冒烟测试发现的形态）
    client = make_client(ok({"sha": "abc123def456", "commit": {"message": "x"}}))
    assert client.get_latest_commit_sha("o", "r", "main") == "abc123def456"
    client.close()


def test_latest_commit_sha_bad_object():
    client = make_client(ok({}))
    with pytest.raises(GitHubError) as ei:
        client.get_latest_commit_sha("o", "r", "main")
    assert ei.value.kind == "unknown"
    client.close()


def test_tree_and_truncated():
    payload = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": 10, "sha": "x1"},
            {"path": "src", "type": "tree", "sha": "x2"},
        ],
        "truncated": True,
    }
    client = make_client(ok(payload))
    result = client.get_tree("o", "r", "main")
    assert result.truncated is True
    assert result.entries[0].path == "README.md"
    assert result.entries[1].type == "tree"
    client.close()


# ---------------------------------------------------------------- 错误分类


@pytest.mark.parametrize(
    "status,headers,kind",
    [
        (404, {}, "not_found"),
        (403, {"X-RateLimit-Remaining": "0"}, "rate_limited"),
        (429, {}, "rate_limited"),
        (403, {}, "forbidden"),
        (500, {}, "server_error"),
        (503, {}, "server_error"),
        (302, {}, "unknown"),
    ],
)
def test_error_kinds(status, headers, kind):
    client = make_client(
        lambda request: httpx.Response(status, headers=headers, json={})
    )
    with pytest.raises(GitHubError) as ei:
        client.get_repo_info("o", "r")
    assert ei.value.kind == kind
    assert ei.value.message  # 必须有可读中文原因
    client.close()


def test_timeout():
    def handler(request):
        raise httpx.ConnectTimeout("timed out", request=request)

    client = make_client(handler)
    with pytest.raises(GitHubError) as ei:
        client.get_repo_info("o", "r")
    assert ei.value.kind == "timeout"
    client.close()


def test_network_error():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    client = make_client(handler)
    with pytest.raises(GitHubError) as ei:
        client.get_repo_info("o", "r")
    assert ei.value.kind == "network"
    client.close()


# ---------------------------------------------------------------- 文件读取


def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def contents_payload(content: str, size: int | None = None, encoding: str = "base64"):
    return {
        "encoding": encoding,
        "content": content,
        "size": size if size is not None else len(content),
    }


def test_read_text_file_ok():
    client = make_client(ok(contents_payload(b64("hello\nworld"), size=11)))
    result = client.read_text_file("o", "r", "README.md", ref="abc")
    assert isinstance(result, FileContent)
    assert result.text == "hello\nworld"
    assert result.size == 11
    client.close()


def test_read_skips_oversize():
    big = 2 * 1024 * 1024  # 2MB > 1MB 限制
    client = make_client(ok(contents_payload(b64("x"), size=big)))
    assert client.read_text_file("o", "r", "big.txt", ref="abc") is None
    client.close()


def test_read_skips_binary_extension():
    # 二进制扩展名在发请求前就被跳过
    def handler(request):
        raise AssertionError("不应对二进制文件发起请求")

    client = make_client(handler)
    assert client.read_text_file("o", "r", "logo.png", ref="abc") is None
    client.close()


def test_read_skips_nul_bytes():
    client = make_client(ok(contents_payload(b64("a\x00b"), size=3)))
    assert client.read_text_file("o", "r", "weird.txt", ref="abc") is None
    client.close()


def test_read_skips_non_base64():
    client = make_client(ok(contents_payload("", size=0, encoding="none")))
    assert client.read_text_file("o", "r", "submodule", ref="abc") is None
    client.close()


def test_read_missing_file_returns_none():
    client = make_client(lambda request: httpx.Response(404, json={}))
    assert client.read_text_file("o", "r", "gone.txt", ref="abc") is None
    client.close()


def test_binary_helpers():
    assert is_binary_path("a/b/logo.PNG") is True
    assert is_binary_path("main.py") is False
    assert is_binary_path("Makefile") is False
    assert looks_binary(b"abc\x00def") is True
    assert looks_binary(b"plain text") is False


# ---------------------------------------------------------------- Token 安全


def test_token_header_injected_and_never_in_errors():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(404, json={})

    # 虚构测试 Token
    client = GitHubClient(
        token="ghp_FAKE_TEST_TOKEN_000000",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(GitHubError) as ei:
        client.get_repo_info("o", "r")
    assert seen["auth"] == "Bearer ghp_FAKE_TEST_TOKEN_000000"  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert "ghp_FAKE_TEST_TOKEN_000000" not in str(ei.value)
    client.close()


def test_no_token_no_auth_header():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=REPO_PAYLOAD)

    client = make_client(handler)
    client.get_repo_info("o", "r")
    assert seen["auth"] is None
    client.close()
