"""GitHub REST API 数据获取客户端（阶段04）。

安全约定（说明书第八部分）：
- 仅允许 https://github.com 仓库 URL，拒绝其他主机/协议/端口/内嵌凭据，防 SSRF。
- Token 只从环境变量读取（core/config.py），绝不写入日志、前端或报告。
- 不执行仓库中的任何代码，不安装依赖，不运行脚本。
- 文件内容走 contents API（base64），不依赖 raw.githubusercontent.com。
- 不跟随重定向，避免被引导到非授权主机。
"""
from __future__ import annotations

import base64
import re
from datetime import datetime
from dataclasses import dataclass
from urllib.parse import quote, urlparse

import httpx

from core.config import settings

# ---------------------------------------------------------------- URL 校验

_REPO_PATH_RE = re.compile(
    r"^/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


class InvalidRepoURL(ValueError):
    """仓库 URL 不合法，message 为可直接展示给用户的中文原因。"""


def parse_repo_url(url: str) -> tuple[str, str]:
    """解析 https://github.com/owner/repo，返回 (owner, repo)。

    拒绝：非 https、非 github.com 主机（含伪装子域）、非标准端口、
    内嵌凭据、子路径（/tree/... 等）、格式不完整。
    """
    if not isinstance(url, str) or not url.strip():
        raise InvalidRepoURL("仓库地址不能为空")
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise InvalidRepoURL("仅支持 https:// 开头的仓库地址")
    if parsed.hostname not in ("github.com", "www.github.com"):
        raise InvalidRepoURL("仅支持 github.com 的仓库地址")
    if parsed.port not in (None, 443):
        raise InvalidRepoURL("不允许使用非标准端口")
    if parsed.username or parsed.password:
        raise InvalidRepoURL("地址中不允许包含账号凭据")
    match = _REPO_PATH_RE.match(parsed.path)
    if not match:
        raise InvalidRepoURL("地址格式应为 https://github.com/owner/repository")
    owner, repo = match.group("owner"), match.group("repo")
    if owner in (".", "..") or repo in (".", ".."):
        raise InvalidRepoURL("仓库路径不合法")
    return owner, repo


# ---------------------------------------------------------------- 错误分类


class GitHubError(Exception):
    """GitHub 数据获取失败。

    kind: not_found / rate_limited / forbidden / server_error /
          timeout / network / unknown
    """

    def __init__(self, kind: str, message: str, reset_at: int | None = None):
        self.kind = kind
        self.message = message
        self.reset_at = reset_at  # 限流配额重置时间（epoch 秒）
        super().__init__(message)


# ---------------------------------------------------------------- 数据结构


@dataclass(frozen=True)
class RepoInfo:
    owner: str
    repo: str
    name: str
    full_name: str
    description: str | None
    language: str | None
    default_branch: str
    html_url: str
    updated_at: str | None
    pushed_at: str | None
    size_kb: int


@dataclass(frozen=True)
class TreeEntry:
    path: str
    type: str  # blob=文件 / tree=目录
    size: int | None
    sha: str


@dataclass(frozen=True)
class TreeResult:
    entries: list[TreeEntry]
    truncated: bool  # True 表示仓库过大，文件列表不完整 → 部分扫描


@dataclass(frozen=True)
class FileContent:
    path: str
    text: str
    size: int


# ---------------------------------------------------------------- 二进制过滤

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tiff",
    ".pdf", ".zip", ".gz", ".tar", ".rar", ".7z", ".exe", ".dll", ".so",
    ".dylib", ".bin", ".dat", ".pyc", ".pyo", ".class", ".jar", ".war",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".avi",
    ".mov", ".mkv", ".wasm", ".sqlite", ".db",
}


def is_binary_path(path: str) -> bool:
    """按扩展名预判二进制文件（跳过读取）。"""
    dot = path.rfind(".")
    if dot == -1:
        return False
    return path[dot:].lower() in BINARY_EXTENSIONS


def looks_binary(data: bytes) -> bool:
    """内容级兜底：前 8KB 出现 NUL 字节视为二进制。"""
    return b"\x00" in data[:8192]


# ---------------------------------------------------------------- 客户端


class GitHubClient:
    """只读 GitHub REST 客户端。所有请求均带超时与错误分类。"""

    def __init__(
        self,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "GitHealth/0.1",
        }
        tok = token if token is not None else settings.github_token
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        self._client = httpx.Client(
            base_url=settings.github_api_base,
            timeout=settings.request_timeout,
            headers=headers,
            transport=transport,
            follow_redirects=False,
            trust_env=settings.github_trust_env,
        )

    # -- 底层请求 ----------------------------------------------------------

    def _get(
        self,
        path: str,
        params: dict | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        try:
            resp = self._client.get(path, params=params, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise GitHubError("timeout", "GitHub API 请求超时，请稍后重试") from exc
        except httpx.HTTPError as exc:
            raise GitHubError("network", "无法连接 GitHub API，请检查网络后重试") from exc

        if resp.status_code == 404:
            raise GitHubError("not_found", "仓库不存在或不是公开仓库（404）")
        if resp.status_code in (403, 429):
            if resp.status_code == 429 or resp.headers.get("X-RateLimit-Remaining") == "0":
                reset_at = None
                try:
                    reset_at = int(resp.headers.get("X-RateLimit-Reset", ""))
                except (ValueError, TypeError):
                    pass
                if reset_at:
                    when = datetime.fromtimestamp(reset_at).strftime("%H:%M")
                    msg = f"GitHub API 限流，配额将于 {when} 重置；配置 GITHUB_TOKEN 可提升至 5000 次/小时"
                else:
                    msg = "GitHub API 限流，请稍后重试；配置 GITHUB_TOKEN 可提升配额"
                raise GitHubError("rate_limited", msg, reset_at=reset_at)
            raise GitHubError("forbidden", "GitHub API 拒绝访问（403）")
        if resp.status_code >= 500:
            raise GitHubError("server_error", f"GitHub 服务端错误（{resp.status_code}），请稍后重试")
        if resp.status_code != 200:
            raise GitHubError("unknown", f"GitHub API 返回异常状态（{resp.status_code}）")
        return resp

    def get_rate_limit(self) -> dict:
        """查询核心配额（/rate_limit 端点不消耗核心配额）。"""
        return self._get("/rate_limit").json()["resources"]["core"]

    # -- 业务接口 ----------------------------------------------------------

    def get_repo_info(self, owner: str, repo: str) -> RepoInfo:
        data = self._get(f"/repos/{quote(owner)}/{quote(repo)}").json()
        return RepoInfo(
            owner=owner,
            repo=repo,
            name=data.get("name", repo),
            full_name=data.get("full_name", f"{owner}/{repo}"),
            description=data.get("description"),
            language=data.get("language"),
            default_branch=data.get("default_branch", "main"),
            html_url=data.get("html_url", f"https://github.com/{owner}/{repo}"),
            updated_at=data.get("updated_at"),
            pushed_at=data.get("pushed_at"),
            size_kb=data.get("size", 0),
        )

    def get_latest_commit_sha(self, owner: str, repo: str, branch: str) -> str:
        data = self._get(
            f"/repos/{quote(owner)}/{quote(repo)}/commits/{quote(branch, safe='/')}",
            params={"per_page": 1},
        ).json()
        # /commits/{ref} 真实返回单个提交对象(dict)；/commits 列表端点返回数组。兼容两者。
        if isinstance(data, dict):
            if data.get("sha"):
                return data["sha"]
            raise GitHubError("unknown", "无法解析提交信息")
        if isinstance(data, list) and data:
            return data[0]["sha"]
        raise GitHubError("not_found", "该分支没有任何提交")

    def get_tree(self, owner: str, repo: str, branch: str) -> TreeResult:
        data = self._get(
            f"/repos/{quote(owner)}/{quote(repo)}/git/trees/{quote(branch, safe='/')}",
            params={"recursive": "1"},
        ).json()
        entries = [
            TreeEntry(
                path=item["path"],
                type=item.get("type", "blob"),
                size=item.get("size"),
                sha=item.get("sha", ""),
            )
            for item in data.get("tree", [])
        ]
        return TreeResult(entries=entries, truncated=bool(data.get("truncated", False)))

    def read_text_file(
        self, owner: str, repo: str, path: str, ref: str
    ) -> FileContent | None:
        """读取单个文本文件。返回 None 表示被安全跳过：

        超过单文件大小限制 / 二进制 / 非 base64 编码（如子模块）/ 文件不存在。
        使用独立的文件读取超时。
        """
        if is_binary_path(path):
            return None
        try:
            resp = self._get(
                f"/repos/{quote(owner)}/{quote(repo)}/contents/{quote(path, safe='/')}",
                params={"ref": ref},
                timeout=settings.file_read_timeout,
            )
        except GitHubError as exc:
            if exc.kind == "not_found":
                return None
            raise
        data = resp.json()
        if not isinstance(data, dict):
            return None  # 目录等异常形态
        size = int(data.get("size", 0))
        if size > settings.max_file_size:
            return None
        if data.get("encoding") != "base64" or not data.get("content"):
            return None
        try:
            raw = base64.b64decode(data["content"])
        except (ValueError, TypeError):
            return None
        if looks_binary(raw):
            return None
        return FileContent(path=path, text=raw.decode("utf-8", errors="replace"), size=size)

    # -- 生命周期 ----------------------------------------------------------

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()
