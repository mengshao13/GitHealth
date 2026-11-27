"""GitHealth 后端入口（阶段03：基础服务）。

- GET  /health             健康检查
- POST /api/scan           同步扫描，返回统一报告
- GET  /api/scan/{scan_id} 查询内存缓存中的历史报告（MVP）
- /docs                    Swagger 交互文档

启动方式（在 backend/ 目录下）：
    .venv/Scripts/python.exe -m uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.config import RULES_VERSION, settings
from schemas.report import AiAdvice, ScanReport
from services.ai_advisor import get_ai_advice
from services.scan_service import delete_cached_report, get_cached_report, list_cached_reports, run_scan

app = FastAPI(
    title="GitHealth API",
    description="Git 仓库接入体检工具：静态检测、风险分级与接入就绪度评分",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    """健康检查：供前端与运维探活。"""
    return {
        "status": "ok",
        "service": "githealth-backend",
        "rules_version": RULES_VERSION,
        "time": datetime.now(timezone.utc).isoformat(),
    }


# GitHubError.kind → HTTP 状态码
_ERROR_STATUS = {
    "not_found": 404,
    "rate_limited": 429,
    "forbidden": 403,
    "server_error": 502,
    "network": 502,
    "timeout": 504,
    "unknown": 502,
}


class ScanRequest(BaseModel):
    repo_url: str


@app.post("/api/scan", response_model=ScanReport)
def scan(req: ScanRequest) -> ScanReport:
    """同步扫描公开 GitHub 仓库。失败时返回对应 HTTP 错误与中文原因。"""
    report = run_scan(req.repo_url)
    if report.status == "failed":
        err = report.errors[0]
        if err.kind == "invalid_url":
            raise HTTPException(status_code=422, detail=err.message)
        raise HTTPException(
            status_code=_ERROR_STATUS.get(err.kind, 502), detail=err.message
        )
    return report


@app.get("/api/scan/{scan_id}", response_model=ScanReport)
def get_scan(scan_id: str) -> ScanReport:
    """查询历史报告（MVP 内存缓存，重启后失效）。"""
    report = get_cached_report(scan_id)
    if report is None:
        raise HTTPException(status_code=404, detail="扫描记录不存在或已过期")
    return report


@app.get("/api/scans")
def list_scans() -> dict:
    """最近检测记录（内存缓存，重启后失效）。"""
    return {"items": list_cached_reports()}


@app.delete("/api/scan/{scan_id}")
def delete_scan(scan_id: str) -> dict:
    if not delete_cached_report(scan_id):
        raise HTTPException(status_code=404, detail="记录不存在或已过期")
    return {"deleted": True}


class AdviceRequest(BaseModel):
    scan_id: str


@app.post("/api/advice", response_model=AiAdvice)
def advice(req: AdviceRequest) -> AiAdvice:
    """AI 整改建议：只读已脱敏报告；未配置模型时返回明确标注的 Mock。"""
    report = get_cached_report(req.scan_id)
    if report is None:
        raise HTTPException(status_code=404, detail="扫描记录不存在或已过期，请先重新扫描")
    return get_ai_advice(report)
