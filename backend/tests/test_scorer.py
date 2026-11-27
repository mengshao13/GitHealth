"""core/scorer.py 离线单元测试：满分/扣分项/等级边界/高危封顶/部分扫描。"""
from __future__ import annotations

import pytest

from analyzers.completeness import analyze_completeness
from analyzers.path_check import analyze_paths
from analyzers.secret_check import analyze_secrets
from analyzers.windows_check import analyze_windows
from core.scorer import grade_for, score_checks

GOOD_README = """# Demo

A demo project.

## 安装

pip install -r requirements.txt

## 启动

python main.py

## 使用示例

访问 http://localhost:8000 。
"""

BASE_PATHS = ["README.md", "requirements.txt", "main.py"]

# 虚构测试密钥：分段拼接构造，避免完整密钥字面量触发工具链脱敏
FAKE_API = "sk_" + "live_" + "51H8fakeKEYvalue123456"
FAKE_AWS = "AKIA" + "Q" * 16


def score_of(paths=None, files=None, language="Python", partial=False):
    paths = BASE_PATHS if paths is None else paths
    files = {"README.md": GOOD_README} if files is None else files
    comp = analyze_completeness(paths, files, language=language)
    win = analyze_windows(paths, files)
    path = analyze_paths(files)
    secret = analyze_secrets(files, paths=paths)
    return score_checks(comp, win, path, secret, partial=partial)


def dim(result, key):
    return next(d for d in result.dimensions if d["key"] == key)


def test_perfect_repo_100():
    r = score_of()
    assert r.total == 100.0
    assert r.grade == "接入就绪"
    assert r.critical_key_warning is False
    assert len(r.dimensions) == 5
    assert sum(d["max_score"] for d in r.dimensions) == 100.0
    assert all(d["basis"] for d in r.dimensions)


def test_missing_readme_loses_20():
    r = score_of(paths=["requirements.txt", "main.py"], files={})
    assert dim(r, "completeness")["score"] == 0.0
    assert r.total == 80.0
    assert r.grade == "基本就绪"


def test_readme_partial_sections():
    r = score_of(files={"README.md": "# Demo\n\n## 安装\n\npip install x\n"})
    assert dim(r, "completeness")["score"] == 10.0  # 2/4 要素
    assert r.total == 90.0


def test_readme_unread_gets_8():
    r = score_of(files={})  # README 在 paths 中但无内容
    assert dim(r, "completeness")["score"] == 8.0


def test_missing_dependency():
    r = score_of(paths=["README.md", "main.py"])
    assert dim(r, "deps_startup")["score"] == 10.0  # dep 0 + startup 10
    assert r.total == 85.0


def test_library_startup_unknown():
    r = score_of(paths=["README.md", "pyproject.toml", "src/pkg/__init__.py"])
    assert dim(r, "deps_startup")["score"] == 19.0  # 15 + 4
    assert r.total == 94.0


def test_windows_scripts_with_alternative():
    r = score_of(paths=BASE_PATHS + ["run.bat", "run.sh"])
    assert dim(r, "windows")["score"] == 12.0  # 15 - 3
    assert r.total == 97.0


def test_windows_scripts_without_alternative():
    # 注意：main.py 本身算跨平台启动证据，此 fixture 不能含 Python 入口
    r = score_of(paths=["README.md", "requirements.txt", "run.bat"])
    assert dim(r, "windows")["score"] == 6.0  # 15 - 3 - 6
    assert r.total == 85.0  # 启动 unknown → deps_startup 19


def test_windows_deduction_cap():
    r = score_of(paths=BASE_PATHS + ["a.bat", "b.cmd", "c.ps1", "d.vbs", "run.sh"])
    assert dim(r, "windows")["score"] == 6.0  # 最多 -9


def test_path_hits_deduction():
    files = {"README.md": GOOD_README, "cfg.py": 'a = "D:\\\\x"\nb = "E:\\\\y"\nc = r"C:\\Windows\\z"\n'}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = score_of(files=files)
    assert dim(r, "path")["score"] == 7.5  # 10 - 2*1 - 1*0.5
    assert r.total == 97.5


def test_path_floor_zero():
    files = {"README.md": GOOD_README, "spam.py": "".join(f'p{i} = "D:\\\\d{i}"\n' for i in range(20))}
    r = score_of(files=files)
    assert dim(r, "path")["score"] == 0.0


def test_one_high_secret_caps_grade():
    # 总分 90 本应"接入就绪"，但高危密钥 → 封顶"需要整改" + 独立警告
    files = {"README.md": GOOD_README, "leak.py": f'api_key="{FAKE_API}"\n'}
    r = score_of(files=files)
    assert dim(r, "secret")["score"] == 20.0
    assert r.total == 90.0
    assert r.critical_key_warning is True
    assert r.grade == "需要整改"


def test_three_high_secrets_zero_dimension():
    files = {
        "README.md": GOOD_README,
        "leak.py": (
            f'api_key="{FAKE_API}"\n'
            f'aws="{FAKE_AWS}"\n'
            '-----BEGIN RSA PRIVATE KEY-----\n'  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
        ),
    }
    r = score_of(files=files)
    assert dim(r, "secret")["score"] == 0.0
    assert r.total == 70.0
    assert r.grade == "需要整改"


def test_medium_secret_no_cap():
    files = {"README.md": GOOD_README, "cfg.py": 'password = "hunter2secret"\n'}  # githealth:allow（虚构测试数据/规则定义，非真实凭据或路径）
    r = score_of(files=files)
    assert dim(r, "secret")["score"] == 26.0
    assert r.total == 96.0
    assert r.critical_key_warning is False
    assert r.grade == "接入就绪"


@pytest.mark.parametrize("score,grade", [
    (100.0, "接入就绪"), (90.0, "接入就绪"),
    (89.9, "基本就绪"), (75.0, "基本就绪"),
    (74.9, "需要整改"), (60.0, "需要整改"),
    (59.9, "高风险"), (0.0, "高风险"),
])
def test_grade_boundaries(score, grade):
    assert grade_for(score) == grade


def test_partial_scan_marked():
    r = score_of(partial=True)
    assert all("仅供参考" in d["basis"] for d in r.dimensions)


def test_env_file_counts_as_high():
    r = score_of(paths=BASE_PATHS + [".env"], files={"README.md": GOOD_README, ".env": "A=b\n"})
    assert r.critical_key_warning is True
    assert dim(r, "secret")["score"] == 20.0


def test_fake_fixtures_intact():
    # 守卫用例：确认虚构密钥 fixture 未被外部因素破坏
    assert len(FAKE_API) == 30 and FAKE_API.startswith("sk_") and FAKE_API.endswith("3456")
    assert len(FAKE_AWS) == 20 and FAKE_AWS.startswith("AKIA")
