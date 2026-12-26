import unittest
from unittest.mock import Mock

from schematic.identity import IdentityMap
from schematic.project import Page, Project
from schematic.state import State


class GraphicTests(unittest.TestCase):
    def setUp(self):
        self.project = Project.__new__(Project)
        self.project.pages = {"page-a": {"scope": "page-a", "id": "a", "name": "P1", "schematic": "Power"}}
        self.project.identity = IdentityMap()
        self.project.current = State()
        self.project.adapter = Mock()
        self.project.project_id = "project-a"
        self.page = Page(self.project, "page-a")

    def test_add_rectangle_uses_real_source_api_with_page_identity(self):
        self.project.adapter.invoke.return_value = {"primitiveId": "rectangle-a"}

        result = self.page.add_rectangle(at=(100, 200), width=400, height=300)

        self.assertEqual({"primitiveId": "rectangle-a"}, result)
        self.project.adapter.invoke.assert_called_once_with({
            "action": "rectangle", "projectId": "project-a", "schematic": "Power", "page": "P1",
            "x": 100, "y": 200, "width": 400, "height": 300, "rotation": 0,
        })

    def test_add_rectangle_rejects_nonpositive_dimensions_before_eda_write(self):
        for width, height in ((0, 20), (20, 0), (-10, 20), (20, -10)):
            with self.subTest(width=width, height=height):
                with self.assertRaisesRegex(ValueError, "positive"):
                    self.page.add_rectangle(at=(100, 200), width=width, height=height)
        self.project.adapter.invoke.assert_not_called()

    def test_highlight_nets_cross_probes_the_selected_page(self):
        self.project.adapter.invoke.return_value = True

        self.assertTrue(self.page.highlight_nets("SDA", "SCL", select=True))
        self.project.adapter.invoke.assert_called_once_with({
            "action": "highlight_nets", "projectId": "project-a", "pageUuid": "page-a",
            "schematic": "Power", "page": "P1", "nets": ["SDA", "SCL"], "select": True,
        })

    def test_highlight_nets_rejects_empty_requests(self):
        with self.assertRaises(ValueError):
            self.page.highlight_nets(" ")
        self.project.adapter.invoke.assert_not_called()
