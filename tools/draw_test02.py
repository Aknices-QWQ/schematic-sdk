"""Draw Test 02 using the supplied reference layout without automatic compaction."""

import argparse
import json
import re
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from schematic import Project
from tools.draw_test01 import check_png, package, point, require


LDO = "C51118"
CAPACITOR = "C19666"
RESISTOR_10K, RESISTOR_1K, LED = "C25804", "C21190", "C2286"
INPUT_HEADER, OUTPUT_HEADER = "C124376", "C492401"
TEST_POINTS = ("C2906765", "C238130")
TITLE = "02  |  5 V TO 3.3 V LDO"
ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"
DEFAULT_OUTPUT = ARTIFACTS / "test-02-reference-layout-verified"
BEFORE = ARTIFACTS / "test-02-aesthetic-layout"
GRID, TEST_LEAD, GROUP_GAP = 5, 10, 15
GROUND_LANE_WIDTH = 20
EN_LABEL_LEAD, EN_GROUND_CLEARANCE = 30, 25
CAPACITOR_RAIL_STUB = 2 * GRID
REFERENCE_OFFSETS = {
    "J1": (-300, -10),
    "C1": (-190, -70),
    "R1": (-80, -65),
    "C2": (95, -30),
    "R2.1": (160, -5),
    "J2": (275, -5),
}
GROUND_LANE_OFFSETS = {"J1.2": -225, "U1.2": -150, "J2.2": 230}
GROUND_COMPONENT_PINS = (("J1", "2"), ("C1", "2"), ("U1", "2"), ("R1", "1"),
                         ("C2", "2"), ("LED1", "2"), ("J2", "2"))
EXPECTED_NETS = {
    "VCC_5V": [("J1", "1"), ("U1", "1"), ("C1", "1"), ("TP1", "1")],
    "VCC_3V3": [("U1", "5"), ("J2", "1"), ("C2", "1"), ("R2", "1"), ("TP2", "1")],
    "GND": list(GROUND_COMPONENT_PINS),
    "EN": [("J1", "3"), ("U1", "3"), ("R1", "2")],
}
UNNAMED_NETS = {"LED_A": [("R2", "2"), ("LED1", "1")]}


def add_component_plan(layout):
    parts = {
        "J1": layout.component("J1", INPUT_HEADER, mirror=True,
                                visual_text={"bottom": ["J1", "B-2100S03P-A110"]}),
        "U1": layout.component("U1", LDO, visual_text={
            "top": ["U1"], "bottom": ["AP2112K-3.3TRG1"]}),
        "J2": layout.component("J2", OUTPUT_HEADER, visual_text={
            "bottom": ["J2", "PZ254V-11-02P"]}),
        "C1": layout.component("C1", CAPACITOR, rotation=270,
                                visual_text={"right": ["C1", "4.7uF"]}),
        "C2": layout.component("C2", CAPACITOR, rotation=270,
                                visual_text={"right": ["C2", "4.7uF"]}),
        "R1": layout.component("R1", RESISTOR_10K, rotation=90,
                                visual_text={"right": ["R1", "10kΩ"]}),
        "R2": layout.component("R2", RESISTOR_1K, rotation=270,
                                visual_text={"right": ["R2", "1kΩ"]}),
        "LED1": layout.component("LED1", LED, rotation=90,
                                 visual_text={"right": ["LED1", "KT-0603R"]}),
        "TP1": layout.component("TP1", TEST_POINTS[0], rotation=90,
                                visual_text={"right": ["TP1", "5010"]}),
        "TP2": layout.component("TP2", TEST_POINTS[1], rotation=90,
                                visual_text={"right": ["TP2", "5017"]}),
    }
    indicator = layout.branch(
        start=layout.pin("U1", "VOUT"), components=[parts["R2"], parts["LED1"]],
        end="GND", direction="vertical", gap=GROUP_GAP, name="indicator",
        net="VCC_3V3 -> GND", functional_group="output-indicator",
        cross_anchors=[layout.pin("R2", "1"), layout.pin("LED1", "A")],
        connections=[(layout.pin("R2", "2"), layout.pin("LED1", "A"))], wire_gap=GRID)
    return parts, indicator


def plan_layout(project, page):
    layout = project.layout(page, grid=GRID)
    parts, indicator = add_component_plan(layout)
    core = parts["U1"]
    layout.place(core, at=tuple(layout.snap(value) for value in layout.origin), anchor="origin")
    main = layout.baseline("main", axis="y", through=layout.pin("U1", "VIN"))

    # Place against the reference image with deliberate open intervals. Fixed
    # offsets keep this composition independent of any automatic compaction.
    core_x, main_y = core.center[0], main.value
    for ref in ("J1", "C1", "R1", "C2", "J2"):
        dx, dy = REFERENCE_OFFSETS[ref]
        layout.place(parts[ref], at=(core_x + dx, main_y + dy), anchor="body_center")
    indicator_pin = layout.pin("R2", "1")
    dx, dy = REFERENCE_OFFSETS["R2.1"]
    layout.align([indicator_pin], axis="x", anchor="point", value=core_x + dx, on_grid=True)
    layout.align([indicator_pin], axis="y", anchor="point", value=main_y + dy, on_grid=True)

    inlet_ground = layout.lane("input ground", width=GROUND_LANE_WIDTH)
    core_ground = layout.lane("regulator ground", width=GROUND_LANE_WIDTH)
    outlet_ground = layout.lane("output ground", width=GROUND_LANE_WIDTH)
    inlet_ground.x = core_x + GROUND_LANE_OFFSETS["J1.2"]
    core_ground.x = core_x + GROUND_LANE_OFFSETS["U1.2"]
    outlet_ground.x = core_x + GROUND_LANE_OFFSETS["J2.2"]

    layout.align([layout.pin("J1", "1"), layout.pin("U1", "VIN"),
                  layout.pin("U1", "VOUT"), layout.pin("J2", "1")],
                 axis="y", anchor="point", baseline=main)

    testpoint_columns = (("TP1", layout.pin("C1", "1").position[0]),
                         ("TP2", layout.pin("R2", "1").position[0]))
    for ref, column_x in testpoint_columns:
        layout.align([parts[ref]], axis="x", value=column_x, on_grid=True)
    testpoints = [parts["TP1"], parts["TP2"]]
    test_row = layout.baseline("test-point-pins", axis="y", above=main, gap=TEST_LEAD)
    layout.align([item.pin(1) for item in testpoints], axis="y", anchor="point", baseline=test_row)

    passive_row = layout.baseline("input-capacitor-center", axis="y", through=parts["C1"])
    ground_pins = [layout.pin(ref, number) for ref, number in GROUND_COMPONENT_PINS]
    ground_row = layout.baseline("ground-row", axis="y", below=passive_row,
                                 from_items=ground_pins, gap=20)
    ground_lanes = {
        "J1.2": inlet_ground,
        "U1.2": core_ground,
        "J2.2": outlet_ground,
    }
    ground_routes = layout.ground_row(ground_pins, baseline=ground_row, lanes=ground_lanes)
    indicator.end = ground_row
    return layout, parts, indicator, main, passive_row, ground_row, ground_routes


def route_layout(page, parts, main, ground_routes):
    j1, u1, j2 = (parts[ref] for ref in ("J1", "U1", "J2"))
    c1, c2, r1, r2, led, tp1, tp2 = (
        parts[ref] for ref in ("C1", "C2", "R1", "R2", "LED1", "TP1", "TP2"))
    main_y = main.value
    c1_top, c2_top = c1.pin(1), c2.pin(1)
    tp1_pin, tp2_pin = tp1.pin(1), tp2.pin(1)
    input_join = (c1_top.x, main_y)
    output_join = (c2_top.x, main_y)
    inlet_ground_x = ground_routes["routes"]["J1.2"]["anchor"][0]
    vcc_in = main.at(inlet_ground_x)
    vin_flag, vout_flag = (vcc_in[0], main_y + 20), (output_join[0], main_y + 15)

    vin = page.trace_connected(
        (j1.pin(1), vcc_in, input_join, u1.pin("VIN")),
        (c1_top, input_join), (tp1_pin, input_join), (vcc_in, vin_flag))
    c1_lead_segments = [(*point(c1_top), *input_join)]
    c2_lead_segments = [(*point(c2_top), *output_join)]
    r2_pin = r2.pin(1)
    indicator_join = main.at(r2_pin.x)
    require(tp2_pin.x == indicator_join[0], "TP2 and R2 must share a vertical wire column")
    r2_lead_segments = [(*point(r2_pin), *indicator_join)]
    vout = page.trace_connected(
        (u1.pin("VOUT"), output_join, indicator_join, j2.pin(1)),
        (c2_top, output_join), (output_join, vout_flag),
        (tp2_pin, indicator_join, r2_pin))
    power_flags = [page.add_net_flag(net, at=anchor, kind="Power")
                   for net, anchor in (("VCC_5V", vin_flag), ("VCC_3V3", vout_flag))]

    en_input = j1.pin(3)
    input_end = (en_input.x + 20, en_input.y)
    enable_input = page.trace(en_input, input_end)
    en_core, en_resistor = u1.pin("EN"), r1.pin(2)
    junction = (en_resistor.x, en_core.y)
    en_resistor_point = point(en_resistor)
    en_r1_segments = [(*junction, *en_resistor_point)]
    core_ground_x = ground_routes["routes"]["U1.2"]["anchor"][0]
    label_x = junction[0] - EN_LABEL_LEAD
    label_end = (label_x, en_resistor.y)
    require(label_x - core_ground_x >= EN_GROUND_CLEARANCE,
            "U1 ground drop crowds the EN branch label")
    enable_route = page.trace_connected((en_core, junction, en_resistor),
                                        (junction, (label_x, junction[1]), label_end))
    enable_labels = [page.add_net_label("EN", at=input_end),
                     page.add_net_label("EN", at=label_end, rotation=90)]

    ground_flags = []
    for ref, number in GROUND_COMPONENT_PINS:
        route = ground_routes["routes"][f"{ref}.{number}"]
        ground_flags.append(page.ground(parts[ref].pin(number), via=route["via"]))
    indicator_link = page.trace(r2.pin(2), led.pin("A"))
    no_connect = u1.pin("NC").set_no_connect()

    return {"power_axis_y": main_y,
            "ground_row_y": ground_routes["baseline"],
            "ground_routes": ground_routes["routes"],
            "power_flags": power_flags, "ground_flags": ground_flags,
             "enable_branch": enable_route.segments, "enable_input": enable_input.segments,
             "enable_junction": list(junction), "enable_label_endpoint": list(label_end),
             "enable_input_endpoint": list(input_end),
             "enable_labels": enable_labels,
             "enable_r1_stub": en_r1_segments,
             "rail_to_pin_leads": {"C1.1": c1_lead_segments,
                                   "C2.1": c2_lead_segments,
                                   "R2.1": r2_lead_segments},
             "routes": {"VCC_5V": vin.segments, "VCC_3V3": vout.segments,
                       "LED_A": indicator_link.segments},
            "testpoint_pins": {"TP1": point(tp1_pin), "TP2": point(tp2_pin)},
             "vcc_nodes": {"VCC_5V": list(vcc_in), "VCC_3V3": list(output_join)},
             "no_connect": no_connect}


def add_annotations(page, core_x, main_y):
    left, right = core_x - 340, core_x + 370
    bottom, top = main_y - 140, main_y + 70
    padding = 2 * GRID
    frame = {"minX": left - padding, "maxX": right + padding,
             "minY": bottom - padding, "maxY": top + padding}
    border = page.add_rectangle(at=(left, bottom), width=right - left, height=top - bottom)
    title = page.add_text(TITLE, at=(left + 5, top - 10))
    page.add_text("5 V INPUT", at=(core_x - 280, main_y + 25))
    page.add_text("3.3 V OUTPUT", at=(core_x + 275, main_y + 25))
    return {"title": TITLE, "title_primitive": title, "border": border, "frame": frame}


def route_length(segments):
    return sum(abs(x1 - x2) + abs(y1 - y2) for x1, y1, x2, y2 in segments)


def vertical_route_length(segments):
    return sum(abs(y1 - y2) for x1, y1, x2, y2 in segments if x1 == x2)


def layout_metrics(layout, parts, indicator, main, passive_row, ground_row, wiring):
    branch_centers = {ref: parts[ref].center[1] for ref in ("C1", "R1", "C2")}
    branch_centers["R2+LED1"] = indicator.center[1]
    branch_rows = list(branch_centers.values())
    ground_y = [flag["pins"][0]["y"] for flag in wiring["ground_flags"]]
    testpoint_lengths = {ref: abs(pin[1] - main.value) for ref, pin in wiring["testpoint_pins"].items()}
    symmetry_error = abs((parts["C1"].center[0] + parts["C2"].center[0]) /
                         2 - parts["U1"].center[0])
    result = layout.solve()
    series_length = route_length(wiring["routes"]["LED_A"])
    indicator_gaps = {"left": indicator.visual_bbox["minX"] - parts["C2"].visual_bbox["maxX"],
                      "right": parts["J2"].visual_bbox["minX"] - indicator.visual_bbox["maxX"]}
    en_to_ground = wiring["enable_label_endpoint"][0] - wiring["ground_routes"]["U1.2"]["anchor"][0]
    rail_to_pin_lengths = {name: route_length(segments)
                           for name, segments in wiring["rail_to_pin_leads"].items()}
    rail_to_pin_vertical_lengths = {name: vertical_route_length(segments)
                                   for name, segments in wiring["rail_to_pin_leads"].items()}
    rail_to_visual_clearance = {
        "C1": main.value - parts["C1"].visual_bbox["maxY"],
        "R1": main.value - parts["R1"].visual_bbox["maxY"],
        "C2": main.value - parts["C2"].visual_bbox["maxY"],
        "R2+LED1": main.value - indicator.visual_bbox["maxY"],
    }
    passive_visual_gaps = {
        "C1-R1": parts["R1"].visual_bbox["minX"] - parts["C1"].visual_bbox["maxX"],
        "R1-C2": parts["C2"].visual_bbox["minX"] - parts["R1"].visual_bbox["maxX"],
        "C2-R2+LED1": indicator.visual_bbox["minX"] - parts["C2"].visual_bbox["maxX"],
    }
    comparable_x_gaps = {name: passive_visual_gaps[name] for name in ("C1-R1", "C2-R2+LED1")}
    horizontal_visual_gaps = {
        "J1-C1": parts["C1"].visual_bbox["minX"] - parts["J1"].visual_bbox["maxX"],
        "R1-U1": parts["U1"].visual_bbox["minX"] - parts["R1"].visual_bbox["maxX"],
    }
    testpoint_alignment_errors = {
        "TP1-C1": abs(parts["TP1"].center[0] - parts["C1"].center[0]),
        "TP2-R2+LED1": abs(parts["TP2"].pin(1).position[0] - parts["R2"].pin(1).position[0]),
    }
    outlet_lane_x = wiring["ground_routes"]["J2.2"]["anchor"][0]
    outlet_lane_bounds = {"minX": outlet_lane_x - GROUND_LANE_WIDTH / 2,
                          "maxX": outlet_lane_x + GROUND_LANE_WIDTH / 2}
    outlet_lane_visual_clearances = {
        "indicator_to_lane": outlet_lane_bounds["minX"] - indicator.visual_bbox["maxX"],
        "lane_to_J2": parts["J2"].visual_bbox["minX"] - outlet_lane_bounds["maxX"],
    }
    return {"main_y": main.value, "passive_center_y": passive_row.value,
            "passive_center_spread": max(branch_rows) - min(branch_rows),
            "passive_centers": branch_centers,
            "ground_y_values": ground_y, "ground_baseline_spread": max(ground_y) - min(ground_y),
            "ground_baseline_y": ground_row.value,
            "capacitor_center_symmetry_error": symmetry_error,
            "testpoint_lead_lengths": testpoint_lengths,
            "testpoint_lead_length_difference": abs(testpoint_lengths["TP1"] - testpoint_lengths["TP2"]),
            "testpoint_alignment_errors": testpoint_alignment_errors,
            "indicator_series_wire_length": series_length,
            "indicator_visual_clearance": indicator_gaps,
            "en_label_endpoint_to_u1_ground_lane": en_to_ground,
            "r1_to_u1_center_distance_x": parts["U1"].center[0] - parts["R1"].center[0],
            "passive_visual_gaps": passive_visual_gaps,
            "passive_x_spacing": {
                "visual_edge_gaps": passive_visual_gaps,
                "comparable_pairs": list(comparable_x_gaps),
                "comparable_gap_difference": abs(comparable_x_gaps["C1-R1"] -
                                                  comparable_x_gaps["C2-R2+LED1"]),
                "cross_core_gap": passive_visual_gaps["R1-C2"],
                "cross_core_exclusion": "R1-C2 spans U1 and dedicated EN/GND lanes",
                "placement_grid": GRID,
            },
            "visual_horizontal_spacing": {
                "measured_visual_edge_gaps": horizontal_visual_gaps,
                "measurement": "symbol and estimated visible attribute bounding boxes, edge to edge",
                "layout_policy": "organic spacing; intervals are not forced to match",
            },
            "capacitor_pair_center_y_error": abs(parts["C1"].center[1] - parts["C2"].center[1]),
            "capacitor_to_control_branch_row_offset": abs(
                (parts["C1"].center[1] + parts["C2"].center[1]) / 2 -
                (parts["R1"].center[1] + indicator.center[1]) / 2),
            "rail_to_pin_lead_lengths": rail_to_pin_lengths,
            "rail_to_pin_vertical_lengths": rail_to_pin_vertical_lengths,
            "vcc_rail_stub_lengths": {name: rail_to_pin_lengths[name]
                                      for name in ("C1.1", "C2.1", "R2.1")},
            "vcc_rail_stub_vertical_lengths": {name: rail_to_pin_vertical_lengths[name]
                                               for name in ("C1.1", "C2.1", "R2.1")},
            "vcc_rail_stub_length_difference": max(rail_to_pin_lengths[name]
                                                    for name in ("C1.1", "C2.1", "R2.1")) -
                                               min(rail_to_pin_lengths[name]
                                                   for name in ("C1.1", "C2.1", "R2.1")),
            "vcc_rail_stub_grid_steps": {name: rail_to_pin_lengths[name] / GRID
                                          for name in ("C1.1", "C2.1", "R2.1")},
            "en_r1_stub_length": route_length(wiring["enable_r1_stub"]),
            "en_r1_stub_vertical_length": vertical_route_length(wiring["enable_r1_stub"]),
            "rail_to_visual_clearance": rail_to_visual_clearance,
            "rail_to_visual_clearance_grid_steps": {
                name: value / GRID for name, value in rail_to_visual_clearance.items()},
            "outlet_ground_lane": {"x": outlet_lane_x, "width": GROUND_LANE_WIDTH,
                                   "bounds": outlet_lane_bounds,
                                   "visual_clearances": outlet_lane_visual_clearances,
                                   "minimum_visual_clearance": min(outlet_lane_visual_clearances.values())},
            "enable_branch_is_direct": len(wiring["enable_branch"]) == 3,
            "indicator_group": result["groups"][0],
            "visual_collision_pairs": result["collisions"],
            "baselines": result["baselines"],
            "body_bounds": result["body_bounds"], "visual_bounds": result["visual_bounds"],
            "positions": result["positions"]}


def compare_previous(electrical, metrics):
    old_report = BEFORE / "report.json"
    if not old_report.is_file():
        return {"status": "baseline_not_available"}
    old = json.loads(old_report.read_text(encoding="utf-8"))
    previous = old["geometry"]

    def net_membership(snapshot):
        unnamed = set(snapshot["unnamed_net_names"].values())
        return {(None if name in unnamed else name, tuple(sorted(map(tuple, pins))))
                for name, pins in snapshot["actual_nets"].items()}

    matches = net_membership(old["electrical"]) == net_membership(electrical)
    require(matches, "The EDA readback differs from the previous project's readback")
    old_layout, old_wiring = previous["layout"], previous["wiring"]
    old_indicator = old_layout["indicator_group"]["visual_bbox"]
    old_bounds = old_layout["visual_bounds"]
    first_en_segment = old_wiring["enable_branch"][0]
    spacing = {"indicator_visual_clearance": {
                   "left": old_indicator["minX"] - old_bounds["C2"]["maxX"],
                   "right": old_bounds["J2"]["minX"] - old_indicator["maxX"]},
                "en_label_endpoint_to_u1_ground_lane": first_en_segment[0] -
                    old_wiring["ground_routes"]["U1.2"]["anchor"][0],
                "r1_to_u1_center_distance_x": old_layout["positions"]["U1"][0] -
                    old_layout["positions"]["R1"][0],
                 "visual_horizontal_spacing": {
                     "J1-C1": old_bounds["C1"]["minX"] - old_bounds["J1"]["maxX"],
                     "R1-U1": old_bounds["U1"]["minX"] - old_bounds["R1"]["maxX"]},
                 "testpoint_x_positions": {
                     "TP1": old_layout["positions"]["TP1"][0],
                     "TP2": old_layout["positions"]["TP2"][0]},
                 "C1_vcc_lead_length": old_layout["vcc_rail_stub_lengths"]["C1.1"],
                 "C2_vcc_lead_length": old_layout["vcc_rail_stub_lengths"]["C2.1"]}
    return {"baseline": old_report.relative_to(ARTIFACTS.parent).as_posix(),
            "same_eda_pin_membership": matches,
            "before": spacing,
            "after": {"indicator_visual_clearance": metrics["indicator_visual_clearance"],
                      "en_label_endpoint_to_u1_ground_lane": metrics["en_label_endpoint_to_u1_ground_lane"],
                      "r1_to_u1_center_distance_x": metrics["r1_to_u1_center_distance_x"],
                      "visual_horizontal_spacing": metrics["visual_horizontal_spacing"]["measured_visual_edge_gaps"],
                      "testpoint_alignment_errors": metrics["testpoint_alignment_errors"],
                      "C1_vcc_lead_length": metrics["vcc_rail_stub_lengths"]["C1.1"],
                      "C2_vcc_lead_length": metrics["vcc_rail_stub_lengths"]["C2.1"]}}


def svg_en_label(rendered, label, endpoint, rotation):
    node = rendered.get(label["primitiveId"])
    require(node is not None and node.tag.endswith("}text") and
            "".join(node.itertext()).strip() == "EN", "Native EN net label missing from SVG")
    x, y = float(node.get("x")), -float(node.get("y"))
    angle = re.match(r"rotate\(\s*(-?[\d.]+)(?=[\s,)])", node.get("transform", ""))
    svg_rotation = float(angle.group(1)) if angle else 0
    require((x, y) == tuple(endpoint) and svg_rotation % 360 == -rotation % 360,
            f"EN SVG label anchor or rotation differs from the schematic: {(x, y, svg_rotation)}")
    style = node.get("style", "")
    match = re.search(r"font-size:([0-9.]+)px", style)
    font_size = float(match.group(1)) if match else 7.0
    label_width = font_size * 0.62 * len("EN")
    # The editor emits left-bottom anchored text. SVG flips the y axis and the rotation.
    if rotation == 90:
        return {"minX": x - font_size, "maxX": x, "minY": y, "maxY": y + label_width}
    return {"minX": x, "maxX": x + label_width, "minY": y, "maxY": y + font_size}


def check_svg(path, geometry):
    svg = ET.parse(path).getroot()
    rendered = {node.get("id"): node for node in svg.iter() if node.get("id")}
    text = {part.strip() for part in svg.itertext()}
    require({TITLE, "5 V INPUT", "3.3 V OUTPUT", "VCC_5V", "VCC_3V3", "EN"} <= text,
            f"Missing schematic text or power net names: {sorted(text)}")
    require("LED_A" not in text, "Internal LED series wire should have no visible net name")
    border = rendered.get(geometry["module"]["border"]["primitiveId"])
    require(border is not None and border.tag.endswith("}rect"), "Module border missing from EDA SVG")
    flags = [node for node in svg.iter() if node.get("c_partid") == "netflag"]
    expected_pins = {flag["pins"][0]["pinId"] for flag in geometry["power_flags"] + geometry["ground_flags"]}
    rendered_pins = {node.get("id") for flag in flags for node in flag.iter()
                     if node.get("c_partid") == "part_pin"}
    require(len(flags) == 9 and rendered_pins == expected_pins,
            "Power/ground symbols missing from EDA SVG")
    nc = rendered.get(geometry["no_connect"]["pinId"])
    require(nc is not None and nc.get("noconnect") == "1", "NC pin is not marked unconnected in EDA SVG")
    wiring = geometry["wiring"]

    input_label, local_label = wiring["enable_labels"]
    input_box = svg_en_label(rendered, input_label, wiring["enable_input_endpoint"], 0)
    label_box = svg_en_label(rendered, local_label, wiring["enable_label_endpoint"], 90)
    wire_segments = set()
    for node in svg.iter():
        if node.get("c_partid") != "wire" or not node.tag.endswith("}polyline"):
            continue
        coords = [float(value) for value in re.split(r"[\s,]+", node.get("points", "").strip())]
        points = [(x, -y) for x, y in zip(coords[::2], coords[1::2])]
        wire_segments.update(frozenset(segment) for segment in zip(points, points[1:]))

    en_segments = wiring["enable_input"] + wiring["enable_branch"]
    require(all(frozenset((tuple(segment[:2]), tuple(segment[2:]))) in wire_segments
                for segment in en_segments), "EN wire geometry differs from the schematic")
    ground_drops = {ref: [tuple(point) for point in wiring["ground_routes"][ref]["via"]]
                    for ref in ("U1.2", "J1.2")}
    require(all(frozenset(drop) in wire_segments for drop in ground_drops.values()),
            "Expected GND drops are missing from EDA SVG")
    (wire_x, upper_y), (_, lower_y) = ground_drops["U1.2"]
    wire_min_y, wire_max_y = sorted((lower_y, upper_y))
    vertical_overlap = max(0.0, min(label_box["maxY"], wire_max_y) -
                           max(label_box["minY"], wire_min_y))
    glyph_to_wire = label_box["minX"] - wire_x
    glyph_to_lane = glyph_to_wire - GROUND_LANE_WIDTH / 2
    inlet_clearance = ground_drops["J1.2"][0][0] - input_box["maxX"]
    require(min(glyph_to_lane, inlet_clearance) >= GRID,
            "An EN label crowds the adjacent GND drop in the SVG")
    svg_spacing = {
        "local_en_label_text_bbox": label_box,
        "u1_ground_wire_x": wire_x,
        "u1_ground_wire_y": [wire_min_y, wire_max_y],
        "en_label_to_u1_ground_wire_clearance": glyph_to_wire,
        "en_label_to_u1_ground_lane_edge_clearance": glyph_to_lane,
        "en_label_ground_wire_vertical_overlap": vertical_overlap,
        "input_en_label_text_bbox": input_box,
        "input_en_label_to_j1_ground_wire_clearance": inlet_clearance,
        "measurement_method": "native SVG text anchor/font-size envelope against native wire geometry",
    }
    return {"bytes": path.stat().st_size,
            "module_border": {key: float(border.get(key)) for key in ("width", "height")},
            "net_flags": len(flags), "unlabeled_led_link": True, "nc_marked": True,
            "spacing": svg_spacing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="empty artifact directory")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    timings = {}
    stamp = time.time_ns()
    with Project.create(f"Test 02 - 5V to 3V3 LDO - {stamp}",
                        project_name=f"SDK-Test02-LDO-{stamp}",
                        description="AP2112K regulator with shared-baseline global layout") as project:
        page = project.sch("Schematic1/P1")
        print(f"EDA project: {project.manifest}", flush=True)
        stage = time.perf_counter()
        layout, planned, indicator, main_row, passive_row, ground_row, ground_routes = plan_layout(project, page)
        for ref, item in planned.items():
            coords = [(item.x, item.y), *(item.pin(pin["pinNumber"]).position for pin in item.geometry["pins"])]
            require(all(layout.snap(value) == value for pair in coords for value in pair),
                    f"Reference placement leaves {ref} or its pins off-grid")
        timings["global_layout_plan"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        parts = {ref: page.add(lcsc, ref=ref, at=(layout[ref].x, layout[ref].y),
                               rotation=layout[ref].rotation, mirror=layout[ref].mirror, key=ref.lower())
                 for ref, lcsc in (("J1", INPUT_HEADER), ("U1", LDO), ("J2", OUTPUT_HEADER),
                                   ("C1", CAPACITOR), ("C2", CAPACITOR), ("R1", RESISTOR_10K),
                                   ("R2", RESISTOR_1K), ("LED1", LED), ("TP1", TEST_POINTS[0]),
                                   ("TP2", TEST_POINTS[1]))}
        require([parts["U1"].pin(i).name for i in range(1, 6)] == ["VIN", "GND", "EN", "NC", "VOUT"],
                "AP2112K pin mapping does not match the datasheet")
        require(parts["LED1"].pin(1).name == "A" and parts["LED1"].pin(2).name == "K",
                "LED polarity differs from the contract")
        require(parts["R1"].value == "10kΩ" and parts["R2"].value == "1kΩ" and
                parts["C1"].value == parts["C2"].value == "4.7uF",
                "Unexpected passive value read back from EDA")
        require(all(part.properties.get("Footprint") for part in parts.values()),
                "Every placed device must retain its footprint binding")
        for ref, item in planned.items():
            for pin in item.geometry["pins"]:
                number = pin["pinNumber"]
                require(tuple(point(parts[ref].pin(number))) == item.pin(number).position,
                        f"EDA pin readback disagrees with placement plan: {ref}.{number}")
        timings["component_placement_and_readback"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        wiring = route_layout(page, parts, main_row, ground_routes)
        annotations = add_annotations(page, planned["U1"].center[0], main_row.value)
        project.module(TITLE, parts.values(), page=page)
        metrics = layout_metrics(layout, planned, indicator, main_row, passive_row, ground_row, wiring)
        require(metrics["passive_centers"]["R1"] - metrics["passive_centers"]["C1"] ==
                 REFERENCE_OFFSETS["R1"][1] - REFERENCE_OFFSETS["C1"][1],
                "Input capacitor should sit one visual step below the EN resistor")
        expected_capacitor_row_offset = REFERENCE_OFFSETS["C2"][1] - REFERENCE_OFFSETS["C1"][1]
        require(metrics["passive_centers"]["C2"] - metrics["passive_centers"]["C1"] ==
                expected_capacitor_row_offset,
                "Output capacitor should be raised above the input capacitor")
        require(metrics["ground_baseline_spread"] == 0, "Ground symbols do not share one baseline")
        require(metrics["testpoint_lead_length_difference"] == 0,
                "Test-point branches do not use matching lead lengths")
        require(all(error == 0 for error in metrics["testpoint_alignment_errors"].values()),
                "Test points do not follow their visual branch columns")
        require(0 < metrics["testpoint_lead_lengths"]["TP1"] <= TEST_LEAD,
                "Test-point power stubs are longer than the layout clearance")
        require(0 < metrics["indicator_series_wire_length"] <= GRID,
                "Series indicator wire should use one short grid-length segment")
        require(all(value > 0 for value in metrics["rail_to_visual_clearance"].values()),
                "Passive branch visual envelope crowds the main power rail")
        require(metrics["outlet_ground_lane"]["minimum_visual_clearance"] > 0,
                "Output GND route crowds the R2+LED1 branch or J2")
        require(metrics["vcc_rail_stub_vertical_lengths"]["C2.1"] == CAPACITOR_RAIL_STUB,
                "Capacitor rail stubs did not reach the compact target length")
        require(metrics["vcc_rail_stub_vertical_lengths"]["C1.1"] >
                metrics["vcc_rail_stub_vertical_lengths"]["C2.1"],
                "Input capacitor lead should keep the longer staggered visual treatment")
        require(metrics["en_r1_stub_vertical_length"] > 0,
                "EN branch does not have a visible R1.2 vertical stub")
        timings["wiring_layout_metrics_and_annotations"] = round(time.perf_counter() - stage, 3)

        electrical = page.verify_netlist(EXPECTED_NETS, unnamed=UNNAMED_NETS)
        unexplained_nc = page.netlist()["components"].get("U1", {}).get("4", "missing")
        drc = project.validate(page)
        source_format = page.validate_source()
        report = {
            "test": "02", "title": TITLE, "drawing_prompt_version": "2.2",
            "layout_strategy": "fixed reference-relative offsets; automatic lane packing disabled",
            "reference_design_mapping": {
                "user_reference_names": {"C3": "C1", "R3": "R1", "C4": "C2",
                                         "R4": "R2", "LED2": "LED1"},
                "reason": "Keep the existing Test 02 project designators and exact source net contract."},
            "eda_project": str(project.manifest),
            "packaged_project": f"{project.manifest.stem}/{project.manifest.name}",
            "page": "Schematic1/P1", "page_uuid": page.scope,
            "electrical": electrical, "U1_pin4_net": unexplained_nc,
            "previous_revision_comparison": compare_previous(electrical, metrics),
            "eda_drc": drc, "source_format": source_format,
            "visual_review": "pending_user_review", "timings_seconds": timings,
            "svg_visual_metrics": None,
            "geometry": {"module": {**annotations, "members": list(parts)},
                         "layout": metrics, "wiring": wiring,
                         "device_library_ids": {ref: item.lcsc for ref, item in planned.items()},
                         "device_footprints": {ref: component.properties["Footprint"]
                                               for ref, component in parts.items()}},
            "datasheet": "https://www.diodes.com/assets/Datasheets/AP2112.pdf",
            "design_notes": ["J1.1 = 5 V, J1.2 = GND, J1.3 = EN; EN is active high and defaults off.",
                              "R1 connects directly to U1.EN and returns to the shared ground row.",
                               "C1 sits one 5-unit grid step below R1; C2 is raised above C1 and has a 10-unit VCC stub.",
                               "Fixed coordinates are taken from the reference. Horizontal visual gaps are measured without equalizing or compacting them.",
                              "TP1 aligns with C1 and TP2 aligns with the R2+LED1 branch; both have equal short power stubs.",
                               "VCC rail-to-pin stubs are measured from the final routed segments; C1.1 keeps the longer lead, C2.1 uses the short 10-unit lead, and R2.1 is constrained by the rigid R2+LED1 composite's internal pin offset.",
                               "The native EN label near U1 is vertical at the end of the left drop. The SVG validates both EN labels and their clearances to the adjacent ground drops.",
                              "Passive X spacing is measured edge-to-edge before acceptance; C1-R1 and C2-R2+LED1 are the local comparable gaps, while R1-C2 is reported separately because it spans U1 and dedicated EN/GND lanes."],
            "revision_history": [
                {"before": "artifacts/test-02-ldo-review/preview.png", "after": "preview.png",
                 "previous_visual_review": "needs_changes", "previous_visual_score_range": "<80",
                 "change": "Replaced independent local placements with a page-derived global layout, symmetric capacitor positions, a compact composite indicator branch, direct EN wiring and one shared GND row."},
                {"before": "artifacts/test-02-vertical-spacing-baseline/preview.png", "after": "preview.png",
                  "change": "Reduced the global lane clearance to the 5-unit placement grid, measured local passive edge gaps separately from the U1-spanning interval, and retained the compact passive row, constrained R2.1 composite stub, and native SVG EN/GND clearance."},
                {"before": "artifacts/test-02-feedback-corrected-final/preview.png", "after": "preview.png",
                  "change": "Removed forced equality between J1-C1 and R1-U1 visual gaps; placed C1 with the lower EN resistor row, raised C2, and retained its 10-unit VCC lead."},
                {"before": "artifacts/test-02-aesthetic-layout/preview.png", "after": "preview.png",
                  "change": "Aligned TP2 with the output R2+LED1 branch so its vertical test-point stub clears the VCC_3V3 label."}],
            "visual_score_out_of_100": None,
            "sdk_usage": {"explicit_uuid_inputs": 0, "sdk_bypasses": 0,
                             "new_api": ["Project.layout", "Layout.component", "Layout.branch",
                                         "Layout.baseline", "Layout.align",
                                         "Layout.ground_row", "Page.add_net_label",
                                       "Page.verify_netlist(unnamed=...)"],
                           "token_count": None, "tokenizer": None}}
        report_path = output / "report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(electrical["passed"] and unexplained_nc is None,
                f"Netlist contract failed: {report_path}")
        require(drc == [], f"EDA reported DRC violations: {report_path}")
        require(source_format.get("ok") is True and source_format["summary"]["error"] == 0,
                f"EDA source-format validation failed: {report_path}")
        print("Exact netlist match and zero DRC findings", flush=True)

        stage = time.perf_counter()
        frame = annotations["frame"]
        images = {}
        for name, region, width in (("preview.png", frame, 3000), ("full-sheet.png", None, 3200)):
            images[name] = check_png(page.render(path=name, region=region, format="png", width=width), width)
        images["preview.svg"] = check_svg(page.render(path="preview.svg", region=frame),
                                         {"module": annotations, "power_flags": wiring["power_flags"],
                                          "ground_flags": wiring["ground_flags"], "no_connect": wiring["no_connect"],
                                          "wiring": wiring})
        report["svg_visual_metrics"] = images["preview.svg"]["spacing"]
        timings["rendering"] = round(time.perf_counter() - stage, 3)
        root, manifest = project.root, project.manifest

    stage = time.perf_counter()
    package(root, manifest, output, images)
    shutil.copy2(Path(__file__).resolve(), output / "draw_test02.py")
    before = BEFORE / "preview.png"
    if before.is_file():
        shutil.copy2(before, output / "before-preview.png")
    report.update(script="draw_test02.py", before_preview="before-preview.png" if before.is_file() else None,
                  images=images, automated_checks="passed",
                  elapsed_seconds=round(time.perf_counter() - started, 2),
                  timings_seconds={**timings, "packaging": round(time.perf_counter() - stage, 3)})
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Artifacts: {output}", flush=True)


if __name__ == "__main__":
    main()
