#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地与 CI 共用的只读源码检查入口，不调用编译器、打包器或 Git 写操作。"""

import argparse
import ast
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ("gui", "protocol", "serial_comm", "updating", "licensing", "ai_control", "scripts", "tests")
ROOT_SOURCES = ("main.py", "app_info.py", "app_paths.py", "app_settings.py", "diagnostics.py")
PRIVATE_ROOT_DIRS = frozenset(("tools", "dist"))
PRIVATE_DIR_NAMES = frozenset(("build", "keys", "pdf"))
PRIVATE_FILE_NAMES = frozenset((
    "activation_tool.py", "generate_activation_code.py", "activation_private.pem",
    "activation_code.txt", "activation_license.json", "test_activation_tool.py",
))
PRIVATE_LOCAL_RECORDS = frozenset((
    "docs/private-activation-tools-20261026.md",
    "docs/ui-classic-palette-verification-20261022.json",
))


def source_files():
    """只列出公开源码，不扫描本地工具、产物、规格书或私钥目录。"""
    paths = [ROOT / name for name in ROOT_SOURCES]
    for name in SOURCE_DIRS:
        paths.extend((ROOT / name).rglob("*.py"))
    return sorted(set(paths))


def check_sources(paths):
    """解析 Python 语法与冲突标记，不生成字节码或构建产物。"""
    errors = []
    for path in paths:
        try:
            source = path.read_text(encoding="utf-8-sig")
            ast.parse(source, filename=str(path))
            if any(line.startswith(("<<<<<<< ", ">>>>>>> ")) for line in source.splitlines()):
                errors.append(f"{path.relative_to(ROOT)} 含有未解决的合并标记")
        except (OSError, SyntaxError, UnicodeError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
    return errors


def tracked_source_names():
    """只读读取 Git 清单，供遗漏检查及本地私有工具防上传检查复用。"""
    # Windows 恢复测试环境后可能丢失空值配置，明确传入原环境快照。
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, env=os.environ.copy(),
    )
    return set(result.stdout.decode("utf-8").split("\0"))


def is_private_local_path(name):
    """按仓库相对路径识别本地目录和签发材料，不读取文件内容。"""
    normalized = name.casefold()
    parts = normalized.split("/")
    return (
        parts[0] in PRIVATE_ROOT_DIRS
        or bool(PRIVATE_DIR_NAMES.intersection(parts[:-1]))
        or parts[-1] in PRIVATE_FILE_NAMES
        or normalized in PRIVATE_LOCAL_RECORDS
    )


def untracked_sources(paths):
    """检查公开文件是否已纳入 Git；本地私有文件不参与此检查。"""
    tracked = tracked_source_names()
    required = {path.relative_to(ROOT).as_posix() for path in paths}
    required = {name for name in required if not is_private_local_path(name)}
    required.update((
        ".github/workflows/source-checks.yml", "requirements-lock.txt", "requirements-build.txt",
        "README.md", "AGENTS.md", "docs/adding_protocol.md", "docs/releasing.md",
        "docs/optimization-20261019.md", "docs/release-archive-20261015.md",
        "scripts/__init__.py", "scripts/archive_release.py", "scripts/build_release.py",
        "scripts/check_project.py", "scripts/local_update_test.py", "scripts/mcp_server.py",
        "scripts/update_installer.py",
    ))
    return sorted(name for name in required if name not in tracked)


def tracked_private_sources():
    """检查整个 Git 索引，连强制添加的私有目录和签发材料也能发现。"""
    return sorted(name for name in tracked_source_names() if is_private_local_path(name))


def main():
    """先静态校验再运行现有回归；是否要求已纳入 Git 由调用方明确选择。"""
    parser = argparse.ArgumentParser(description="只读源码检查及回归测试，不编译、不发布")
    parser.add_argument("--static-only", action="store_true", help="只做语法解析，不运行测试")
    parser.add_argument("--require-tracked", action="store_true", help="CI 中拒绝未纳入 Git 的源码与工作流")
    args = parser.parse_args()
    paths = source_files()
    errors = check_sources(paths)
    if args.require_tracked:
        try:
            errors.extend("未纳入 Git：" + name for name in untracked_sources(paths))
            errors.extend("本地私有文件不得纳入 Git：" + name for name in tracked_private_sources())
        except (OSError, subprocess.CalledProcessError, UnicodeError) as exc:
            errors.append(f"无法读取 Git 源码清单：{exc}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"源码语法与冲突检查通过：{len(paths)} 个文件", flush=True)
    if args.static_only:
        return 0
    environment = os.environ.copy()
    environment.update(QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, env=environment).returncode


if __name__ == "__main__":
    sys.exit(main())
