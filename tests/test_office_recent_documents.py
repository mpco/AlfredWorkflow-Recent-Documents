# 代码目的：验证 Office 最近文件记录读取的回归场景。
#
# 代码逻辑：
# 1. 在临时目录创建 Office plist 和测试文件。
# 2. 运行 Alfred 的 Python 脚本入口，核对 JSON 文件列表和错误输出。
#
# 必需输入：Python 3 与仓库内的 main.py。
# 预期输出：unittest 测试结果。

import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest


MAIN_SCRIPT = Path(__file__).resolve().parents[1] / "main.py"


class OfficeRecentDocumentsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()
        self.document = self.directory / "中文 + #.docx"
        self.document.touch()

    def run_filter(self, *inputs):
        result = subprocess.run(
            [sys.executable, "-B", "-O", str(MAIN_SCRIPT), *map(str, inputs)],
            cwd=self.directory,
            env=dict(os.environ, ExcludedFiles="", ExcludedFolders=""),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        items = json.loads(result.stdout)["items"]
        return [item["arg"] for item in items if item.get("type") == "file"], result.stderr

    def test_only_absolute_file_paths_are_listed(self):
        relative_document = self.directory / "relative.docx"
        relative_document.touch()
        urls = [self.document.as_uri(), "file:relative.docx"]
        record = self.directory / "office.securebookmarks.plist"

        for fmt, data in ((plistlib.FMT_XML, urls), (plistlib.FMT_BINARY, dict.fromkeys(urls, {}))):
            with self.subTest(fmt=fmt):
                record.write_bytes(plistlib.dumps(data, fmt=fmt))
                paths, stderr = self.run_filter(record)
                self.assertEqual(paths, [str(self.document)])
                self.assertEqual(stderr, "")

    def test_truncated_xml_is_skipped_and_later_input_is_read(self):
        truncated = self.directory / "truncated.securebookmarks.plist"
        truncated.write_bytes(b'<?xml version="1.0"?><plist version="1.0"><array><string>')
        valid = self.directory / "valid.securebookmarks.plist"
        valid.write_bytes(plistlib.dumps([self.document.as_uri()]))

        paths, stderr = self.run_filter(truncated, valid)
        self.assertEqual(paths, [str(self.document)])
        self.assertIn("#ERROR:", stderr)
