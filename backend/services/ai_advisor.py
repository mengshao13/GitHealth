"""AI 整改建议（阶段11，P1 增强）。

安全约定（说明书第十二部分）：
- 只读取结构化报告（字段已脱敏），绝不发送完整密钥。
- 不执行代码修改，不直接操作被扫描仓库。
- 未配置模型 API 时返回明确标注 source=mock 的示例，绝不假装已接入模型。
- API Key 仅环境变量；调用失败时降级为 mock 并注明原因。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx

from core.config import settings
from schemas.report import AiAdvice, AiAdviceItem, ScanReport


def build_prompt(report: ScanReport) -> str:
    """由结构化报告构造 prompt。报告中的命中内容均已脱敏。"""
    repo_name = report.repo.full_name if report.repo else report.repo_url
    lines = [
        "你是 Git 仓库接入整改顾问。根据以下 GitHealth 静态扫描报告给出整改建议。",
        f"仓库：{repo_name}",
        f"接入就绪度：{report.total_score}/100（{report.grade}）",
        f"扫描状态：{report.status}",
        "风险列表（内容已脱敏）：",
    ]
    for r in report.risks[:20]:
        loc = f"{r.file}:{r.line}" if r.file else "—"
        lines.append(f"- [{r.severity}] {r.rule} {loc} {r.message}")
    lines.append(
        '请只输出 JSON：{"items":[{"priority":1,"risk_ref":"规则编号",'
        '"explanation":"风险解释","direction":"修改方向","verification":"验证方法"}]}'
    )
    return "\n".join(lines)


def _mock_advice(report: ScanReport, note: str | None = None) -> AiAdvice:
    items: list[AiAdviceItem] = []
    for i, r in enumerate(report.risks[:5], 1):
        items.append(AiAdviceItem(
            priority=i,
            risk_ref=r.rule,
            explanation=f"（示例）{r.message}",
            direction=r.suggestion,
            verification="整改后用 GitHealth 重新扫描，确认对应规则不再命中",
        ))
    if not items:
        items.append(AiAdviceItem(
            priority=1, risk_ref=None,
            explanation="（示例）未检出明显风险",
            direction="保持当前仓库规范",
            verification="定期重新扫描跟踪变化",
        ))
    return AiAdvice(
        source="mock",
        model=None,
        scan_id=report.scan_id,
        items=items,
        note=note or "未配置模型 API：以上为 Mock 示例，非真实 AI 输出。配置 AI_API_KEY / AI_BASE_URL / AI_MODEL 后启用真实模型。",
        generated_at=datetime.now(timezone.utc),
    )


def _parse_model_items(text: str) -> list[AiAdviceItem]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    data = json.loads(cleaned)
    items: list[AiAdviceItem] = []
    for i, it in enumerate(data.get("items", [])[:10], 1):
        items.append(AiAdviceItem(
            priority=int(it.get("priority", i)),
            risk_ref=it.get("risk_ref"),
            explanation=str(it.get("explanation", "")),
            direction=str(it.get("direction", "")),
            verification=str(it.get("verification", "")),
        ))
    return items


def get_ai_advice(report: ScanReport, transport: httpx.BaseTransport | None = None) -> AiAdvice:
    """未配置 key → mock；配置后调用 OpenAI 兼容接口；失败降级 mock 并注明。"""
    if not settings.ai_api_key:
        return _mock_advice(report)

    prompt = build_prompt(report)
    try:
        with httpx.Client(
            timeout=settings.ai_timeout, transport=transport, trust_env=False
        ) as client:
            resp = client.post(
                f"{settings.ai_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                json={
                    "model": settings.ai_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
            )
        if resp.status_code != 200:
            return _mock_advice(report, note=f"模型调用失败（HTTP {resp.status_code}），已降级为 Mock 示例。")
        content = resp.json()["choices"][0]["message"]["content"]
        items = _parse_model_items(content)
        if not items:
            return _mock_advice(report, note="模型返回为空，已降级为 Mock 示例。")
        return AiAdvice(
            source="model",
            model=settings.ai_model,
            scan_id=report.scan_id,
            items=items,
            note="",
            generated_at=datetime.now(timezone.utc),
        )
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, ValueError, TypeError) as exc:
        # 注意：异常信息不含 API Key（httpx 异常不回显请求头）
        return _mock_advice(report, note=f"模型调用/解析失败（{type(exc).__name__}），已降级为 Mock 示例。")
