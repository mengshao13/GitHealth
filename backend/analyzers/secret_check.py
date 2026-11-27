"""敏感信息检测（阶段07）。

安全硬约束（说明书第七部分）：
- 不尝试验证密钥，不调用检测到的密钥。
- 不保存完整密钥，不在日志中输出完整密钥（本模块无任何日志输出）。
- 命中值一律脱敏（前4后2+星号），完整密钥绝不进入结果字段。
- .env.example / .env.sample / .env.template 不认定为泄露，仅记录。
- 占位符（your_xxx / ${VAR} / changeme 等）不报，降低误判。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_HITS_PER_FILE = 30

SKIP_SUFFIXES = (".lock", ".min.js", ".min.css", ".map")
SKIP_BASENAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}

# 占位符：精确词表（小写比较）
_PLACEHOLDER_EXACT = {
    "", "password", "passwd", "changeme", "secret", "test", "dummy",
    "example", "placeholder", "none", "null", "todo", "fixme", "xxx",
    "your_password", "your_api_key", "your_token",
}
# 占位符：原始子串特征
_PLACEHOLDER_SUBSTR = ("${", "{{", "<", ">", "****", "...", "%(")
# 占位符：大写比较的子串特征
_PLACEHOLDER_UPPER = ("YOUR_", "EXAMPLE", "XXXX", "PLACEHOLDER", "DUMMY")


def mask_secret(value: str) -> str:
    """脱敏：短值全遮，长值保留前4后2。"""
    if len(value) <= 8:
        return "****"
    return value[:4] + "*" * min(len(value) - 6, 12) + value[-2:]


def _is_placeholder(value: str) -> bool:
    v = value.strip()
    if v.lower() in _PLACEHOLDER_EXACT:
        return True
    if any(s in v for s in _PLACEHOLDER_SUBSTR):
        return True
    upper = v.upper()
    if any(s in upper for s in _PLACEHOLDER_UPPER):
        return True
    if len(set(v)) <= 2:  # 全同字符/两种字符的填充值
        return True
    return False


# value_group: None=匹配本身即标识（私钥头，非密钥材料）；0=整体脱敏；N=仅脱敏第N组
_RULES = [
    {
        "id": "SEC-001", "name": "疑似 AWS Access Key", "severity": "high",
        "pattern": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        "value_group": 0, "check_placeholder": False,
        "suggestion": "立即在 AWS IAM 禁用并轮换该密钥；从代码与历史中移除，改用环境变量或 IAM Role",
    },
    {
        "id": "SEC-002", "name": "私钥标识", "severity": "high",
        "pattern": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
        "value_group": None, "check_placeholder": False,
        "suggestion": "私钥不应进入仓库；立即移除并轮换密钥对，改用密钥管理服务",
    },
    {
        "id": "SEC-008", "name": "疑似 GitHub Token", "severity": "high",
        "pattern": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "value_group": 0, "check_placeholder": False,
        "suggestion": "立即在 GitHub 撤销该 Token；从代码与历史中移除，改用环境变量注入",
    },
    {
        "id": "SEC-006", "name": "数据库连接凭据", "severity": "high",
        "pattern": re.compile(
            r"\b(?:mysql|postgres(?:ql)?|mongodb(?:\+srv)?|redis|amqp|mssql)://"
            r"([^\s:@/'\"]+):([^\s@/'\"]+)@[^\s/'\"]+", re.I
        ),
        "value_group": 2, "check_placeholder": True,
        "suggestion": "移除连接串中的明文凭据并轮换数据库密码；改用环境变量或密钥管理",
    },
    {
        "id": "SEC-003", "name": "硬编码 API Key/Secret", "severity": "high",
        "pattern": re.compile(
            r"(?i)\b(?:api[_-]?key|apikey|secret[_-]?key|access[_-]?key|"
            r"auth[_-]?token|client[_-]?secret)\b\s*[:=]\s*['\"]([A-Za-z0-9_\-\.]{16,})['\"]"
        ),
        "value_group": 1, "check_placeholder": True,
        "suggestion": "将密钥移出代码，改用环境变量/密钥管理；若已泄露请立即轮换",
    },
    {
        "id": "SEC-004", "name": "Bearer Token", "severity": "high",
        "pattern": re.compile(r"(?i)\bBearer\s+([A-Za-z0-9_\-\.=]{20,})"),
        "value_group": 1, "check_placeholder": True,
        "suggestion": "不要在代码/文档中写入真实 Token；改用运行时注入，已泄露则立即作废",
    },
    {
        "id": "SEC-005", "name": "硬编码密码", "severity": "medium",
        "pattern": re.compile(r"(?i)\b(?:password|passwd|pwd)\b\s*[:=]\s*['\"]([^'\"]{6,})['\"]"),
        "value_group": 1, "check_placeholder": True,
        "suggestion": "移除明文密码，改用环境变量或交互式输入；默认弱口令必须修改",
    },
    {
        "id": "SEC-009", "name": "疑似 OpenAI/Stripe 密钥", "severity": "high",
        "pattern": re.compile(r"\bsk" + r"-(?:proj-)?[A-Za-z0-9_-]{20,}\b|\bsk" + r"_(?:live|test)_[A-Za-z0-9]{20,}\b"),
        "value_group": 0, "check_placeholder": False,
        "suggestion": "立即在对应平台作废该密钥；从代码与历史中移除，改用环境变量注入",
    },
    {
        "id": "SEC-010", "name": "疑似腾讯云 AccessKey", "severity": "high",
        "pattern": re.compile(r"\bAKID" + r"[A-Za-z0-9]{13,40}\b"),
        "value_group": 0, "check_placeholder": False,
        "suggestion": "立即在腾讯云 CAM 禁用并轮换该密钥；从代码与历史中移除",
    },
]

_ENV_TEMPLATE_SUFFIXES = {".example", ".sample", ".template", ".dist"}


def _env_kind(path: str) -> str | None:
    """real=真实 .env（高危）；template=示例文件（不判泄露）；None=无关。"""
    base = path.rsplit("/", 1)[-1]
    if base == ".env":
        return "real"
    if not base.startswith(".env."):
        return None
    suffix = base[len(".env"):].lower()
    return "template" if suffix in _ENV_TEMPLATE_SUFFIXES else "real"


def _skipped_file(path: str) -> bool:
    base = path.rsplit("/", 1)[-1].lower()
    return base in SKIP_BASENAMES or base.endswith(SKIP_SUFFIXES)


@dataclass
class SecretCheckResult:
    suspected_count: int = 0
    high_count: int = 0
    issues: list[dict] = field(default_factory=list)   # 全部已脱敏
    env_example_files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def analyze_secrets(
    files: dict[str, str],
    paths: list[str] | None = None,
) -> SecretCheckResult:
    """files: {path: 文本}；paths: Git 跟踪的完整路径列表（用于 .env 判定）。

    真实 .env 只报文件级高危，不逐行枚举其内容（避免二次暴露凭据）。
    """
    result = SecretCheckResult()
    all_paths = paths if paths is not None else list(files.keys())

    # ---- .env 文件级判定 ----
    for p in all_paths:
        kind = _env_kind(p)
        if kind == "template":
            result.env_example_files.append(p)
        elif kind == "real":
            result.issues.append({
                "severity": "high",
                "category": "secret",
                "rule": "SEC-007",
                "file": p,
                "line": None,
                "message": "真实 .env 文件被 Git 跟踪，可能包含生产凭据",
                "suggestion": "从 Git 跟踪与历史中移除该文件，轮换其中全部凭据；仅提交 .env.example",
                "match": "(内容不展示)",
            })
            result.notes.append(f"{p} 为真实 .env，未逐行展示内容")

    # ---- 内容规则扫描 ----
    for path, text in files.items():
        if _skipped_file(path) or _env_kind(path) == "real":
            continue
        hits_in_file = 0
        for lineno, line in enumerate(text.splitlines(), 1):
            # 行内豁免标注（审计可见）：仅跳过被显式标注的行，其余照常检测
            if "githealth:allow" in line.lower():
                continue
            accepted_spans: list[tuple[int, int]] = []
            for rule in _RULES:
                for m in rule["pattern"].finditer(line):
                    span = m.span()
                    if any(span[0] < e and s < span[1] for s, e in accepted_spans):
                        continue
                    snippet = m.group(0)
                    vg = rule["value_group"]
                    if vg is None:
                        masked = snippet  # 私钥头标识本身非密钥材料
                    else:
                        secret = m.group(vg)
                        if rule["check_placeholder"] and _is_placeholder(secret):
                            continue
                        masked = (
                            mask_secret(snippet) if vg == 0
                            else snippet.replace(secret, mask_secret(secret), 1)
                        )
                    accepted_spans.append(span)
                    hits_in_file += 1
                    result.issues.append({
                        "severity": rule["severity"],
                        "category": "secret",
                        "rule": rule["id"],
                        "file": path,
                        "line": lineno,
                        "message": f"{rule['name']}：{masked[:120]}",
                        "suggestion": rule["suggestion"],
                        "match": masked[:120],
                    })
                    if hits_in_file >= MAX_HITS_PER_FILE:
                        result.notes.append(f"{path} 命中数超过 {MAX_HITS_PER_FILE}，已截断")
                        break
                if hits_in_file >= MAX_HITS_PER_FILE:
                    break
            if hits_in_file >= MAX_HITS_PER_FILE:
                break

    result.suspected_count = len(result.issues)
    result.high_count = sum(1 for i in result.issues if i["severity"] == "high")
    return result
