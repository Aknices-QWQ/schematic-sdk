import unittest
from unittest.mock import Mock

from schematic import Project
from schematic.layout import Layout, plan_compaction


class CompactLayoutTests(unittest.TestCase):
    def make_layout(self):
        project = Project.__new__(Project)
        geometry = {
            "C": {"minX": -10, "minY": -20, "maxX": 10, "maxY": 20},
            "R": {"minX": -10, "minY": -15, "maxX": 10, "maxY": 15},
            "D": {"minX": -10, "minY": -20, "maxX": 10, "maxY": 20},
            "U": {"minX": -40, "minY": -20, "maxX": 40, "maxY": 20},
        }
        pins = {"U": [{"pinNumber": "1", "pinName": "VIN", "x": -50, "y": 0},
                      {"pinNumber": "2", "pinName": "GND", "x": -50, "y": -10}],
                "C": [{"pinNumber": "1", "pinName": "1", "x": 0, "y": 25, "side": "top"},
                      {"pinNumber": "2", "pinName": "2", "x": 0, "y": -25, "side": "bottom"}],
                "R": [{"pinNumber": "1", "pinName": "1", "x": 0, "y": 20},
                      {"pinNumber": "2", "pinName": "2", "x": 0, "y": -20}],
                "D": [{"pinNumber": "1", "pinName": "A", "x": 0, "y": 25},
                      {"pinNumber": "2", "pinName": "K", "x": 0, "y": -25}]}
        project.resolve_device = lambda sku: {
            "geometry": {"bodyBBox": geometry[sku], "pins": pins.get(sku, [])}}
        return Layout(project, grid=5)

    def test_project_plans_using_real_symbol_bounds_without_writing(self):
        project = Project.__new__(Project)
        project.resolve_device = Mock(return_value={"geometry": {"bodyBBox": {
            "minX": -10, "minY": -5, "maxX": 10, "maxY": 5}}})
        project.adapter = Mock()
        parts = {"J1": {"lcsc": "C1", "at": (0, 0)},
                 "U1": {"lcsc": "C2", "at": (100, 0)}}

        result = project.plan_layout(parts, center=(0, 0), grid=10)

        self.assertEqual({"J1": [0, 0], "U1": [80, 0]}, result["positions"])
        self.assertEqual(120, result["bounds_before"]["maxX"] - result["bounds_before"]["minX"])
        self.assertEqual(100, result["bounds_after"]["maxX"] - result["bounds_after"]["minX"])
        self.assertEqual((100, 0), parts["U1"]["at"])
        project.adapter.invoke.assert_not_called()

    def test_compression_relaxes_to_avoid_real_body_collision(self):
        box = {"minX": -20, "minY": -5, "maxX": 20, "maxY": 5}
        parts = {"J1": ({"x": 0, "y": 0}, box), "U1": ({"x": 50, "y": 0}, box)}

        result = plan_compaction(parts, center=(25, 0), scale_x=0.5, scale_y=0.7, grid=1)

        self.assertEqual(0.8, result["applied_scale"]["x"])
        self.assertEqual({"J1": [5, 0], "U1": [45, 0]}, result["positions"])

    def test_rotated_and_mirrored_bounds_are_respected(self):
        box = {"minX": 0, "minY": -5, "maxX": 20, "maxY": 5}
        parts = {"J1": ({"x": 20, "y": 20, "rotation": 90, "mirror": True}, box)}

        result = plan_compaction(parts, center=(20, 20))

        self.assertEqual({"minX": 15, "minY": 0, "maxX": 25, "maxY": 20}, result["bounds_after"])

    def test_vertical_group_keeps_compact_spacing_and_aligns_as_one_body(self):
        layout = self.make_layout()
        cap_a = layout.component("C1", "C")
        pullup = layout.component("R1", "R")
        cap_b = layout.component("C2", "C")
        resistor = layout.component("R2", "R")
        led = layout.component("LED1", "D")
        layout.component("U1", "U")
        indicator = layout.group([resistor, led], direction="vertical", gap=15)
        main = layout.baseline("main", axis="y", through=layout.pin("U1", "VIN"))
        passives = [cap_a, pullup, cap_b, indicator]
        branch = layout.baseline("passive", axis="y", below=main,
                                 from_items=[layout["U1"]], align_items=passives, gap=20)

        layout.align(passives, axis="y", anchor="body_center", baseline=branch)

        centers = [item.center[1] for item in passives]
        self.assertEqual([centers[0]] * 4, centers)
        member_centers = [resistor.center[1], led.center[1]]
        self.assertNotEqual(member_centers[0], member_centers[1])
        self.assertEqual(15, indicator.internal_spacing)
        self.assertEqual(indicator.center[1], branch.value)
        self.assertEqual(0, layout["U1"].center[0])

    def test_vertical_branch_aligns_connected_pin_endpoints_and_nested_groups(self):
        layout = self.make_layout()
        resistor = layout.component("R2", "R")
        led = layout.component("LED1", "D")
        core = layout.component("U1", "U")
        branch = layout.branch(start=layout.pin("U1", "VIN"),
                               components=[resistor, led], end="GND", direction="down", gap=5,
                               connections=[(layout.pin("R2", "2"), layout.pin("LED1", "A"))], wire_gap=12)
        wrapper = layout.group([branch], direction="horizontal", gap=0)

        self.assertEqual(resistor.pin(2).position[0], led.pin("A").position[0])
        self.assertEqual(12, resistor.pin(2).position[1] - led.pin("A").position[1])
        self.assertEqual(5, branch.internal_spacing)
        self.assertEqual(["R2", "LED1"], [item.ref for item in wrapper.components])
        self.assertEqual(112, branch.minimum_height)
        self.assertEqual(0, core.center[0])

    def test_ground_baseline_uses_lowest_pin_row_and_aligns_each_flag_anchor(self):
        layout = self.make_layout()
        core = layout.component("U1", "U")
        cap = layout.component("C1", "C")
        main = layout.baseline("main", axis="y", through=layout.pin("U1", "VIN"))
        layout.align([layout.pin("U1", "VIN"), layout.pin("C1", "1")],
                     axis="y", anchor="point", baseline=main)
        ground = layout.baseline("ground", axis="y", below=main,
                                 from_items=[layout.pin("C1", "2"), layout.pin("U1", "GND")], gap=20)

        self.assertLess(ground.value, layout.pin("C1", "2").position[1])
        self.assertLess(ground.value, layout.pin("U1", "GND").position[1])
        self.assertEqual(20, min(layout.pin("C1", "2").position[1],
                                 layout.pin("U1", "GND").position[1]) - ground.value)

    def test_distribution_uses_body_edges_and_balances_outer_space(self):
        layout = self.make_layout()
        caps = [layout.component("C1", "C"), layout.component("R1", "R"),
                layout.component("C2", "C")]

        layout.distribute(caps, axis="x", gap=30)

        boxes = [item.body_bbox for item in caps]
        self.assertEqual(30, boxes[1]["minX"] - boxes[0]["maxX"])
        self.assertEqual(30, boxes[2]["minX"] - boxes[1]["maxX"])
        self.assertAlmostEqual(0, (boxes[0]["minX"] + boxes[-1]["maxX"]) / 2)

    def test_pair_around_core_uses_visual_edges_and_keeps_centers_symmetric(self):
        layout = self.make_layout()
        core = layout.component("U1", "U")
        left = layout.component("C1", "C", rotation=270, visual_margin=(20, 0, 0, 0))
        right = layout.component("C2", "C", rotation=270, visual_margin=(0, 0, 20, 0))

        layout.pair_around(left, right, around=core, gap=30)

        self.assertAlmostEqual(0, left.center[0] + right.center[0] - 2 * core.center[0])
        self.assertGreaterEqual(core.visual_bbox["minX"] - left.visual_bbox["maxX"], 30)
        self.assertGreaterEqual(right.visual_bbox["minX"] - core.visual_bbox["maxX"], 30)

    def test_baselines_follow_their_live_geometry_source(self):
        layout = self.make_layout()
        core = layout.component("U1", "U")
        baseline = layout.baseline("main", axis="y", through=layout.pin("U1", "VIN"))
        before = baseline.value
        core.shift(dy=25)

        self.assertEqual(before + 25, baseline.value)

    def test_horizontal_group_uses_pins_on_nested_members_and_moves_rigidly(self):
        layout = self.make_layout()
        first, second, third = [layout.component(ref, "C", rotation=270) for ref in ("A", "B", "C")]
        inner = layout.group([second, third], direction="horizontal", gap=5,
                             connections=[(second.pin(1), third.pin(2))], wire_gap=10)
        outer = layout.group([first, inner], direction="horizontal", gap=5,
                             cross_anchors=[first.pin(1), second.pin(2)],
                             connections=[(first.pin(1), second.pin(2))], wire_gap=10)
        layout.align([third.pin(1)], axis="y", anchor="point", value=35, on_grid=True)
        self.assertEqual([35] * 3, [part.center[1] for part in outer.components])
        for left, right in ((first, second), (second, third)):
            self.assertEqual(10, right.pin(2).position[0] - left.pin(1).position[0])
        self.assertEqual([], layout.solve()["collisions"])

    def test_grid_lanes_preserve_clearance_and_nested_symmetry(self):
        layout = self.make_layout()
        left, right, outer_left, outer_right = [layout.component(ref, "C", visual_margin=(0, 0, 7, 0))
                                                for ref in ("A", "B", "C", "D")]
        core = layout.component("U1", "U")
        lane = layout.lane("drop", width=12)
        items = [outer_left, left, lane, core, right, outer_right]
        layout.allocate_lanes(items, center=core, gap=10,
                              symmetric_pairs=[(left, right), (outer_left, outer_right)], on_grid=True)
        self.assertEqual([0] * len(items), [item.x % 5 for item in items])
        self.assertEqual(0, left.center[0] + right.center[0] - 2 * core.center[0])
        self.assertEqual(0, outer_left.center[0] + outer_right.center[0] - 2 * core.center[0])
        for first, last in zip(items, items[1:]):
            self.assertGreaterEqual(last.visual_bbox["minX"] - first.visual_bbox["maxX"], 10)

    def test_ground_row_honors_pin_direction_and_reserved_lane(self):
        layout = self.make_layout()
        down = layout.component("A", "C")
        side = layout.component("B", "C", rotation=270)
        lane = layout.lane("ground drop")
        lane.shift(dx=50)
        ground = layout.baseline("ground", axis="y", value=-45)
        routes = layout.ground_row([down.pin(2), side.pin(1)], baseline=ground, lanes={"B.1": lane})
        self.assertEqual([[0, -45]], routes["routes"]["A.2"]["via"])
        self.assertEqual([[50, 0], [50, -45]], routes["routes"]["B.1"]["via"])

    def test_relative_visual_baseline_reserves_asymmetric_text_overhang(self):
        layout = self.make_layout()
        part = layout.component("A", "C", visual_margin=(0, 0, 0, 30))
        main = layout.baseline("main", axis="y", value=0)
        below = layout.baseline("lower", axis="y", below=main, align_items=iter([part]), gap=10, extent="visual")
        layout.align_y(part, baseline=below)
        self.assertEqual(-10, part.visual_bbox["maxY"])
        self.assertEqual(-60, below.value)

    def test_center_between_balances_visual_clearance_for_a_composite_on_grid(self):
        layout = self.make_layout()
        left = layout.component("C1", "C", visual_margin=(0, 0, 20, 0))
        first = layout.component("R1", "R")
        second = layout.component("LED1", "D")
        right = layout.component("C2", "C", visual_margin=(20, 0, 0, 0))
        layout.place(left, at=(0, 0))
        group = layout.group([first, second], direction="horizontal", gap=10)
        layout.place(group, at=(100, 0))
        layout.place(right, at=(250, 0))

        clearances = layout.center_between(group, first=left, second=right, gap=15, on_grid=True)

        self.assertEqual((group.visual_bbox["minX"] - left.visual_bbox["maxX"],
                          right.visual_bbox["minX"] - group.visual_bbox["maxX"]), clearances)
        self.assertLessEqual(abs(clearances[0] - clearances[1]), layout.grid)
        self.assertGreaterEqual(min(clearances), 15)
        self.assertEqual(0, first.x % layout.grid)
        self.assertEqual(0, second.x % layout.grid)

    def test_center_between_rejects_an_interval_that_cannot_fit(self):
        layout = self.make_layout()
        left, middle, right = [layout.component(ref, "U") for ref in ("A", "B", "C")]
        layout.place(left, at=(0, 0))
        layout.place(middle, at=(100, 0))
        layout.place(right, at=(200, 0))

        with self.assertRaisesRegex(ValueError, "cannot fit"):
            layout.center_between(middle, first=left, second=right, gap=30)

    def test_flank_can_match_a_visual_edge_gap_without_leaving_the_grid(self):
        layout = self.make_layout()
        reference = layout.component("J1", "R", visual_margin=(0, 0, 8, 0))
        reference_next = layout.component("C1", "C", visual_margin=(8, 0, 0, 0))
        core = layout.component("U1", "U")
        target = layout.component("R1", "R", visual_margin=(0, 0, 8, 0))
        layout.place(reference, at=(-100, 0))
        layout.place(reference_next, at=(-50, 0))
        layout.place(core, at=(100, 0))
        layout.place(target, at=(0, 0))
        reference_gap = reference_next.visual_bbox["minX"] - reference.visual_bbox["maxX"]

        layout.flank([target], around=core, side="left", gap=reference_gap,
                     extent="visual", on_grid=True)

        actual_gap = core.visual_bbox["minX"] - target.visual_bbox["maxX"]
        self.assertLessEqual(abs(actual_gap - reference_gap), layout.grid)
        self.assertEqual(0, target.x % layout.grid)
