import unittest
from unittest.mock import Mock

from schematic.identity import IdentityMap
from schematic.project import Page, Pin, Project
from schematic.state import Entity, State


class PinConnectionTests(unittest.TestCase):
    def setUp(self):
        self.project = Project.__new__(Project)
        self.project.pages = {
            "scope-a": {"scope": "scope-a", "id": "page-id", "name": "P1", "schematic": "Power"}}
        self.project.identity = IdentityMap()
        self.project.current = State()
        self.project.refresh = Mock()
        self.project.add_net_label = Mock(return_value={"primitiveId": "label-a"})
        self.project.add_net_flag = Mock(return_value={"primitiveId": "ground-a", "pins": [
            {"pinId": "pin-ground", "x": 20, "y": 20}]})
        self.project.trace = Mock()
        self.page = Page(self.project, "scope-a")
        self.component = self.project.current.add(
            "component", data={"ref": "J1", "page": "page-id", "scope": "scope-a"},
            links={"page": ["page-id"]}, metadata={"native_id": "component-native"})
        self.pin_id = self.project.current.add(
            "pin", data={"number": "3", "name": "EN", "parent": self.component, "page": "page-id"},
            geometry={"x": 20, "y": 30, "side": "bottom"}, links={"component": [self.component]})

    def test_label_uses_the_pin_coordinate_and_page(self):
        result = self.page.label(Pin(self.project, self.pin_id), "EN")

        self.assertEqual({"primitiveId": "label-a"}, result)
        call = self.project.add_net_label.call_args
        self.assertEqual("EN", call.args[0])
        self.assertEqual("scope-a", call.kwargs["page"].scope)
        self.assertEqual((20, 30), call.kwargs["at"])
        self.assertEqual({"rotation": 0, "mirror": False},
                         {key: call.kwargs[key] for key in ("rotation", "mirror")})

    def test_ground_routes_a_short_stub_and_verifies_the_symbol_lands_on_it(self):
        pin = Pin(self.project, self.pin_id)
        result = self.page.ground(pin)

        self.assertEqual("ground-a", result["primitiveId"])
        self.assertEqual((pin, (20, 20)), self.project.trace.call_args.args)
        call = self.project.add_net_flag.call_args
        self.assertEqual("GND", call.args[0])
        self.assertEqual("scope-a", call.kwargs["page"].scope)
        self.assertEqual((20, 20), call.kwargs["at"])
        self.assertEqual("Ground", call.kwargs["kind"])
        self.assertEqual(0, call.kwargs["rotation"])

    def test_ground_on_a_top_facing_pin_routes_outward_before_the_flag(self):
        pin = Pin(self.project, self.pin_id)
        self.project.current.objects[self.pin_id].geometry["side"] = "top"
        self.project.add_net_flag.return_value = {"primitiveId": "ground-top", "pins": [
            {"pinId": "pin-ground", "x": 20, "y": 40}]}

        result = self.page.ground(pin)

        self.assertEqual("ground-top", result["primitiveId"])
        self.assertEqual((pin, (20, 40)), self.project.trace.call_args.args)
        self.assertEqual((20, 40), self.project.add_net_flag.call_args.kwargs["at"])

    def test_pin_from_another_project_is_rejected_before_eda_write(self):
        other = Pin(Project.__new__(Project), self.pin_id)

        with self.assertRaisesRegex(ValueError, "same project"):
            self.page.label(other, "EN")
        self.project.add_net_label.assert_not_called()
