"""扫描调度（阶段08）。同步 MVP：不引入 Redis/Celery。

流程：URL 校验 → 仓库元数据 → Commit SHA → Git Tree → 文件选择与读取
→ 四大检测模块 → 风险汇总与建议 → 评分 → 统一报告。
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from analyzers.completeness import DEPENDENCY_BASENAMES, analyze_completeness
from analyzers.path_check import analyze_paths
from analyzers.secret_check import analyze_secrets
from analyzers.windows_check import analyze_windows
from core.config import RULES_VERSION, settings
from core.github_client import (
    GitHubClient,
    GitHubError,
    InvalidRepoURL,
    is_binary_path,
    parse_repo_url,
)
from core.scorer import score_checks
from schemas.report import (
    Checks,
    CompletenessCheck,
    DimensionScore,
    PathCheck,
    RepoMeta,
    Risk,
    ScanError,
    ScanReport,
    ScanStats,
    SecretCheck,
    WindowsCheck,
)

# MVP 内存缓存：scan_id -> 报告，最多保留最近 100 份
_REPORT_CACHE: dict[str, ScanReport] = {}
_CACHE_LIMIT = 100

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_SEVERITY_LABEL = {"high": "高危", "medium": "中危", "low": "低危"}

# 值得内容扫描的文本扩展名（其余文本文件仍会读取，只是排序靠后）
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs", ".php",
    ".rb", ".sh", ".bat", ".cmd", ".ps1", ".vbs", ".yml", ".yaml",
    ".toml", ".json", ".md", ".txt", ".cfg", ".ini", ".xml", ".properties",
    ".gradle", ".cs", ".c", ".h", ".cpp", ".sql", ".html", ".css",
    ".vue", ".svelte", ".env",
}


def _cache_put(report: ScanReport) -> None:
    _REPORT_CACHE[report.scan_id] = report
    while len(_REPORT_CACHE) > _CACHE_LIMIT:
        oldest = next(iter(_REPORT_CACHE))
        del _REPORT_CACHE[oldest]


def get_cached_report(scan_id: str) -> ScanReport | None:
    return _REPORT_CACHE.get(scan_id)


def list_cached_reports() -> list[dict]:
    """最近检测记录摘要（按时间倒序）。"""
    items = []
    for r in _REPORT_CACHE.values():
        items.append({
            "scan_id": r.scan_id,
            "repo_url": r.repo_url,
            "full_name": r.repo.full_name if r.repo else r.repo_url,
            "total_score": r.total_score,
            "grade": r.grade,
            "status": r.status,
            "scanned_at": r.scanned_at.isoformat(),
        })
    items.sort(key=lambda x: x["scanned_at"], reverse=True)
    return items


def delete_cached_report(scan_id: str) -> bool:
    return _REPORT_CACHE.pop(scan_id, None) is not None


def _retry_after_rate_limit(exc: GitHubError, max_wait: int = 30) -> bool:
    """限流且重置时间很近（≤max_wait 秒）时，等待后允许重试一次。"""
    if exc.kind != "rate_limited" or not exc.reset_at:
        return False
    wait = exc.reset_at - time.time()
    if 0 < wait <= max_wait:
        time.sleep(wait + 1)
        return True
    return False


def _file_priority(entry) -> int:
    base = entry.path.rsplit("/", 1)[-1].lower()
    if "/" not in entry.path and base.startswith("readme"):
        return 0
    if base in DEPENDENCY_BASENAMES:
        return 1
    if base.startswith(".env"):
        return 2
    dot = base.rfind(".")
    ext = base[dot:] if dot != -1 else ""
    if ext in TEXT_EXTENSIONS:
        return 3
    return 4


def _select_files(entries: list, max_files: int) -> list:
    """blob + 非二进制 + 大小合规，按优先级排序后截断。"""
    candidates = [
        e for e in entries
        if e.type == "blob"
        and not is_binary_path(e.path)
        and (e.size is None or e.size <= settings.max_file_size)
    ]
    candidates.sort(key=lambda e: (_file_priority(e), e.path))
    return candidates[:max_files]


def run_scan(repo_url: str, client: GitHubClient | None = None) -> ScanReport:
    scan_id = uuid.uuid4().hex[:16]
    now = datetime.now(timezone.utc)
    errors: list[ScanError] = []

    def failed(stage: str, kind: str, message: str) -> ScanReport:
        return ScanReport(
            scan_id=scan_id, repo_url=repo_url, scanned_at=now,
            rules_version=RULES_VERSION, status="failed",
            errors=[ScanError(stage=stage, kind=kind, message=message)],
        )

    try:
        owner, repo = parse_repo_url(repo_url)
    except InvalidRepoURL as exc:
        return failed("url", "invalid_url", str(exc))

    own_client = client is None
    client = client or GitHubClient()
    try:
        # ---- 元数据 ----
        try:
            info = client.get_repo_info(owner, repo)
        except GitHubError as exc:
            if _retry_after_rate_limit(exc):
                try:
                    info = client.get_repo_info(owner, repo)
                except GitHubError as exc2:
                    return failed("repo_info", exc2.kind, exc2.message)
            else:
                return failed("repo_info", exc.kind, exc.message)

        # ---- Commit SHA（失败不致命，降级用分支名作 ref）----
        sha: str | None = None
        try:
            sha = client.get_latest_commit_sha(owner, repo, info.default_branch)
        except GitHubError as exc:
            errors.append(ScanError(stage="commit_sha", kind=exc.kind, message=exc.message))

        # ---- SHA 缓存复用（第十三部分 P1）：同仓库+同SHA+同规则版本 → 复用 ----
        if sha:
            for cached in _REPORT_CACHE.values():
                if (
                    cached.repo
                    and cached.repo.full_name == info.full_name
                    and cached.commit_sha == sha
                    and cached.rules_version == RULES_VERSION
                    and cached.status == "completed"
                ):
                    return cached.model_copy(update={"cache_hit": True})

        # ---- Git Tree（失败则无法扫描）----
        try:
            tree = client.get_tree(owner, repo, info.default_branch)
        except GitHubError as exc:
            if _retry_after_rate_limit(exc):
                try:
                    tree = client.get_tree(owner, repo, info.default_branch)
                except GitHubError as exc2:
                    return failed("tree", exc2.kind, exc2.message)
            else:
                return failed("tree", exc.kind, exc.message)

        # ---- 文件读取 ----
        selected = _select_files(tree.entries, settings.max_files)

        # ---- 配额兜底：预检剩余配额，不足时优先关键文件（README/依赖/.env）----
        quota_skipped = 0
        try:
            core = client.get_rate_limit()
            budget = max(0, int(core.get("remaining", 0)) - 1)
            if budget < len(selected):
                key = [e for e in selected if _file_priority(e) <= 2]
                rest = [e for e in selected if _file_priority(e) > 2]
                ordered = key + rest
                quota_skipped = len(ordered) - budget
                selected = ordered[:budget]
                errors.append(ScanError(
                    stage="quota", kind="quota_low",
                    message=f"GitHub 配额不足（剩余 {core.get('remaining')} 次），已优先扫描关键文件，其余 {quota_skipped} 个跳过",
                ))
        except GitHubError:
            pass  # 配额查询失败不阻塞扫描

        ref = sha or info.default_branch
        files: dict[str, str] = {}
        read_errors = 0
        for entry in selected:
            try:
                content = client.read_text_file(owner, repo, entry.path, ref=ref)
            except GitHubError as exc:
                errors.append(ScanError(
                    stage="file_read", kind=exc.kind,
                    message=f"{entry.path}: {exc.message}",
                ))
                read_errors += 1
                if exc.kind == "rate_limited":
                    break  # 限流兜底：停止后续读取，避免无谓消耗
                continue
            if content is not None:
                files[entry.path] = content.text

        # ---- 四大检测 ----
        paths = [e.path for e in tree.entries if e.type == "blob"]
        comp = analyze_completeness(paths, files, language=info.language)
        win = analyze_windows(paths, files)
        path_res = analyze_paths(files)
        sec_res = analyze_secrets(files, paths=paths)

        # ---- 风险汇总 ----
        all_issues = comp.issues + win.issues + path_res.issues + sec_res.issues
        all_issues.sort(key=lambda i: (_SEVERITY_ORDER[i["severity"]], i["rule"], i.get("file") or ""))
        risks = [Risk(**i) for i in all_issues]

        # ---- 规则式整改建议（按等级去重，AI 增强在阶段11）----
        seen_rules: set[str] = set()
        recommendations: list[str] = []
        for issue in all_issues:
            if issue["rule"] in seen_rules:
                continue
            seen_rules.add(issue["rule"])
            label = _SEVERITY_LABEL[issue["severity"]]
            recommendations.append(
                f"[{label}] {issue['message']}。建议：{issue['suggestion']}"
            )
            if len(recommendations) >= 10:
                break
        if not recommendations:
            recommendations.append("未发现明显风险，请保持当前仓库规范。")

        # ---- 评分与状态 ----
        partial = tree.truncated or read_errors > 0 or sha is None or quota_skipped > 0
        status = "partial" if partial else "completed"
        score = score_checks(comp, win, path_res, sec_res, partial=partial)

        total_blobs = len(paths)
        report = ScanReport(
            scan_id=scan_id,
            repo_url=repo_url,
            repo=RepoMeta(
                owner=info.owner, repo=info.repo, name=info.name,
                full_name=info.full_name, description=info.description,
                language=info.language, default_branch=info.default_branch,
                html_url=info.html_url, updated_at=info.updated_at,
                pushed_at=info.pushed_at, size_kb=info.size_kb,
            ),
            commit_sha=sha,
            scanned_at=now,
            rules_version=RULES_VERSION,
            status=status,
            total_score=score.total,
            grade=score.grade,
            dimensions=[DimensionScore(**d) for d in score.dimensions],
            checks=Checks(
                completeness=CompletenessCheck(
                    readme_status=comp.readme_status,
                    readme_path=comp.readme_path,
                    readme_sections=comp.readme_sections,
                    dependency_status=comp.dependency_status,
                    dependency_files=comp.dependency_files,
                    startup_status=comp.startup_status,
                    startup_evidence=comp.startup_evidence,
                    notes=comp.notes,
                ),
                windows=WindowsCheck(
                    has_windows_scripts=win.has_windows_scripts,
                    count=win.count, scripts=win.scripts, notes=win.notes,
                ),
                path=PathCheck(
                    hit_count=path_res.hit_count,
                    files_scanned=path_res.files_scanned,
                    notes=path_res.notes,
                ),
                secret=SecretCheck(
                    suspected_count=sec_res.suspected_count,
                    high_count=sec_res.high_count,
                    env_example_files=sec_res.env_example_files,
                    notes=sec_res.notes,
                ),
            ),
            risks=risks,
            recommendations=recommendations,
            errors=errors,
            stats=ScanStats(
                files_in_tree=total_blobs,
                files_read=len(files),
                files_skipped=total_blobs - len(files),
                tree_truncated=tree.truncated,
            ),
            critical_key_warning=score.critical_key_warning,
        )
        _cache_put(report)
        return report
    finally:
        if own_client:
            client.close()
