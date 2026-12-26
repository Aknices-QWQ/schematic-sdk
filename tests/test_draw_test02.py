import unittest
import xml.etree.ElementTree as ET

from tools.draw_test02 import (
    EXPECTED_NETS,
    EN_LABEL_LEAD,
    GROUND_LANE_OFFSETS,
    GROUP_GAP,
    GROUND_COMPONENT_PINS,
    INPUT_HEADER,
    LDO,
    OUTPUT_HEADER,
    RESISTOR_10K,
    REFERENCE_OFFSETS,
    TEST_POINTS,
    UNNAMED_NETS,
    route_length,
    svg_en_label,
    vertical_route_length,
)


class Test02LayoutTests(unittest.TestCase):
    def test_real_parts_and_test_points_are_preserved(self):
        self.assertEqual("C51118", LDO)
        self.assertEqual("C124376", INPUT_HEADER)
        self.assertEqual("C492401", OUTPUT_HEADER)
        self.assertEqual("C25804", RESISTOR_10K)
        self.assertEqual(("C2906765", "C238130"), TEST_POINTS)

    def test_original_designators_and_electrical_contract_are_preserved(self):
        self.assertEqual({("J1", "3"), ("U1", "3"), ("R1", "2")},
                         set(EXPECTED_NETS["EN"]))
        self.assertEqual({("J1", "2"), ("C1", "2"), ("U1", "2"), ("R1", "1"),
                          ("C2", "2"), ("LED1", "2"), ("J2", "2")},
                         set(GROUND_COMPONENT_PINS))
        self.assertEqual({"LED_A": [("R2", "2"), ("LED1", "1")]}, UNNAMED_NETS)

    def test_indicator_is_a_compact_composite_branch(self):
        self.assertEqual(15, GROUP_GAP)
        self.assertEqual([("R2", "2"), ("LED1", "1")], UNNAMED_NETS["LED_A"])

    def test_reference_layout_uses_fixed_offsets_instead_of_lane_packing(self):
        self.assertEqual((-300, -10), REFERENCE_OFFSETS["J1"])
        self.assertEqual((-190, -70), REFERENCE_OFFSETS["C1"])
        self.assertEqual((-80, -65), REFERENCE_OFFSETS["R1"])
        self.assertEqual((95, -30), REFERENCE_OFFSETS["C2"])
        self.assertEqual((160, -5), REFERENCE_OFFSETS["R2.1"])
        self.assertEqual((275, -5), REFERENCE_OFFSETS["J2"])
        self.assertEqual({"J1.2": -225, "U1.2": -150, "J2.2": 230}, GROUND_LANE_OFFSETS)
        self.assertEqual(30, EN_LABEL_LEAD)

    def test_native_svg_uses_flipped_y_axis_and_rotation_for_vertical_en(self):
        label = ET.fromstring('<text xmlns="http://www.w3.org/2000/svg" x="475" y="-375" '
                              'transform="rotate(-90, 475, -375)" style="font-size:7px">EN</text>')
        labels = {"vertical-en": label}
        primitive = {"primitiveId": "vertical-en"}
        bounds = svg_en_label(labels, primitive, (475, 375), 90)
        self.assertEqual(375, bounds["minY"])
        self.assertEqual(475, bounds["maxX"])
        label.set("transform", "rotate(90, 475, -375)")
        with self.assertRaises(RuntimeError):
            svg_en_label(labels, primitive, (475, 375), 90)

    def test_route_metrics_use_actual_orthogonal_segment_lengths(self):
        segments = [(10, 20, 10, 35), (10, 35, 40, 35), (40, 35, 40, 50)]
        self.assertEqual(60, route_length(segments))
        self.assertEqual(30, vertical_route_length(segments))

    def test_nc_pin_remains_outside_all_electrical_networks(self):
        members = {pin for pins in (*EXPECTED_NETS.values(), *UNNAMED_NETS.values()) for pin in pins}
        self.assertNotIn(("U1", "4"), members)


if __name__ == "__main__":
    unittest.main()
