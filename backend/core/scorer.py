"""加权评分算法（阶段08）。满分 100，逐项可解释。

维度与规则（同步记录于 docs/detection_rules.md）：
- 项目完整度(README) 20：20 × 四要素具备数/4；缺失=0；存在但未读取=8
- 依赖与启动配置 25：依赖 present=15 / unknown=8 / missing=0；启动 present=10 / unknown=4
- Windows 兼容性 15：基础15；每个 Windows 脚本 −3（最多 −9）；无跨平台证据再 −6
- 路径规范性 10：基础10；中危 −1/条、低危 −0.5/条，扣完为止
- 敏感信息安全 30：基础30；高危 −10/条、中危 −4/条，扣完为止

硬规则：
- 存在高危密钥 → critical_key_warning=True，且等级最高只能评"需要整改"。
- 扫描失败不打分（调用方负责）；部分扫描打分但标注"仅供参考"。
"""
from __future__ import annotations

from dataclasses import dataclass

from analyzers.completeness import CompletenessResult
from analyzers.path_check import PathCheckResult
from analyzers.secret_check import SecretCheckResult
from analyzers.windows_check import WindowsCheckResult

GRADES = [(90.0, "接入就绪"), (75.0, "基本就绪"), (60.0, "需要整改"), (0.0, "高风险")]


def grade_for(score: float) -> str:
    for threshold, label in GRADES:
        if score >= threshold:
            return label
    return "高风险"


@dataclass
class ScoreResult:
    total: float
    grade: str
    dimensions: list[dict]
    critical_key_warning: bool


def score_checks(
    comp: CompletenessResult,
    win: WindowsCheckResult,
    path: PathCheckResult,
    secret: SecretCheckResult,
    *,
    partial: bool = False,
) -> ScoreResult:
    dims: list[dict] = []

    def add(key: str, label: str, score: float, max_score: float, basis: str) -> None:
        if partial:
            basis += "（部分扫描，仅供参考）"
        dims.append({
            "key": key, "label": label,
            "score": round(score, 1), "max_score": max_score, "basis": basis,
        })

    # 1) 项目完整度（README）20
    if comp.readme_status == "missing":
        add("completeness", "项目完整度", 0.0, 20.0, "README 缺失")
    elif comp.readme_status == "unknown":
        add("completeness", "项目完整度", 8.0, 20.0, "README 存在但内容未读取")
    else:
        n = sum(1 for v in comp.readme_sections.values() if v)
        add("completeness", "项目完整度", 20.0 * n / 4, 20.0, f"README 四要素具备 {n}/4")

    # 2) 依赖与启动配置 25
    dep_points = {"present": 15.0, "unknown": 8.0, "missing": 0.0}[comp.dependency_status]
    startup_points = 10.0 if comp.startup_status == "present" else 4.0
    add(
        "deps_startup", "依赖与启动配置", dep_points + startup_points, 25.0,
        f"依赖清单 {comp.dependency_status}（{dep_points:g}/15）；"
        f"启动配置 {comp.startup_status}（{startup_points:g}/10）",
    )

    # 3) Windows 兼容性 15
    win_score = 15.0 - min(win.count * 3.0, 9.0)
    no_cross = any(i["rule"] == "WIN-002" for i in win.issues)
    if no_cross:
        win_score -= 6.0
    win_score = max(win_score, 0.0)
    add(
        "windows", "Windows 兼容性", win_score, 15.0,
        f"Windows 脚本 {win.count} 个"
        + ("；缺跨平台启动证据 −6" if no_cross else ""),
    )

    # 4) 路径规范性 10
    path_med = sum(1 for i in path.issues if i["severity"] == "medium")
    path_low = sum(1 for i in path.issues if i["severity"] == "low")
    path_score = max(10.0 - path_med * 1.0 - path_low * 0.5, 0.0)
    add(
        "path", "路径规范性", path_score, 10.0,
        f"硬编码路径命中：中危 {path_med} 条、低危 {path_low} 条",
    )

    # 5) 敏感信息安全 30
    sec_high = sum(1 for i in secret.issues if i["severity"] == "high")
    sec_med = sum(1 for i in secret.issues if i["severity"] == "medium")
    sec_score = max(30.0 - sec_high * 10.0 - sec_med * 4.0, 0.0)
    add(
        "secret", "敏感信息安全", sec_score, 30.0,
        f"疑似敏感信息：高危 {sec_high} 条、中危 {sec_med} 条",
    )

    total = round(sum(d["score"] for d in dims), 1)
    grade = grade_for(total)
    critical = sec_high > 0
    if critical and grade in ("接入就绪", "基本就绪"):
        grade = "需要整改"  # 高危密钥不被高分抵消

    return ScoreResult(
        total=total, grade=grade, dimensions=dims,
        critical_key_warning=critical,
    )
