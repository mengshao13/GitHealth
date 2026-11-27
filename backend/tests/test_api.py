"""API + 扫描调度离线测试（假 GitHubClient，不联网、不消耗配额）。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import services.scan_service as scan_service
from core.github_client import FileContent, GitHubError, RepoInfo, TreeEntry, TreeResult
from main import app

# 虚构测试密钥：分段拼接，避免完整字面量触发工具链脱敏
FAKE_API = "sk_" + "live_" + "51H8fakeKEYvalue123456"

GOOD_README = (
    "# Demo\n\nA demo.\n\n"
    "## 安装\n\npip install -r requirements.txt\n\n"
    "## 启动\n\npython main.py\n\n"
    "## 使用示例\n\n见 docs。\n"
)

INFO = RepoInfo(
    owner="octocat", repo="demo", name="demo", full_name="octocat/demo",
    description="虚构测试仓库", language="Python", default_branch="main",
    html_url="https://github.com/octocat/demo",
    updated_at=None, pushed_at=None, size_kb=10,
)
SHA = "a" * 40
URL = "https://github.com/octocat/demo"


class FakeClient:
    def __init__(self, files=None, paths=None, fail_stage=None,
                 fail_kind="not_found", truncated=False, read_fail_paths=(), sha=None):
        self.files = files if files is not None else {"README.md": GOOD_README}
        self.paths = paths if paths is not None else ["README.md", "requirements.txt", "main.py"]
        self.fail_stage = fail_stage
        self.fail_kind = fail_kind
        self.truncated = truncated
        self.read_fail_paths = set(read_fail_paths)
        self.sha = sha or SHA

    def _maybe_fail(self, stage):
        if self.fail_stage == stage:
            raise GitHubError(self.fail_kind, "测试错误")

    def get_rate_limit(self):
        return {"limit": 60, "remaining": 1000, "reset": 0}

    def get_repo_info(self, owner, repo):
        self._maybe_fail("repo_info")
        return INFO

    def get_latest_commit_sha(self, owner, repo, branch):
        self._maybe_fail("sha")
        return self.sha

    def get_tree(self, owner, repo, branch):
        self._maybe_fail("tree")
        entries = [TreeEntry(path=p, type="blob", size=10, sha="x") for p in self.paths]
        return TreeResult(entries=entries, truncated=self.truncated)

    def read_text_file(self, owner, repo, path, ref):
        if path in self.read_fail_paths:
            raise GitHubError("server_error", "读取失败")
        text = self.files.get(path)
        if text is None:
            return None
        return FileContent(path=path, text=text, size=len(text))

    def close(self):
        pass


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def install(monkeypatch):
    def _install(fake):
        monkeypatch.setattr(scan_service, "GitHubClient", lambda: fake)
    return _install


@pytest.fixture(autouse=True)
def _clear_cache():
    # SHA 缓存启用后，每个用例前后清空缓存，保证隔离
    scan_service._REPORT_CACHE.clear()
    yield
    scan_service._REPORT_CACHE.clear()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_scan_completed(client, install):
    install(FakeClient())
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert data["total_score"] == 100.0
    assert data["grade"] == "接入就绪"
    assert data["commit_sha"] == SHA
    assert data["repo"]["full_name"] == "octocat/demo"
    assert data["risks"] == []
    assert data["checks"]["completeness"]["readme_status"] == "good"
    assert len(data["dimensions"]) == 5
    assert data["critical_key_warning"] is False
    assert data["scan_id"]


def test_invalid_url_422(client, install):
    install(FakeClient())
    r = client.post("/api/scan", json={"repo_url": "https://gitlab.com/o/r"})
    assert r.status_code == 422


def test_not_found_404(client, install):
    install(FakeClient(fail_stage="repo_info", fail_kind="not_found"))
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 404


def test_rate_limited_429(client, install):
    install(FakeClient(fail_stage="repo_info", fail_kind="rate_limited"))
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 429


def test_server_error_502(client, install):
    install(FakeClient(fail_stage="tree", fail_kind="server_error"))
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 502


def test_partial_on_read_error(client, install):
    install(FakeClient(read_fail_paths=["main.py"]))
    r = client.post("/api/scan", json={"repo_url": URL})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "partial"
    assert data["errors"]
    assert data["total_score"] is not None
    assert any("仅供参考" in d["basis"] for d in data["dimensions"])


def test_partial_on_truncated_tree(client, install):
    install(FakeClient(truncated=True))
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "partial"
    assert data["stats"]["tree_truncated"] is True


def test_sha_failure_degrades_partial(client, install):
    install(FakeClient(fail_stage="sha", fail_kind="timeout"))
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    assert data["status"] == "partial"
    assert data["commit_sha"] is None


def test_high_secret_warning_and_cap(client, install):
    files = {"README.md": GOOD_README, "leak.py": f'api_key="{FAKE_API}"\n'}
    install(FakeClient(files=files, paths=["README.md", "requirements.txt", "main.py", "leak.py"]))
    r = client.post("/api/scan", json={"repo_url": URL})
    data = r.json()
    assert data["critical_key_warning"] is True
    assert data["grade"] == "需要整改"
    assert data["checks"]["secret"]["high_count"] >= 1
    # 脱敏断言：完整密钥不得出现在响应任何位置
    assert FAKE_API not in r.text


def test_get_scan_by_id(client, install):
    install(FakeClient())
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    sid = data["scan_id"]
    r2 = client.get(f"/api/scan/{sid}")
    assert r2.status_code == 200
    assert r2.json()["scan_id"] == sid
    assert client.get("/api/scan/nonexistent").status_code == 404


def test_report_required_fields(client, install):
    install(FakeClient())
    data = client.post("/api/scan", json={"repo_url": URL}).json()
    for key in [
        "scan_id", "repo_url", "repo", "commit_sha", "scanned_at",
        "rules_version", "status", "total_score", "grade", "dimensions",
        "checks", "risks", "recommendations", "errors", "stats",
        "critical_key_warning",
    ]:
        assert key in data


def test_sha_cache_reuse(client, install):
    install(FakeClient())
    r1 = client.post("/api/scan", json={"repo_url": URL}).json()
    assert r1["cache_hit"] is False
    r2 = client.post("/api/scan", json={"repo_url": URL}).json()
    assert r2["cache_hit"] is True
    assert r2["scan_id"] == r1["scan_id"]
    assert r2["total_score"] == r1["total_score"]
    assert r2["commit_sha"] == SHA


def test_sha_change_bypasses_cache(client, install):
    install(FakeClient())
    r1 = client.post("/api/scan", json={"repo_url": URL}).json()
    install(FakeClient(sha="b" * 40))
    r2 = client.post("/api/scan", json={"repo_url": URL}).json()
    assert r2["cache_hit"] is False
    assert r2["scan_id"] != r1["scan_id"]
    assert r2["commit_sha"] == "b" * 40


def test_scans_list_and_delete(client, install):
    install(FakeClient())
    d = client.post("/api/scan", json={"repo_url": URL}).json()
    items = client.get("/api/scans").json()["items"]
    assert any(i["scan_id"] == d["scan_id"] for i in items)
    assert items[0]["full_name"] == "octocat/demo"
    assert client.delete(f"/api/scan/{d['scan_id']}").status_code == 200
    assert client.get(f"/api/scan/{d['scan_id']}").status_code == 404
    assert client.delete("/api/scan/nope").status_code == 404
