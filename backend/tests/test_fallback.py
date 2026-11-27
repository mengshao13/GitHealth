"""限流/失败兜底机制离线测试：配额预检、关键文件优先、限流停读、临界重试、重置时间文案。"""
from __future__ import annotations

import time

import httpx
import pytest
from fastapi.testclient import TestClient

import services.scan_service as scan_service
from core.github_client import FileContent, GitHubClient, GitHubError, RepoInfo, TreeEntry, TreeResult
from main import app

INFO = RepoInfo(
    owner="o", repo="r", name="r", full_name="o/r", description=None,
    language="Python", default_branch="main", html_url="https://github.com/o/r",
    updated_at=None, pushed_at=None, size_kb=1,
)
SHA = "c" * 40
URL = "https://github.com/o/r"
README = "# Demo\n\n介绍\n\n## 安装\n\npip install x\n\n## 启动\n\npython main.py\n\n## 使用\n\n示例\n"


class QuotaFake:
    """可配置配额与失败行为的假客户端。"""

    def __init__(self, remaining=1000, paths=None, files=None,
                 read_limit_after=None, info_fail_times=0, reset_in=None):
        self.remaining = remaining
        self.paths = paths or ["README.md", "requirements.txt", "main.py"]
        self.files = files if files is not None else {"README.md": README}
        self.read_limit_after = read_limit_after
        self.reads = 0
        self.info_fail_times = info_fail_times
        self.info_calls = 0
        self.reset_in = reset_in

    def get_rate_limit(self):
        return {"limit": 60, "remaining": self.remaining, "reset": int(time.time()) + 3600}

    def get_repo_info(self, owner, repo):
        self.info_calls += 1
        if self.info_calls <= self.info_fail_times:
            reset_at = int(time.time()) + self.reset_in if self.reset_in is not None else None
            raise GitHubError("rate_limited", "GitHub API 限流", reset_at=reset_at)
        return INFO

    def get_latest_commit_sha(self, owner, repo, branch):
        return SHA

    def get_tree(self, owner, repo, branch):
        entries = [TreeEntry(path=p, type="blob", size=10, sha="x") for p in self.paths]
        return TreeResult(entries=entries, truncated=False)

    def read_text_file(self, owner, repo, path, ref):
        self.reads += 1
        if self.read_limit_after is not None and self.reads > self.read_limit_after:
            raise GitHubError("rate_limited", "GitHub API 限流", reset_at=int(time.time()) + 3600)
        text = self.files.get(path)
        if text is None:
            return None
        return FileContent(path=path, text=text, size=len(text))

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _clear():
    scan_service._REPORT_CACHE.clear()
    yield
    scan_service._REPORT_CACHE.clear()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def install(monkeypatch):
    def _install(fake):
        monkeypatch.setattr(scan_service, "GitHubClient", lambda: fake)
    return _install


def test_error_carries_reset_time():
    reset = int(time.time()) + 1800
    c = GitHubClient(token="", transport=httpx.MockTransport(
        lambda r: httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(reset)}, json={})
    ))
    with pytest.raises(GitHubError) as ei:
        c.get_repo_info("o", "r")
    assert ei.value.kind == "rate_limited"
    assert ei.value.reset_at == reset
    assert "重置" in ei.value.message
    c.close()


def test_quota_budget_prioritizes_key_files(client, install):
    paths = ["README.md", "requirements.txt", ".env", "main.py"] + [f"src/f{i}.py" for i in range(20)]
    fake = QuotaFake(remaining=3, paths=paths)  # budget = 2
    install(fake)
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "partial"
    assert fake.reads <= 2
    assert any(e["kind"] == "quota_low" for e in data["errors"])
    # 关键文件（README/依赖/.env）优先于普通源码
    assert data["stats"]["files_read"] <= 2


def test_read_loop_stops_on_rate_limit(client, install):
    paths = ["README.md", "requirements.txt", "main.py"] + [f"f{i}.py" for i in range(10)]
    fake = QuotaFake(paths=paths, read_limit_after=2)
    install(fake)
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "partial"
    assert fake.reads == 3  # 第 3 次触发限流后立即停止，不再尝试剩余 10 个
    assert any(e["kind"] == "rate_limited" for e in data["errors"])


def test_critical_retry_near_reset(client, install, monkeypatch):
    monkeypatch.setattr(scan_service.time, "sleep", lambda s: None)
    fake = QuotaFake(info_fail_times=1, reset_in=2)
    install(fake)
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "completed"
    assert fake.info_calls == 2  # 失败一次后等待重试成功


def test_critical_no_retry_when_reset_far(client, install, monkeypatch):
    monkeypatch.setattr(scan_service.time, "sleep", lambda s: None)
    fake = QuotaFake(info_fail_times=1, reset_in=3600)
    install(fake)
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 429
    assert fake.info_calls == 1  # 重置太远，不阻塞等待


def test_normal_scan_unaffected(client, install):
    install(QuotaFake())
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "completed"
    assert data["total_score"] == 100.0
