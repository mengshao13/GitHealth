"""GitHealth 后端集中配置。

安全约定：
- GITHUB_TOKEN 等敏感配置只从环境变量读取，绝不进入前端或日志。
- GitHub 数据获取限额在此集中定义，供 core/github_client.py 使用。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# 加载 backend/.env（若存在）；不覆盖已存在的系统环境变量
load_dotenv()

# 扫描规则版本号：规则变化时用于判断缓存报告是否失效
RULES_VERSION = "1.2.0"


@dataclass(frozen=True)
class Settings:
    """运行时配置（默认值即说明书第八部分的初始限制）。"""

    github_api_base: str = "https://api.github.com"
    # Token 仅环境变量；为空表示匿名访问（限流 60 次/小时）
    github_token: str | None = field(
        default_factory=lambda: os.environ.get("GITHUB_TOKEN") or None
    )
    max_files: int = 1000            # 单次扫描最多读取文件数
    max_file_size: int = 1024 * 1024  # 单文件最大 1MB
    request_timeout: float = 15.0    # 单次 API 请求超时（秒）
    file_read_timeout: float = 10.0  # 文件读取超时（秒）
    # 是否允许 httpx 读取系统代理/环境代理。Windows 系统代理可能指向
    # 配额耗尽的共享出口，默认直连；确需代理时设 GITHUB_TRUST_ENV=true
    github_trust_env: bool = field(
        default_factory=lambda: os.environ.get("GITHUB_TRUST_ENV", "false").lower() == "true"
    )
    # AI 建议（阶段11）：仅环境变量读取；未配置时返回明确标注的 mock，不假装接入
    ai_api_key: str | None = field(
        default_factory=lambda: os.environ.get("AI_API_KEY") or None
    )
    ai_base_url: str = field(
        default_factory=lambda: os.environ.get("AI_BASE_URL", "https://api.openai.com/v1")
    )
    ai_model: str = field(
        default_factory=lambda: os.environ.get("AI_MODEL", "gpt-4o-mini")
    )
    ai_timeout: float = 30.0
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )


settings = Settings()
