"""services/ai_advisor.py 离线测试：mock 标注、prompt 脱敏、模型解析、失败降级。"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import services.ai_advisor as ai_advisor
import services.scan_service as scan_service
from core.config import settings
from main import app
from schemas.report import Risk, ScanReport

# 虚构密钥（分段拼接避免工具链脱敏）
FAKE_FULL = "sk_" + "live_" + "51H8fakeKEYvalue123456"
MASKED = "sk_l****56"


def make_report():
    return ScanReport(
        scan_id="testadvice01",
        repo_url="https://github.com/o/r",
        scanned_at=datetime.now(timezone.utc),
        rules_version="1.0.0",
        status="completed",
        total_score=80.0,
        grade="基本就绪",
        risks=[Risk(
            severity="high", category="secret", rule="SEC-003",
            file="a.py", line=1,
            message=f"硬编码 API Key/Secret：{MASKED}",
            suggestion="改用环境变量", match=MASKED,
        )],
    )


def with_key(monkeypatch, key="fake-test-key"):
    monkeypatch.setattr(ai_advisor, "settings", dataclasses.replace(settings, ai_api_key=key))


def test_no_key_returns_labeled_mock(monkeypatch):
    monkeypatch.setattr(ai_advisor, "settings", dataclasses.replace(settings, ai_api_key=None))
    advice = ai_advisor.get_ai_advice(make_report())
    assert advice.source == "mock"
    assert "Mock" in advice.note or "mock" in advice.note
    assert advice.items


def test_prompt_contains_only_masked():
    prompt = ai_advisor.build_prompt(make_report())
    assert MASKED in prompt
    assert FAKE_FULL not in prompt
    assert "SEC-003" in prompt


def test_model_path_parsed(monkeypatch):
    with_key(monkeypatch)
    payload = {"items": [{"priority": 1, "risk_ref": "SEC-003",
                          "explanation": "密钥泄露", "direction": "移入环境变量",
                          "verification": "重扫确认"}]}

    def handler(request):
        assert request.headers["Authorization"] == "Bearer fake-test-key"
        body = json.loads(request.content)
        assert FAKE_FULL not in body["messages"][0]["content"]
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"}}]
        })

    advice = ai_advisor.get_ai_advice(make_report(), transport=httpx.MockTransport(handler))
    assert advice.source == "model"
    assert advice.model == settings.ai_model
    assert advice.items[0].risk_ref == "SEC-003"
    assert advice.items[0].direction == "移入环境变量"


def test_model_http_error_fallback(monkeypatch):
    with_key(monkeypatch)
    advice = ai_advisor.get_ai_advice(
        make_report(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    assert advice.source == "mock"
    assert "500" in advice.note


def test_model_timeout_fallback(monkeypatch):
    with_key(monkeypatch)

    def handler(request):
        raise httpx.ConnectTimeout("timeout", request=request)

    advice = ai_advisor.get_ai_advice(make_report(), transport=httpx.MockTransport(handler))
    assert advice.source == "mock"
    assert "失败" in advice.note


def test_model_bad_json_fallback(monkeypatch):
    with_key(monkeypatch)
    advice = ai_advisor.get_ai_advice(
        make_report(),
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={
            "choices": [{"message": {"content": "这不是 JSON"}}]
        })),
    )
    assert advice.source == "mock"


def test_advice_endpoint(monkeypatch):
    monkeypatch.setattr(ai_advisor, "settings", dataclasses.replace(settings, ai_api_key=None))
    report = make_report()
    scan_service._cache_put(report)
    client = TestClient(app)
    r = client.post("/api/advice", json={"scan_id": report.scan_id})
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "mock"
    assert data["items"]
    assert client.post("/api/advice", json={"scan_id": "nope"}).status_code == 404
