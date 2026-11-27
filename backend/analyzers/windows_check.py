"""Windows 专用脚本检测（阶段06）。

原则（说明书第七部分）：存在 Windows 脚本 ≠ 项目不兼容。
仅当同时缺少跨平台启动证据时，才额外给出一条中危兼容性提醒。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

WINDOWS_SCRIPT_EXTS = {".bat", ".cmd", ".ps1", ".vbs"}
SCRIPT_TYPE_LABEL = {
    ".bat": "Batch 脚本",
    ".cmd": "CMD 脚本",
    ".ps1": "PowerShell 脚本",
    ".vbs": "VBScript 脚本",
}

PY_ENTRY_BASENAMES = {"main.py", "app.py", "manage.py", "server.py", "wsgi.py", "asgi.py"}


@dataclass
class WindowsCheckResult:
    has_windows_scripts: bool = False
    count: int = 0
    scripts: list[dict] = field(default_factory=list)   # {path, ext, type}
    issues: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _issue(severity: str, rule: str, message: str, suggestion: str,
           file: str | None = None) -> dict:
    return {
        "severity": severity,
        "category": "windows",
        "rule": rule,
        "file": file,
        "line": None,
        "message": message,
        "suggestion": suggestion,
    }


def _cross_platform_evidence(paths: list[str], files: dict[str, str]) -> list[str]:
    """跨平台启动证据：.sh / Makefile / Docker / Python 入口 / package.json。"""
    evidence: list[str] = []
    for p in paths:
        base = p.rsplit("/", 1)[-1].lower()
        if base.endswith(".sh"):
            evidence.append(f"Shell 脚本 {p}")
        elif base == "makefile":
            evidence.append(f"Makefile {p}")
        elif base.startswith("dockerfile") or base in {
            "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"
        }:
            evidence.append(f"容器配置 {p}")
        elif base in PY_ENTRY_BASENAMES:
            evidence.append(f"Python 入口 {p}")
        elif base == "package.json":
            text = files.get(p)
            if text:
                try:
                    scripts = json.loads(text).get("scripts")
                    if isinstance(scripts, dict) and scripts:
                        evidence.append(f"{p} scripts")
                        continue
                except (json.JSONDecodeError, AttributeError):
                    pass
            # 无内容或无 scripts 时，package.json 本身也算弱证据（避免误报）
            evidence.append(f"Node 项目 {p}")
    return evidence


def analyze_windows(paths: list[str], files: dict[str, str] | None = None) -> WindowsCheckResult:
    files = files or {}
    result = WindowsCheckResult()

    for p in paths:
        base = p.rsplit("/", 1)[-1].lower()
        dot = base.rfind(".")
        if dot == -1:
            continue
        ext = base[dot:]
        if ext in WINDOWS_SCRIPT_EXTS:
            result.scripts.append({"path": p, "ext": ext, "type": SCRIPT_TYPE_LABEL[ext]})

    result.count = len(result.scripts)
    result.has_windows_scripts = result.count > 0

    for s in result.scripts:
        result.issues.append(_issue(
            "low", "WIN-001",
            f"Windows 专用{s['type']}：{s['path']}",
            "如需跨平台运行，请提供等效的 .sh / Python / npm scripts；仅存在该文件不代表项目不兼容",
            file=s["path"],
        ))

    if result.scripts:
        evidence = _cross_platform_evidence(paths, files)
        if evidence:
            result.notes.append("已存在跨平台启动证据，Windows 脚本仅作低危兼容性提醒")
        else:
            result.issues.append(_issue(
                "medium", "WIN-002",
                "发现 Windows 专用脚本，且未找到跨平台启动证据，启动流程可能依赖 Windows",
                "补充跨平台启动方式（Python 入口 / npm scripts / Dockerfile / .sh），或在 README 明确平台要求",
            ))
    return result
