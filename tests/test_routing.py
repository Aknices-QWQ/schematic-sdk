import unittest
from unittest.mock import Mock

from schematic.identity import IdentityMap, Observation
from schematic.project import Page, Pin, Project, _segment_key
from schematic.state import Entity, State


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.project = Project.__new__(Project)
        self.project.pages = {"page-a": {"scope": "page-a", "id": "a", "name": "P1", "schematic": "S1"}}
        self.project.identity = IdentityMap()
        self.project.current = State()
        self.project.adapter = Mock()
        self.project.refresh = Mock()
        self.page = Page(self.project, "page-a")

    def test_coordinate_routes_require_an_explicit_page(self):
        with self.assertRaisesRegex(ValueError, "page is required"):
            self.project.trace((0, 0), (10, 0))
        self.project.adapter.invoke.assert_not_called()

    def test_diagonal_routes_fail_before_mutation(self):
        with self.assertRaisesRegex(ValueError, "orthogonal"):
            self.page.trace((0, 0), (10, 10))
        self.project.adapter.invoke.assert_not_called()
        self.assertFalse(self.project.identity.records)

    def test_readback_compares_segments_independent_of_direction_and_order(self):
        self.assertEqual(_segment_key([[0, 0, 10, 0], [10, 0, 20, 0]]),
                         _segment_key([[20, 0, 10, 0], [10, 0, 0, 0]]))
        self.assertNotEqual(_segment_key([[0, 0, 20, 0]]),
                            _segment_key([[0, 0, 10, 0], [10, 0, 20, 0]]))

    def test_symbol_center_accounts_for_mirror_and_rotation(self):
        self.project.resolve_device = Mock(return_value={"geometry": {"bodyBBox": {
            "minX": 0, "minY": -5, "maxX": 20, "maxY": 5}}})
        self.project.add = Mock(return_value="component")
        self.page.add_centered("part", center=(100, 100), rotation=90, mirror=True)
        self.project.add.assert_called_once()
        args = self.project.add.call_args.kwargs
        self.assertAlmostEqual(args["at"][0], 100)
        self.assertAlmostEqual(args["at"][1], 110)

    def test_bus_creates_separate_wires_between_each_junction(self):
        self.project.trace = Mock(side_effect=["first", "second"])
        wires = self.page.bus((10, 0), (10, 10), (20, 10), net="GND")
        self.assertEqual(["first", "second"], wires)
        self.assertEqual([((10, 0), (10, 10)), ((10, 10), (20, 10))],
                         [call.args[:2] for call in self.project.trace.call_args_list])
        self.assertTrue(all(call.kwargs["page"].scope == self.page.scope
                            for call in self.project.trace.call_args_list))

    def test_bus_requires_two_junctions(self):
        self.project.trace = Mock()
        with self.assertRaisesRegex(ValueError, "at least two"):
            self.page.bus((0, 0))
        self.project.trace.assert_not_called()

    def test_bus_requires_a_shared_net_name(self):
        self.project.trace = Mock()
        with self.assertRaisesRegex(ValueError, "explicit net name"):
            self.page.bus((0, 0), (0, 10))
        self.project.trace.assert_not_called()

    def test_connected_trace_sends_one_unnamed_wire_group_with_split_junction(self):
        self.project.project_id = "project"
        self.project.adapter.invoke.return_value = {"wire": {"primitiveId": "wire-a"}}
        segments = [[0, 0, 10, 0], [10, 0, 20, 0], [10, 10, 10, 0]]
        stable = self.project.identity.register()
        self.project.identity.bind(stable, Observation("page-a/wire-a", "page-a", "wire"))
        self.project.current.objects[stable] = Entity("wire", data={"net": ""}, geometry={"segments": segments})
        self.project._record = Mock()
        self.project.save = Mock()

        wire = self.page.trace_connected(((0, 0), (10, 0), (20, 0)), ((10, 10), (10, 0)))

        self.assertEqual(stable, wire.id)
        self.project.adapter.invoke.assert_called_once_with({
            "action": "wire", "projectId": "project", "schematic": "S1", "page": "P1", "net": None,
            "line": [[0, 0, 10, 0, 20, 0], [10, 10, 10, 0]],
        })

    def test_connected_trace_requires_an_explicit_shared_vertex(self):
        with self.assertRaisesRegex(ValueError, "shared vertices"):
            self.page.trace_connected(((0, 0), (20, 0)), ((10, 10), (10, 0)))
        self.project.adapter.invoke.assert_not_called()

    def test_connected_trace_can_infer_the_page_from_a_pin_on_a_later_path(self):
        pin_id = self.project.current.add("pin", data={"page": "a"}, geometry={"x": 10, "y": 10})
        self.project._write_wire = Mock()
        self.project.trace_connected(((0, 0), (10, 0)), ((10, 0), Pin(self.project, pin_id)))
        self.project._write_wire.assert_called_once_with(
            self.page.info, [[(0, 0), (10, 0)], [(10, 0), (10, 10)]], None)
