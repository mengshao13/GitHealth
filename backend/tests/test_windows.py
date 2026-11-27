"""analyzers/windows_check.py 离线单元测试。"""
from __future__ import annotations

from analyzers.windows_check import analyze_windows


def test_detects_all_script_types():
    paths = ["run.bat", "build.CMD", "setup.ps1", "legacy.vbs", "main.py"]
    r = analyze_windows(paths)
    assert r.has_windows_scripts is True
    assert r.count == 4
    exts = {s["ext"] for s in r.scripts}
    assert exts == {".bat", ".cmd", ".ps1", ".vbs"}
    assert all(i["severity"] == "low" for i in r.issues if i["rule"] == "WIN-001")


def test_no_scripts_clean():
    r = analyze_windows(["main.py", "README.md", "run.sh"])
    assert r.has_windows_scripts is False
    assert r.count == 0
    assert r.issues == []


def test_scripts_with_sh_alternative_no_medium():
    r = analyze_windows(["run.bat", "run.sh"])
    assert not any(i["rule"] == "WIN-002" for i in r.issues)
    assert any("跨平台启动证据" in n for n in r.notes)


def test_scripts_with_dockerfile_no_medium():
    r = analyze_windows(["run.bat", "Dockerfile"])
    assert not any(i["rule"] == "WIN-002" for i in r.issues)


def test_scripts_with_python_entry_no_medium():
    r = analyze_windows(["run.bat", "main.py"])
    assert not any(i["rule"] == "WIN-002" for i in r.issues)


def test_scripts_with_package_json_scripts_no_medium():
    r = analyze_windows(
        ["run.bat", "package.json"],
        {"package.json": '{"scripts": {"start": "node index.js"}}'},
    )
    assert not any(i["rule"] == "WIN-002" for i in r.issues)


def test_scripts_alone_get_medium_warning():
    r = analyze_windows(["run.bat", "README.md"])
    win2 = [i for i in r.issues if i["rule"] == "WIN-002"]
    assert len(win2) == 1
    assert win2[0]["severity"] == "medium"


def test_never_high_severity():
    # 存在 Windows 脚本不能直接判定项目不兼容（不允许高危）
    r = analyze_windows(["a.bat", "b.ps1", "c.vbs"])
    assert all(i["severity"] in ("low", "medium") for i in r.issues)


def test_nested_paths_detected():
    r = analyze_windows(["scripts/win/build.bat", "src/main.py"])
    assert r.count == 1
    assert r.scripts[0]["path"] == "scripts/win/build.bat"


def test_extension_not_substring_match():
    # .batch / .ps10 等不应命中
    r = analyze_windows(["file.batch", "file.ps10", "bat.txt"])
    assert r.count == 0
