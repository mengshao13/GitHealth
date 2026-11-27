"""硬编码绝对路径检测（阶段06）。

逐行正则检测 Windows / Linux / macOS 用户目录与系统目录绝对路径。
防误判：
- URL 中的路径（前缀为字母/数字/斜杠/点等）不报；
- os.path.join / pathlib 的正常拼接（无绝对路径字面量）天然不命中；
- /home/{user}、/home/$USER、%USERPROFILE% 等模板占位不报；
- lock 文件与压缩产物跳过；单文件命中数封顶。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_HITS_PER_FILE = 50

# 跳过的高噪声文件
SKIP_SUFFIXES = (".lock", ".min.js", ".min.css", ".map")
SKIP_BASENAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}

# 规则按优先级排列：专用规则在前，通用盘符规则在后（重叠命中去重）
_RULES = [
    (
        "PATH-001", "Windows 用户目录", "medium",
        re.compile(r"(?<![A-Za-z0-9_:/.\-])[A-Za-z]:\\{1,2}Users\\{1,2}[^\s\"'`,;)\]}<>|]*"),
    ),
    (
        "PATH-002", "Windows 系统目录", "low",
        re.compile(r"(?<![A-Za-z0-9_:/.\-])[A-Za-z]:\\{1,2}(?:Windows|Program Files(?: \(x86\))?|ProgramData)\\{1,2}[^\s\"'`,;)\]}<>|]*"),
    ),
    (
        "PATH-003", "其他盘符绝对路径", "medium",
        re.compile(r"(?<![A-Za-z0-9_:/.\-])[A-Za-z]:\\{1,2}[^\s\"'`,;)\]}<>|]+"),
    ),
    (
        "PATH-004", "Linux 用户目录", "medium",
        re.compile(r"(?<![A-Za-z0-9_/.])/home/[A-Za-z0-9_.\-]+[^\s\"'`,;)\]}<>|]*"),
    ),
    (
        "PATH-005", "macOS 用户目录", "medium",
        re.compile(r"(?<![A-Za-z0-9_/.])/Users/[A-Za-z0-9_.\-]+[^\s\"'`,;)\]}<>|]*"),
    ),
    (
        "PATH-006", "root 用户目录", "low",
        re.compile(r"(?<![A-Za-z0-9_/.])/root(?:/[^\s\"'`,;)\]}<>|]*)?"),  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    ),
]

_SUGGESTION = (
    "改用相对路径、pathlib.Path(__file__) 或环境变量"
    "（如 Path.home() / os.environ['USERPROFILE']）拼接，避免硬编码绝对路径"
)


@dataclass
class PathCheckResult:
    hit_count: int = 0
    files_scanned: int = 0
    issues: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _is_template(text: str) -> bool:
    """含占位符的路径视为模板而非硬编码。"""
    return any(c in text for c in "{$%<")


def _skipped_file(path: str) -> bool:
    base = path.rsplit("/", 1)[-1].lower()
    return base in SKIP_BASENAMES or base.endswith(SKIP_SUFFIXES)


def analyze_paths(files: dict[str, str]) -> PathCheckResult:
    """files: {path: 已读取文本}。返回命中清单（含文件/行号/规则/等级/建议）。"""
    result = PathCheckResult()
    for path, text in files.items():
        if _skipped_file(path):
            continue
        result.files_scanned += 1
        hits_in_file = 0
        for lineno, line in enumerate(text.splitlines(), 1):
            # 行内豁免标注（审计可见）：仅跳过被显式标注的行，其余照常检测
            if "githealth:allow" in line.lower():
                continue
            accepted_spans: list[tuple[int, int]] = []
            for rule_id, rule_name, severity, pattern in _RULES:
                for m in pattern.finditer(line):
                    span = m.span()
                    # 与更高优先级规则重叠的命中跳过（同一处只报一条）
                    if any(span[0] < e and s < span[1] for s, e in accepted_spans):
                        continue
                    snippet = m.group(0)
                    if _is_template(snippet):
                        continue
                    accepted_spans.append(span)
                    hits_in_file += 1
                    result.issues.append({
                        "severity": severity,
                        "category": "path",
                        "rule": rule_id,
                        "file": path,
                        "line": lineno,
                        "message": f"硬编码{rule_name}：{snippet[:120]}",
                        "suggestion": _SUGGESTION,
                        "match": snippet[:120],
                    })
                    if hits_in_file >= MAX_HITS_PER_FILE:
                        result.notes.append(f"{path} 命中数超过 {MAX_HITS_PER_FILE}，已截断")
                        break
                if hits_in_file >= MAX_HITS_PER_FILE:
                    break
            if hits_in_file >= MAX_HITS_PER_FILE:
                break
    result.hit_count = len(result.issues)
    return result
