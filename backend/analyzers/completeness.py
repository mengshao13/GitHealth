"""项目完整度检测（阶段05）。

输入：Git Tree 的文件路径列表 + 已读取的关键文件文本。
纯静态规则：不联网、不执行任何代码。

判定原则（说明书第七部分）：
- 按项目类型/语言判断，缺单个文件不直接认定"不能运行"。
- 无法判断时使用 unknown（例如库类项目没有启动入口属正常）。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

# 状态常量
GOOD = "good"
PARTIAL = "partial"
MISSING = "missing"
PRESENT = "present"
UNKNOWN = "unknown"

# 依赖清单（说明书列表 + setup.py/setup.cfg/Gemfile 扩展，见 docs/detection_rules.md）
DEPENDENCY_BASENAMES = {
    "requirements.txt", "pyproject.toml", "pipfile", "package.json",
    "pom.xml", "go.mod", "cargo.toml", "composer.json",
    "setup.py", "setup.cfg", "gemfile",
}

# 有包管理生态的语言：缺依赖清单才判 missing；其余语言判 unknown
MANAGED_LANGS = {
    "python", "javascript", "typescript", "java", "go", "rust",
    "php", "kotlin", "scala", "ruby",
}

# Python 启动入口（说明书列表 + wsgi/asgi 扩展）
PY_ENTRY_BASENAMES = {"main.py", "app.py", "manage.py", "server.py", "wsgi.py", "asgi.py"}

# README 四要素之安装/启动/使用（中英文特征）
_SECTION_PATTERNS = {
    "install": re.compile(
        r"(安装|install(?:ation)?|getting\s+started|快速开始|快速上手|"
        r"pip\s+install|npm\s+(?:install|i|ci)\b|yarn\s+add|poetry\s+install)",
        re.I,
    ),
    "run": re.compile(
        r"(启动|运行|run\b|running\b|quick\s*start|uvicorn|npm\s+run|"
        r"yarn\s+(?:start|dev)|docker\s+compose\s+up|python\s+\S+\.py|go\s+run|cargo\s+run)",
        re.I,
    ),
    "usage": re.compile(
        r"(使用|用法|示例|例子|usage\b|examples?\b|how\s+to\s+use)", re.I
    ),
}


@dataclass
class CompletenessResult:
    readme_status: str = UNKNOWN          # good / partial / missing / unknown
    readme_path: str | None = None
    readme_sections: dict[str, bool] = field(default_factory=dict)
    dependency_status: str = UNKNOWN      # present / missing / unknown
    dependency_files: list[str] = field(default_factory=list)
    startup_status: str = UNKNOWN         # present / unknown
    startup_evidence: list[str] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _issue(severity: str, rule: str, message: str, suggestion: str,
           file: str | None = None) -> dict:
    return {
        "severity": severity,       # high / medium / low
        "category": "completeness",
        "rule": rule,
        "file": file,
        "line": None,
        "message": message,
        "suggestion": suggestion,
    }


def _find_readme(paths: list[str]) -> str | None:
    """根目录 README（大小写不敏感），优先 .md。"""
    candidates = [
        p for p in paths
        if "/" not in p and p.lower().startswith("readme")
    ]
    if not candidates:
        return None
    priority = ["readme.md", "readme.rst", "readme.txt", "readme"]
    for name in priority:
        for p in candidates:
            if p.lower() == name:
                return p
    return sorted(candidates)[0]


def _readme_sections(text: str) -> dict[str, bool]:
    intro = bool(re.search(r"^#{1,6}\s+\S", text, re.M)) or len(text.strip()) >= 30
    return {
        "intro": intro,
        "install": bool(_SECTION_PATTERNS["install"].search(text)),
        "run": bool(_SECTION_PATTERNS["run"].search(text)),
        "usage": bool(_SECTION_PATTERNS["usage"].search(text)),
    }


def analyze_completeness(
    paths: list[str],
    files: dict[str, str],
    language: str | None = None,
) -> CompletenessResult:
    """检测 README / 依赖清单 / 启动配置。

    paths: 仓库全部文件路径（Git Tree blob）
    files: 已读取文本 {path: text}（至少应包含 README 与 package.json）
    language: 仓库主要语言（GitHub 元数据）
    """
    result = CompletenessResult()
    lang = (language or "").lower()

    # ---- README ----
    readme = _find_readme(paths)
    result.readme_path = readme
    if readme is None:
        result.readme_status = MISSING
        result.issues.append(_issue(
            "medium", "COMP-001",
            "仓库根目录缺少 README",
            "添加 README.md，包含项目介绍、安装说明、启动说明和使用说明",
        ))
    else:
        text = files.get(readme)
        if text is None:
            result.readme_status = UNKNOWN
            result.notes.append("README 存在但内容未读取，仅检测存在性")
        else:
            sections = _readme_sections(text)
            result.readme_sections = sections
            missing_sections = [k for k, v in sections.items() if not v]
            if not missing_sections:
                result.readme_status = GOOD
            else:
                result.readme_status = PARTIAL
                label = {"intro": "项目介绍", "install": "安装说明",
                         "run": "启动说明", "usage": "使用说明"}
                result.issues.append(_issue(
                    "low", "COMP-002",
                    "README 缺少要素：" + "、".join(label[k] for k in missing_sections),
                    "在 README 中补充上述要素，方便他人接入",
                    file=readme,
                ))

    # ---- 依赖清单 ----
    deps = [p for p in paths if p.rsplit("/", 1)[-1].lower() in DEPENDENCY_BASENAMES]
    result.dependency_files = sorted(deps)
    if deps:
        result.dependency_status = PRESENT
    elif lang in MANAGED_LANGS:
        result.dependency_status = MISSING
        result.issues.append(_issue(
            "medium", "COMP-003",
            f"主要语言为 {language}，但未找到依赖清单（如 requirements.txt / package.json）",
            "添加依赖清单，声明项目所需第三方包及版本",
        ))
    else:
        result.dependency_status = UNKNOWN
        result.notes.append("未找到依赖清单；当前语言/项目类型无法确定是否必需")

    # ---- 启动配置 ----
    evidence: list[str] = []
    for p in paths:
        base = p.rsplit("/", 1)[-1].lower()
        if base in PY_ENTRY_BASENAMES:
            evidence.append(f"Python 入口 {p}")
        elif base.startswith("dockerfile"):
            evidence.append(f"容器构建 {p}")
        elif base in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
            evidence.append(f"容器编排 {p}")
        elif base == "package.json":
            text = files.get(p)
            if text:
                try:
                    scripts = json.loads(text).get("scripts")
                    if isinstance(scripts, dict) and scripts:
                        names = ", ".join(list(scripts)[:5])
                        evidence.append(f"{p} scripts（{names}）")
                except (json.JSONDecodeError, AttributeError):
                    result.notes.append(f"{p} 解析失败，未计入启动证据")
    result.startup_evidence = evidence
    if evidence:
        result.startup_status = PRESENT
    else:
        result.startup_status = UNKNOWN
        if paths:
            result.issues.append(_issue(
                "low", "COMP-005",
                "未识别到明确的启动配置（可能是库项目，无法断定不能运行）",
                "若为应用，请补充入口文件、scripts 或 Dockerfile，并在 README 写明启动方式",
            ))
        result.notes.append("启动配置无法判断，按 unknown 处理")

    return result
