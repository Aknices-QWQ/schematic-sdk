import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from schematic.native import NativeAdapter
from schematic.project import Page, Project


class SourceValidationTests(unittest.TestCase):
    def test_page_validates_its_own_persisted_source(self):
        project = Project.__new__(Project)
        source = Path("test-project/sch/Power/P1.esch2")
        project.pages = {"page-a": {"scope": "page-a", "path": source}}
        project.adapter = Mock()
        result = {"ok": False, "summary": {"error": 1}, "problems": [{"code": "BAD_SOURCE"}]}
        project.adapter.validate_source.return_value = result

        self.assertEqual(result, Page(project, "page-a").validate_source())
        project.adapter.validate_source.assert_called_once_with(source)

    @patch("schematic.native._command")
    def test_adapter_runs_strict_official_file_validator(self, command):
        path = Path("test-project/sch/Power/P1.esch2")
        adapter = NativeAdapter("unused", executable="lceda-pro")
        command.return_value = {"ok": True, "summary": {"error": 0, "warning": 1}}

        self.assertEqual(command.return_value, adapter.validate_source(path))
        command.assert_called_once_with(["lceda-pro", "format", "validate", "--file", str(path)], timeout=120)
