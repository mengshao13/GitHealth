"""统一扫描报告结构（阶段08，Pydantic v2）。

前端、JSON 导出、AI 建议均只依赖本结构。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Severity = Literal["high", "medium", "low"]
Category = Literal["completeness", "windows", "path", "secret"]
ScanStatus = Literal["completed", "partial", "failed"]


class Risk(BaseModel):
    severity: Severity
    category: Category
    rule: str
    file: str | None = None
    line: int | None = None
    message: str
    suggestion: str
    match: str | None = None


class RepoMeta(BaseModel):
    owner: str
    repo: str
    name: str
    full_name: str
    description: str | None = None
    language: str | None = None
    default_branch: str
    html_url: str
    updated_at: str | None = None
    pushed_at: str | None = None
    size_kb: int = 0


class DimensionScore(BaseModel):
    key: str
    label: str
    score: float
    max_score: float
    basis: str  # 评分依据（必须可解释）


class CompletenessCheck(BaseModel):
    readme_status: str
    readme_path: str | None = None
    readme_sections: dict[str, bool] = {}
    dependency_status: str
    dependency_files: list[str] = []
    startup_status: str
    startup_evidence: list[str] = []
    notes: list[str] = []


class WindowsCheck(BaseModel):
    has_windows_scripts: bool = False
    count: int = 0
    scripts: list[dict] = []
    notes: list[str] = []


class PathCheck(BaseModel):
    hit_count: int = 0
    files_scanned: int = 0
    notes: list[str] = []


class SecretCheck(BaseModel):
    suspected_count: int = 0
    high_count: int = 0
    env_example_files: list[str] = []
    notes: list[str] = []


class Checks(BaseModel):
    completeness: CompletenessCheck
    windows: WindowsCheck
    path: PathCheck
    secret: SecretCheck


class ScanError(BaseModel):
    stage: str
    kind: str
    message: str


class ScanStats(BaseModel):
    files_in_tree: int = 0
    files_read: int = 0
    files_skipped: int = 0
    tree_truncated: bool = False


class ScanReport(BaseModel):
    scan_id: str
    repo_url: str
    repo: RepoMeta | None = None
    commit_sha: str | None = None
    scanned_at: datetime
    rules_version: str
    status: ScanStatus
    total_score: float | None = None
    grade: str | None = None
    dimensions: list[DimensionScore] = []
    checks: Checks | None = None
    risks: list[Risk] = []
    recommendations: list[str] = []
    errors: list[ScanError] = []
    stats: ScanStats = ScanStats()
    # 高危密钥独立警告：不被高分抵消（等级封顶见 scorer）
    critical_key_warning: bool = False
    # SHA 缓存命中标记（第十三部分）：同仓库+同SHA+同规则版本复用历史报告
    cache_hit: bool = False


class AiAdviceItem(BaseModel):
    priority: int
    risk_ref: str | None = None  # 关联规则编号
    explanation: str             # 风险解释
    direction: str               # 代码修改方向
    verification: str            # 验证方法


class AiAdvice(BaseModel):
    source: Literal["model", "mock"]  # 必须明确区分真实模型与示例
    model: str | None = None
    scan_id: str
    items: list[AiAdviceItem] = []
    note: str = ""
    generated_at: datetime
