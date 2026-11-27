"""analyzers/completeness.py 离线单元测试（纯本地 fixture）。"""
from __future__ import annotations

import pytest

from analyzers.completeness import (
    GOOD,
    MISSING,
    PARTIAL,
    PRESENT,
    UNKNOWN,
    analyze_completeness,
)

GOOD_README = """# Demo Project

A demo project for testing.

## 安装

```bash
pip install -r requirements.txt
```

## 启动

```bash
python main.py
```

## 使用示例

访问 http://localhost:8000 查看效果。
"""


def test_complete_python_project():
    paths = ["README.md", "requirements.txt", "main.py", "src/app.py"]
    files = {"README.md": GOOD_README}
    r = analyze_completeness(paths, files, language="Python")
    assert r.readme_status == GOOD
    assert r.readme_path == "README.md"
    assert all(r.readme_sections.values())
    assert r.dependency_status == PRESENT
    assert r.dependency_files == ["requirements.txt"]
    assert r.startup_status == PRESENT
    assert r.issues == []


def test_complete_node_project_via_scripts():
    paths = ["README.md", "package.json", "src/index.js"]
    files = {
        "README.md": GOOD_README,
        "package.json": '{"scripts": {"dev": "vite", "build": "vite build"}}',
    }
    r = analyze_completeness(paths, files, language="JavaScript")
    assert r.dependency_status == PRESENT
    assert r.startup_status == PRESENT
    assert any("scripts" in e for e in r.startup_evidence)
    assert r.issues == []


def test_missing_readme():
    r = analyze_completeness(["main.py", "requirements.txt"], {}, language="Python")
    assert r.readme_status == MISSING
    assert any(i["rule"] == "COMP-001" and i["severity"] == "medium" for i in r.issues)


def test_readme_title_only_is_partial():
    r = analyze_completeness(["README.md"], {"README.md": "# Title"}, language="Python")
    assert r.readme_status == PARTIAL
    issue = next(i for i in r.issues if i["rule"] == "COMP-002")
    assert issue["severity"] == "low"
    assert issue["file"] == "README.md"
    assert "安装说明" in issue["message"]


def test_readme_english_sections():
    text = (
        "# My Tool\n\nA useful tool.\n\n"
        "## Installation\n\nnpm install my-tool\n\n"
        "## Usage\n\nSee examples below.\n\n"
        "## Running\n\nnpm run start\n"
    )
    r = analyze_completeness(["README.md"], {"README.md": text}, language="JavaScript")
    assert r.readme_status == GOOD


def test_readme_exists_but_unread():
    r = analyze_completeness(["README.md"], {}, language="Python")
    assert r.readme_status == UNKNOWN
    assert r.readme_path == "README.md"


def test_readme_case_insensitive():
    r = analyze_completeness(["readme.MD"], {"readme.MD": GOOD_README}, language="Python")
    assert r.readme_path == "readme.MD"
    assert r.readme_status == GOOD


def test_python_missing_dependency_is_missing():
    r = analyze_completeness(["README.md", "main.py"], {"README.md": GOOD_README}, language="Python")
    assert r.dependency_status == MISSING
    assert any(i["rule"] == "COMP-003" for i in r.issues)


def test_unmanaged_language_dependency_unknown():
    # C 项目没有包管理清单属正常，不应判 missing
    r = analyze_completeness(["README.md", "main.c", "Makefile"], {"README.md": GOOD_README}, language="C")
    assert r.dependency_status == UNKNOWN
    assert not any(i["rule"] == "COMP-003" for i in r.issues)


def test_library_project_startup_unknown():
    # 库类项目：有 pyproject 与源码，无启动入口 → unknown 而非缺失
    paths = ["README.md", "pyproject.toml", "src/mypkg/__init__.py"]
    r = analyze_completeness(paths, {"README.md": GOOD_README}, language="Python")
    assert r.dependency_status == PRESENT
    assert r.startup_status == UNKNOWN
    issue = next(i for i in r.issues if i["rule"] == "COMP-005")
    assert issue["severity"] == "low"


def test_empty_repo():
    r = analyze_completeness([], {}, language=None)
    assert r.readme_status == MISSING
    assert r.dependency_status == UNKNOWN
    assert r.startup_status == UNKNOWN
    # 空仓库不额外报启动问题
    assert not any(i["rule"] == "COMP-005" for i in r.issues)


def test_dockerfile_evidence():
    paths = ["README.md", "Dockerfile", "docker-compose.yml", "app/main.py"]
    r = analyze_completeness(paths, {"README.md": GOOD_README}, language="Python")
    assert r.startup_status == PRESENT
    assert len(r.startup_evidence) >= 3


def test_package_json_without_scripts():
    paths = ["README.md", "package.json", "index.js"]
    files = {"README.md": GOOD_README, "package.json": '{"name": "x"}'}
    r = analyze_completeness(paths, files, language="JavaScript")
    assert r.startup_status == UNKNOWN


def test_invalid_package_json_no_crash():
    paths = ["README.md", "package.json"]
    files = {"README.md": GOOD_README, "package.json": "{invalid json"}
    r = analyze_completeness(paths, files, language="JavaScript")
    assert r.startup_status == UNKNOWN
    assert any("解析失败" in n for n in r.notes)


def test_nested_dependency_monorepo():
    paths = ["README.md", "backend/requirements.txt", "frontend/package.json"]
    r = analyze_completeness(paths, {"README.md": GOOD_README}, language="Python")
    assert r.dependency_status == PRESENT
    assert "backend/requirements.txt" in r.dependency_files
    assert "frontend/package.json" in r.dependency_files


@pytest.mark.parametrize("manifest", [
    "pyproject.toml", "Pipfile", "pom.xml", "go.mod",
    "Cargo.toml", "composer.json", "setup.py", "Gemfile",
])
def test_all_manifest_types_recognized(manifest):
    r = analyze_completeness(["README.md", manifest], {"README.md": GOOD_README}, language=None)
    assert r.dependency_status == PRESENT
    assert manifest in r.dependency_files
