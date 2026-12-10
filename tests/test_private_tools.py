#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地私有目录及签发材料防上传回归，不读取私钥或实际授权。"""

import ast
import io
import os
import subprocess
import unittest
from unittest.mock import patch

from scripts import check_project


PRIVATE_EXAMPLES = {
    "build/probe.exe",
    "tools/future-tool.py",
    "dist/upgrade/linux/archive.zip",
    "out/keys/example.dat",
    "PDF/spec.pdf",
    "misc/activation_private.pem",
    "misc/activation_code.txt",
    "misc/activation_license.json",
    "scripts/generate_activation_code.py",
    "tests/test_activation_tool.py",
    "docs/private-activation-tools-20261026.md",
    "docs/ui-classic-palette-verification-20261022.json",
}
PUBLIC_EXAMPLES = {
    "licensing/activation.py",
    "scripts/build_release.py",
    "scripts/mcp_server.py",
    "docs/releasing.md",
}


class PrivateToolsTests(unittest.TestCase):
    """验证忽略规则、CI 防重新跟踪和公开源码独立运行。"""

    def test_git_ignores_local_directories_without_hiding_public_entries(self):
        """检查实际忽略规则，确保目录隔离不会藏住公开入口。"""
        # 用 NUL 分隔路径，避免 Windows 文本模式把 CR 写进文件名。
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "--stdin", "-z"],
            cwd=check_project.ROOT, capture_output=True, check=True, env=os.environ.copy(),
            input=("\0".join(sorted(PRIVATE_EXAMPLES | PUBLIC_EXAMPLES)) + "\0").encode("utf-8"),
        )
        self.assertEqual(set(result.stdout.decode("utf-8").strip("\0").split("\0")), PRIVATE_EXAMPLES)

    def test_private_tools_are_not_reported_as_missing_public_sources(self):
        """本机保留私有文件不会被遗漏检查要求重新提交。"""
        paths = [check_project.ROOT / name for name in PRIVATE_EXAMPLES]
        with patch.object(check_project, "tracked_source_names", return_value=set()):
            missing = check_project.untracked_sources(paths)
        self.assertTrue(PRIVATE_EXAMPLES.isdisjoint(missing))

    def test_untracked_public_script_is_still_reported(self):
        """新增公开脚本遗漏时，不能被私有目录规则掩盖。"""
        name = "scripts/new_public_tool.py"
        with patch.object(check_project, "tracked_source_names", return_value=set()):
            self.assertIn(name, check_project.untracked_sources([check_project.ROOT / name]))

    def test_force_added_private_files_are_detected(self):
        """即使用强制添加绕过忽略规则，也能准确找出违规条目。"""
        tracked = PRIVATE_EXAMPLES | PUBLIC_EXAMPLES
        with patch.object(check_project, "tracked_source_names", return_value=tracked):
            self.assertEqual(check_project.tracked_private_sources(), sorted(PRIVATE_EXAMPLES))

    def test_tracking_guard_stops_before_test_execution(self):
        """发现私有工具被跟踪时检查入口返回失败，不能带着违规内容继续验证。"""
        with patch.object(check_project.sys, "argv", ["check_project", "--require-tracked"]), \
                patch.object(check_project, "source_files", return_value=[]), \
                patch.object(check_project, "check_sources", return_value=[]), \
                patch.object(check_project, "untracked_sources", return_value=[]), \
                patch.object(check_project, "tracked_private_sources", return_value=["tools/activation_tool.py"]), \
                patch.object(check_project.subprocess, "run") as runner, \
                patch.object(check_project.sys, "stderr", new_callable=io.StringIO) as errors:
            self.assertEqual(check_project.main(), 1)
            self.assertIn("本地私有文件不得纳入 Git", errors.getvalue())
            runner.assert_not_called()

    def test_actual_index_does_not_track_private_tools(self):
        """同时检查真实 Git 索引，后续若误加私有工具则本地与 CI 回归都失败。"""
        self.assertEqual(check_project.tracked_private_sources(), [])

    def test_public_sources_do_not_import_local_tools(self):
        """客户程序和公开脚本不能依赖不随仓库分发的 tools。"""
        sources = [check_project.ROOT / name for name in check_project.ROOT_SOURCES]
        for directory in check_project.SOURCE_DIRS:
            if directory == "tests":
                continue
            sources.extend((check_project.ROOT / directory).rglob("*.py"))
        for path in sources:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    imports = [node.module or ""]
                else:
                    continue
                self.assertFalse(
                    any(name.split(".", 1)[0] == "tools" for name in imports),
                    str(path.relative_to(check_project.ROOT)),
                )

    def test_public_activation_module_only_verifies(self):
        """公开客户端保留验签，不能重新承载签发函数或私钥类型。"""
        path = check_project.ROOT / "licensing/activation.py"
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        function_names = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        self.assertIn("verify_activation_code", function_names)
        self.assertNotIn("generate_activation_code", function_names)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "rsa":
                self.assertNotIn(node.attr, {"sign", "PrivateKey"})
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".", 1)[0] == "rsa":
                self.assertTrue({"sign", "PrivateKey"}.isdisjoint(alias.name for alias in node.names))


if __name__ == "__main__":
    unittest.main()
