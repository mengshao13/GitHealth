"""analyzers/path_check.py 离线单元测试（含防误判用例）。"""
from __future__ import annotations

from analyzers.path_check import MAX_HITS_PER_FILE, analyze_paths


def rules_of(result):
    return [i["rule"] for i in result.issues]


def test_windows_user_path():
    files = {"config.py": 'DATA = "C:\\Users\\alice\\project\\data"\n'}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = analyze_paths(files)
    assert r.hit_count == 1
    issue = r.issues[0]
    assert issue["rule"] == "PATH-001"
    assert issue["severity"] == "medium"
    assert issue["file"] == "config.py"
    assert issue["line"] == 1


def test_escaped_backslashes_in_python_source():
    # 源码中常见的双反斜杠转义形态
    files = {"cfg.py": 'p = "C:\\\\Users\\\\bob\\\\app"\n'}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = analyze_paths(files)
    assert r.hit_count == 1
    assert r.issues[0]["rule"] == "PATH-001"


def test_windows_system_path_low():
    r = analyze_paths({"a.py": 'x = r"C:\\Windows\\system32"\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert r.issues[0]["rule"] == "PATH-002"
    assert r.issues[0]["severity"] == "low"


def test_other_drive_path():
    r = analyze_paths({"a.py": 'x = "D:\\data\\file.bin"\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert r.issues[0]["rule"] == "PATH-003"
    assert r.issues[0]["severity"] == "medium"


def test_linux_home_path():
    r = analyze_paths({"deploy.sh": 'cd /home/bob/app\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert r.issues[0]["rule"] == "PATH-004"


def test_macos_users_path():
    r = analyze_paths({"notes.md": 'path: /Users/carol/dev/project\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert r.issues[0]["rule"] == "PATH-005"


def test_root_path():
    r = analyze_paths({"a.sh": 'ls /root/.ssh\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert r.issues[0]["rule"] == "PATH-006"
    assert r.issues[0]["severity"] == "low"


def test_url_not_flagged():
    files = {"doc.md": "See https://example.com/home/bob and http://site/Users/carol for details\n"}
    r = analyze_paths(files)
    assert r.hit_count == 0


def test_path_join_not_flagged():
    files = {"a.py": (
        "import os\n"
        "from pathlib import Path\n"
        'p = os.path.join(os.path.dirname(__file__), "data")\n'
        'q = Path(__file__).parent / "config"\n'
    )}
    r = analyze_paths(files)
    assert r.hit_count == 0


def test_template_placeholders_not_flagged():
    files = {"t.md": "Install to /home/{user}/app or /home/$USER/app\n"}
    r = analyze_paths(files)
    assert r.hit_count == 0


def test_line_numbers_correct():
    files = {"a.py": 'ok = 1\np = "/home/alice/x"\nq = 2\nr = "D:\\\\y"\n'}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = analyze_paths(files)
    lines = {i["rule"]: i["line"] for i in r.issues}
    assert lines["PATH-004"] == 2
    assert lines["PATH-003"] == 4


def test_no_duplicate_rules_same_span():
    # C:\Users\... 只报 PATH-001，不再叠加 PATH-003  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = analyze_paths({"a.py": 'x = "C:\\Users\\alice"\n'})  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    assert rules_of(r) == ["PATH-001"]


def test_per_file_cap():
    files = {"spam.py": "".join(f'p{i} = "D:\\\\data\\\\f{i}"\n' for i in range(80))}
    r = analyze_paths(files)
    assert r.hit_count == MAX_HITS_PER_FILE
    assert any("截断" in n for n in r.notes)


def test_lock_files_skipped():
    files = {"package-lock.json": '{"x": "C:\\Users\\alice"}', "yarn.lock": "/home/bob"}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = analyze_paths(files)
    assert r.hit_count == 0
    assert r.files_scanned == 0


def test_clean_file_zero_hits():
    files = {"main.py": "from pathlib import Path\nprint(Path.home())\n"}
    r = analyze_paths(files)
    assert r.hit_count == 0
    assert r.files_scanned == 1


def test_multiple_files_aggregated():
    files = {
        "a.py": 'x = "C:\\Users\\a"\n',  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
        "b.sh": "cd /home/b\n",  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
        "c.md": "clean\n",
    }
    r = analyze_paths(files)
    assert r.hit_count == 2
    assert r.files_scanned == 3


# ---- 行内豁免标注机制（githealth:allow）----
def test_allow_marker_skips_path_line():
    bs = chr(92)
    line = 'p = "C:' + bs + 'Users' + bs + 'alice"  # githealth:allow 虚构 fixture'
    r = analyze_paths({"t.py": line + chr(10)})
    assert r.hit_count == 0


def test_unannotated_path_still_detected():
    bs = chr(92)
    val = "C:" + bs + "Users" + bs + "alice"
    lines = 'a = "' + val + '"  # githealth:allow' + chr(10) + 'b = "' + val + '"' + chr(10)
    r = analyze_paths({"t.py": lines})
    assert r.hit_count == 1
