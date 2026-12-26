"""Draw and verify four decoupling banks in a native LCEDA Pro project."""

import argparse
import json
import re
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from schematic import Project, decoupling_bank
from tools.draw_test01 import check_png, package, point, require


TITLE = "03  |  POWER DECOUPLING"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "test-03-decoupling-verified"
GRID = 5
MIN_VISUAL_GAP = 2 * GRID
PARTS = {
    "C1525": ("100nF", "0402", "CL05B104KO5NNNC", "16V"),
    "C1591": ("100nF", "0603", "CL10B104KB8NNNC", "50V"),
    "C15849": ("1uF", "0603", "CL10A105KB8NNNC", "50V"),
    "C15850": ("10uF", "0805", "CL21A106KAYNNNE", "25V"),
    "C45783": ("22uF", "0805", "CL21A226MAQNNNE", "25V"),
}
BANKS = {
    "3V3": ("C45783", "C15850", "C15849", "C15849", "C1591", "C1591", "C1525", "C1525"),
    "1V8": ("C15850", "C15849", "C1591", "C1591", "C1525", "C1525"),
    "1V2": ("C15850", "C15849", "C1591", "C1525"),
    "VDDA": ("C15850", "C15849", "C1591", "C1525"),
}
ATTRIBUTE_KEYS = ("Value", "Supplier Footprint", "Manufacturer Part", "Voltage Rating")


def check_library(project):
    catalog = {}
    for lcsc, expected in PARTS.items():
        device = project.resolve_device(lcsc)
        attrs = device["properties"]
        require(tuple(attrs.get(key) for key in ATTRIBUTE_KEYS) == expected and
                attrs.get("Supplier Part") == lcsc and attrs.get("Footprint"),
                f"EDA library data differs from LCSC for {lcsc}")
        require(sorted(str(pin["pinNumber"]) for pin in device["geometry"]["pins"]) == ["1", "2"],
                f"Unexpected capacitor pin numbers for {lcsc}")
        catalog[lcsc] = {**{key: attrs[key] for key in ATTRIBUTE_KEYS},
                         "catalog_url": f"https://www.lcsc.com/product-detail/{lcsc}.html",
                         "library_footprint": attrs["Footprint"]}
    return catalog


def plan_banks(project, page):
    layout = project.layout(page, grid=GRID)
    plans = {}
    for name, codes in BANKS.items():
        items = []
        for lcsc in codes:
            ref = f"C{len(layout.items) + 1}"
            items.append(layout.component(ref, lcsc, rotation=270,
                                          visual_text={"right": [ref, PARTS[lcsc][0]]}))
        plans[name] = items

    # Snap the common pitch to two grid steps so the center tap of every even-sized bank is on-grid.
    left_extent = max(item.x - item.visual_bbox["minX"] for item in layout.items.values())
    right_extent = max(item.visual_bbox["maxX"] - item.x for item in layout.items.values())
    pitch = 2 * layout.snap((left_extent + right_extent + MIN_VISUAL_GAP) / 2, direction="up")
    center_x, center_y = (layout.snap(value) for value in layout.origin)
    column_widths = (7 * pitch + 65, 5 * pitch + 65)
    column_gap = 30
    left = layout.snap(center_x - (sum(column_widths) + column_gap) / 2)
    columns = ((left, left + column_widths[0]),
               (left + column_widths[0] + column_gap, left + sum(column_widths) + column_gap))
    panels = {}
    for index, (name, items) in enumerate(plans.items()):
        panel_left, panel_right = columns[index % 2]
        # Allow the native right-side labels more room than the left of the symbols.
        x = layout.snap((panel_left + panel_right) / 2 - 10)
        y = center_y + (85 if index < 2 else -85)
        decoupling_bank(items, at=(x, y), pitch=pitch)
        panel = {"minX": panel_left, "maxX": panel_right, "minY": y - 75, "maxY": y + 75}
        upper = [item.pin(1).position for item in items]
        lower = [item.pin(2).position for item in items]
        require(all(top[0] == bottom[0] and top[1] > bottom[1]
                    for top, bottom in zip(upper, lower)), f"{name} capacitor pins are not vertical")
        require(all(layout.snap(value) == value for p in upper + lower for value in p),
                f"{name} has off-grid pin coordinates")
        gaps = [second.visual_bbox["minX"] - first.visual_bbox["maxX"]
                for first, second in zip(items, items[1:])]
        require(min(gaps) >= MIN_VISUAL_GAP and items[-1].visual_bbox["maxX"] < panel_right,
                f"{name} labels do not fit the planned panel")
        panels[name] = {"frame": panel, "center_x": x, "pitch": pitch, "minimum_visual_gap": min(gaps),
                        "power_y": max(p[1] for p in upper) + 15,
                        "ground_y": min(p[1] for p in lower) - 15}
    return plans, panels


def draw_rail(page, net, pins, *, x, y, kind, direction):
    junctions = [(pin.x, y) for pin in pins]
    center = (x, y)
    flag_at = (x, y + direction * 10)
    trunk = sorted(set(junctions) | {center})
    trace = page.trace_connected(trunk, *((pin, junction) for pin, junction in zip(pins, junctions)),
                                 (center, flag_at))
    flag = page.add_net_flag(net, at=flag_at, kind=kind)
    pin = flag["pins"][0]
    require((pin["x"], pin["y"]) == flag_at, f"{net} flag pin is off its center tap")
    return {"net": net, "flag": flag, "segments": trace.segments}


def draw_bank(project, page, name, items, panel):
    parts = []
    for item in items:
        part = page.add(item.lcsc, ref=item.ref, at=(item.x, item.y), rotation=item.rotation,
                        key=item.ref.lower())
        require(part.properties.get("Footprint") and part.properties.get("Add into BOM") == "yes" and
                part.properties.get("Supplier Part") == item.lcsc and part.value == PARTS[item.lcsc][0],
                f"Unexpected part readback for {item.ref}")
        require(all(tuple(point(part.pin(i))) == item.pin(i).position for i in (1, 2)),
                f"EDA pin coordinates differ from the plan for {item.ref}")
        parts.append(part)

    x = panel["center_x"]
    panel["rails"] = [draw_rail(page, name, [part.pin(1) for part in parts], x=x,
                                y=panel["power_y"], kind="Power", direction=1),
                      draw_rail(page, "GND", [part.pin(2) for part in parts], x=x,
                                y=panel["ground_y"], kind="Ground", direction=-1)]
    bounds = panel["frame"]
    left, bottom, right, top = (bounds[key] for key in ("minX", "minY", "maxX", "maxY"))
    panel["border"] = page.add_rectangle(at=(left, bottom), width=right - left, height=top - bottom)
    panel["caption"] = f"{name}  |  {len(parts)} CAPACITORS"
    page.add_text(panel["caption"], at=(left + 10, top - 12))
    project.module(name, parts, page=page)
    panel["parts"] = {part.ref: {"lcsc": item.lcsc, "value": part.value,
                                 "footprint": part.properties["Footprint"]}
                      for part, item in zip(parts, items)}


def check_svg(path, panels):
    svg = ET.parse(path).getroot()
    nodes = {node.get("id"): node for node in svg.iter() if node.get("id")}
    labels = {part.strip() for part in svg.itertext()}
    require({TITLE, *panels} <= labels, "Native SVG is missing a power rail label or title")
    rendered_segments = set()
    for node in svg.iter():
        if node.get("c_partid") == "wire" and node.tag.endswith("}polyline"):
            coords = [float(v) for v in re.split(r"[\s,]+", node.get("points").strip())]
            vertices = list(zip(coords[::2], (-y for y in coords[1::2])))
            rendered_segments.update(frozenset(segment) for segment in zip(vertices, vertices[1:]))
    flags = [node for node in svg.iter() if node.get("c_partid") == "netflag"]
    require(len(flags) == 2 * len(panels), "Expected one power and one ground flag per bank")
    for name, panel in panels.items():
        require(set(panel["parts"]) <= labels, f"Missing capacitor references in {name} SVG")
        border = nodes.get(panel["border"]["primitiveId"])
        require(border is not None and border.tag.endswith("}rect"), f"Missing {name} SVG border")
        for rail in panel["rails"]:
            pin = nodes.get(rail["flag"]["pins"][0]["pinId"])
            require(pin is not None and pin.get("c_partid") == "part_pin", f"Missing {name} rail symbol pin")
            require(all(frozenset((tuple(segment[:2]), tuple(segment[2:]))) in rendered_segments
                        for segment in rail["segments"]), f"Missing {name} rail branch in native SVG")
    return {"bytes": path.stat().st_size, "net_flags": len(flags), "rail_segments_match": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="empty artifact directory")
    output = parser.parse_args().output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "report.json"
    timings = {}
    started = time.perf_counter()
    stamp = time.time_ns()
    with Project.create(f"Test 03 - Decoupling Banks - {stamp}",
                        project_name=f"SDK-Test03-Decoupling-{stamp}",
                        description="Four independent power rails with parallel MLCC banks") as project:
        page = project.sch("Schematic1/P1")
        print(f"EDA project: {project.manifest}", flush=True)
        stage = time.perf_counter()
        catalog = check_library(project)
        plans, panels = plan_banks(project, page)
        expected = {net: [(item.ref, "1") for item in items] for net, items in plans.items()}
        expected["GND"] = [(item.ref, "2") for items in plans.values() for item in items]
        timings["library_and_layout"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        for name, items in plans.items():
            draw_bank(project, page, name, items, panels[name])
            print(f"Drew {name}: {len(items)} capacitors", flush=True)
        bounds = [panel["frame"] for panel in panels.values()]
        frame = {"minX": min(box["minX"] for box in bounds) - 10,
                 "maxX": max(box["maxX"] for box in bounds) + 10,
                 "minY": min(box["minY"] for box in bounds) - 10,
                 "maxY": max(box["maxY"] for box in bounds) + 38}
        page.add_text(TITLE, at=(frame["minX"] + 10, frame["maxY"] - 12))
        timings["placement_and_wiring"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        electrical = page.verify_netlist(expected)
        drc = project.validate(page)
        source = page.validate_source()
        timings["eda_validation"] = round(time.perf_counter() - stage, 3)
        report = {"test": "03", "title": TITLE, "drawing_prompt_version": "2.2",
                  "eda_project": str(project.manifest),
                  "packaged_project": f"{project.manifest.stem}/{project.manifest.name}",
                  "page": "Schematic1/P1", "page_uuid": page.scope, "catalog": catalog, "banks": panels,
                  "expected_nets": expected, "electrical": electrical, "eda_drc": drc, "source_format": source,
                  "visual_review": "pending_user_review", "visual_score_out_of_100": None,
                  "timings_seconds": timings,
                  "sdk_usage": {"pattern": "decoupling_bank", "explicit_uuid_inputs": 0, "sdk_bypasses": 0}}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(electrical["passed"], f"Exact pin netlist mismatch: {report_path}")
        require(drc == [], f"EDA reported DRC findings: {report_path}")
        require(source["ok"] and source["summary"]["error"] == 0,
                f"EDA source validation failed: {report_path}")
        print("Exact netlist match and zero DRC findings", flush=True)

        stage = time.perf_counter()
        exports = [("preview.png", frame, 3000), ("full-sheet.png", None, 3200)]
        for name, panel in panels.items():
            bounds = panel["frame"]
            region = {key: value + (-5 if key.startswith("min") else 5) for key, value in bounds.items()}
            exports.append((f"bank-{name.lower()}.png", region, 1600))
        images = {name: check_png(page.render(path=name, region=region, format="png", width=width), width)
                  for name, region, width in exports}
        images["preview.svg"] = check_svg(page.render(path="preview.svg", region=frame), panels)
        timings["native_export"] = round(time.perf_counter() - stage, 3)
        root, manifest = project.root, project.manifest

    stage = time.perf_counter()
    package(root, manifest, output, images)
    shutil.copy2(Path(__file__).resolve(), output / "draw_test03.py")
    timings["packaging"] = round(time.perf_counter() - stage, 3)
    report.update(script="draw_test03.py", images=images, automated_checks="passed",
                  elapsed_seconds=round(time.perf_counter() - started, 2))
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Artifacts: {output}", flush=True)


if __name__ == "__main__":
    main()
