import unittest
from unittest.mock import Mock

from schematic.identity import IdentityMap
from schematic.project import Pin, Project
from schematic.state import State


class PinTests(unittest.TestCase):
    def setUp(self):
        self.project = Project.__new__(Project)
        self.project.project_id = "project-a"
        self.project.pages = {"scope-a": {"scope": "scope-a", "id": "page-a", "name": "P1",
                                           "schematic": "Power"}}
        self.project.identity = IdentityMap()
        self.project.current = State()
        self.project.adapter = Mock()
        self.project.refresh = Mock()
        self.project.save = Mock()
        self.project.history = []
        self.project.revision = "rev-a"
        self.component_id = self.project.current.add("component", data={"page": "page-a", "scope": "scope-a"},
                                                     metadata={"native_id": "component-a"})
        self.pin_id = self.project.current.add("pin", data={"page": "page-a", "parent": self.component_id},
                                               metadata={"native_id": "component-a-e4"})
        self.pin = Pin(self.project, self.pin_id)

    def test_no_connect_uses_pin_and_parent_primitive_ids(self):
        self.project.adapter.invoke.return_value = {"primitiveId": "component-a", "pinId": "component-a-e4",
                                                    "noConnect": True}

        result = self.pin.set_no_connect()

        self.assertTrue(result["noConnect"])
        self.project.adapter.invoke.assert_called_once_with({
            "action": "pin_no_connect", "projectId": "project-a", "schematic": "Power", "page": "P1",
            "primitiveId": "component-a", "pinId": "component-a-e4", "noConnect": True,
        })
        self.project.refresh.assert_called_once_with()

    def test_no_connect_rejects_a_pin_from_another_project(self):
        other = Pin(Project.__new__(Project), self.pin_id)
        with self.assertRaisesRegex(ValueError, "same project"):
            self.project.set_no_connect(other)
        self.project.adapter.invoke.assert_not_called()
