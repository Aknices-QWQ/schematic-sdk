"""Draw and verify a 3.3 V shared I²C bus in a native LCEDA Pro project."""

import argparse
import json
import re
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from schematic import Project
from tools.draw_test01 import check_png, package, point, require
from tools.draw_test03 import draw_rail


TITLE = "04  |  I2C SENSORS AND EEPROM"
OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "test-04-i2c-decoupling-compact"
GRID = 5
FRAME = {"minX": 65, "maxX": 1030, "minY": 235, "maxY": 695}
VCC = "3V3"
PARTS = {  # LCSC part, manufacturer part, origin, rotation, mirror
    "J1": ("C124378", "B-2100S04P-A110", (125, 440), 0, True),
    "R1": ("C23162", "0603WAF4701T5E", (210, 590), 270, False),
    "R2": ("C23162", "0603WAF4701T5E", (280, 590), 270, False),
    "U1": ("C77361", "SHT30-DIS-B2.5KS", (335, 410), 0, False),
    "U2": ("C83291", "BMP280", (590, 410), 0, False),
    "U3": ("C6482", "AT24C256C-SSHL-T", (850, 410), 0, False),
    "C1": ("C1591", "CL10B104KB8NNNC", (335, 320), 270, False),
    "C2": ("C1591", "CL10B104KB8NNNC", (560, 305), 270, False),
    "C3": ("C1591", "CL10B104KB8NNNC", (620, 305), 270, False),
    "C4": ("C1591", "CL10B104KB8NNNC", (850, 325), 270, False),
}
# The old single-capacitor leads were 15 units; the BMP280 pair used two
# 10-unit vertical runs separated by a shared rail.
DECOUPLING_LEADS = {"C1": 5, "C2": 10, "C3": 10, "C4": 5}
PIN_NAMES = {
    "U1": ("SDA", "ADDR", "ALERT", "SCL", "VDD", "nRESET", "R", "VSS", "EPAD"),
    "U2": ("GND", "CSB", "SDI", "SCK", "SDO", "VDDIO", "GND", "VDD"),
    "U3": ("A0", "A1", "A2", "GND", "SDA", "SCL", "WP", "VCC"),
}
EXPECTED = {
    "SDA": [("J1", 2), ("R1", 2), ("U1", 1), ("U2", 3), ("U3", 5)],
    "SCL": [("J1", 3), ("R2", 2), ("U1", 4), ("U2", 4), ("U3", 6)],
    VCC: [("J1", 1), ("R1", 1), ("R2", 1), ("U1", 5), ("U2", 2), ("U2", 6),
          ("U2", 8), ("U3", 8), *((f"C{i}", 1) for i in range(1, 5))],
    "GND": [("J1", 4), ("U1", 2), ("U1", 7), ("U1", 8), ("U1", 9), ("U2", 1),
            ("U2", 5), ("U2", 7), ("U3", 1), ("U3", 2), ("U3", 3), ("U3", 4),
            ("U3", 7), *((f"C{i}", 2) for i in range(1, 5))],
}
NC = (("U1", 3), ("U1", 6))
I2C_DEVICES = {
    "U1": {"address_7bit": "0x44", "configuration": "ADDR=GND; ALERT and nRESET intentionally open",
           "supply_range_v": [2.15, 5.5], "datasheet": "https://sensirion.com/resource/datasheet/sht3x-d"},
    "U2": {"address_7bit": "0x76", "configuration": "CSB=VDDIO; SDO=GND",
           "supply_range_v": [1.71, 3.6], "io_supply_range_v": [1.2, 3.6],
           "datasheet": "https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf"},
    "U3": {"address_7bit": "0x50", "configuration": "A2:A0=000; WP=GND (write enabled)",
           "supply_range_v": [1.7, 5.5],
           "datasheet": "https://ww1.microchip.com/downloads/en/DeviceDoc/AT24C256C-I2C-Compatible-Serial-EEPROM-256-Kbit-20006042A.pdf"},
}
MODULES = {
    "host": ("HOST  |  3.3 V ONLY", (90, 490), ("J1",), (80, 370, 215, 505)),
    "pullups": ("I2C PULL-UPS", (130, 640), ("R1", "R2"), (125, 505, 345, 655)),
    "humidity": ("TEMP / HUMIDITY  |  0x44", (270, 480), ("U1", "C1"), (215, 245, 465, 490)),
    "pressure": ("PRESSURE  |  0x76", (490, 480), ("U2", "C2", "C3"), (480, 245, 735, 490)),
    "eeprom": ("EEPROM  |  0x50", (760, 480), ("U3", "C4"), (755, 245, 975, 490)),
}


def place_parts(project, page):
    layout = project.layout(page, grid=GRID)
    planned, catalog = {}, {}
    for ref, (lcsc, mpn, origin, rotation, mirror) in PARTS.items():
        device = project.resolve_device(lcsc)
        attrs = device["properties"]
        require(attrs.get("Manufacturer Part") == mpn and attrs.get("Supplier Part") == lcsc and
                attrs.get("Footprint"), f"Incorrect library device or footprint: {ref}")
        item = layout.component(ref, lcsc, rotation=rotation, mirror=mirror)
        layout.place(item, at=origin, anchor="origin")
        pins = device["geometry"]["pins"]
        if ref in PIN_NAMES:
            actual = tuple(pin["pinName"] for pin in sorted(pins, key=lambda pin: int(pin["pinNumber"])))
            require(actual == PIN_NAMES[ref], f"{ref} library pins differ from the datasheet")
        require(all(layout.snap(v) == v for pin in pins for v in item.pin(pin["pinNumber"]).position),
                f"{ref} has off-grid symbol pins")
        catalog[ref] = {"lcsc": lcsc, "manufacturer_part": mpn, "package": attrs.get("Supplier Footprint"),
                        "catalog_url": f"https://www.lcsc.com/product-detail/{lcsc}.html"}
        planned[ref] = item

    parts = {}
    for ref, item in planned.items():
        part = page.add(item.lcsc, ref=ref, at=(item.x, item.y), rotation=item.rotation, mirror=item.mirror,
                        key=ref.lower())
        require(part.properties.get("Footprint") and part.properties.get("Add into BOM") == "yes" and
                part.properties.get("Supplier Part") == item.lcsc, f"Unexpected device readback: {ref}")
        require(all(tuple(point(part.pin(pin["pinNumber"]))) == item.pin(pin["pinNumber"]).position
                    for pin in item.geometry["pins"]), f"{ref} differs from planned pin geometry")
        catalog[ref]["footprint"] = part.properties["Footprint"]
        catalog[ref]["value"] = part.value
        parts[ref] = part
    require(all(parts[ref].value == "4.7kΩ" for ref in ("R1", "R2")), "Unexpected I2C pull-up values")
    require(all(parts[f"C{i}"].value == "100nF" for i in range(1, 5)), "Unexpected decoupling values")
    return parts, catalog


def draw_bus(page, parts, net, y, columns):
    branches = []
    for (ref, number), x in zip(EXPECTED[net], columns, strict=True):
        pin = parts[ref].pin(number)
        join = (x, y)
        if x == pin.x:
            branches.append((pin, join))
        else:
            require((x < pin.x and pin.side == "left") or (x > pin.x and pin.side == "right"),
                    f"{net} must leave {ref}.{number} on its outward side")
            branches.append((pin, (x, pin.y), join))
    start = (150, y)
    trunk = [start, *sorted(branch[-1] for branch in branches)]
    trace = page.trace_connected(trunk, *branches)
    label = page.add_net_label(net, at=start)
    traced_pins = {(pin.parent.ref, str(pin.number)) for pin in trace.pins}
    require(traced_pins == {(ref, str(pin)) for ref, pin in EXPECTED[net]},
            f"{net} trace reaches the wrong symbol pins")
    return {"y": y, "segments": trace.segments, "label": label, "junctions": trunk[1:-1]}


def local_power(page, pin, x):
    end = (x, pin.y)
    page.trace(pin, end)
    return page.add_net_flag(VCC, at=end, kind="Power")


def local_label(page, pin, x, net):
    end = (x, pin.y)
    page.trace(pin, end)
    return page.add_net_label(net, at=end)


def ground_pins(page, pins, x, y):
    drops = sorted((x, pin.y) for pin in pins)
    end = (x, y)
    page.trace_connected([end, *drops], *((pin, (x, pin.y)) for pin in pins))
    return page.add_net_flag("GND", at=end, kind="Ground")


def draw(page, project, parts):
    buses = {"SDA": draw_bus(page, parts, "SDA", 545, (175, 210, 250, 705, 945)),
             "SCL": draw_bus(page, parts, "SCL", 515, (200, 280, 225, 725, 925))}
    flags = [draw_rail(page, VCC, [parts[ref].pin(1) for ref in ("R1", "R2")],
                       x=245, y=625, kind="Power", direction=1)["flag"]]
    j1, u1, u2, u3 = (parts[ref] for ref in ("J1", "U1", "U2", "U3"))
    flags.extend((local_power(page, j1.pin(1), 160),
                  page.ground(j1.pin(4), via=[(175, j1.pin(4).y), (175, 410)]),
                  local_power(page, u1.pin(5), 410),
                  ground_pins(page, [u1.pin(i) for i in (7, 8, 9)], 430, 370),
                  local_power(page, u3.pin(8), 910),
                  ground_pins(page, [u3.pin(i) for i in (1, 2, 3, 4)], 785, 365)))
    local_label(page, u1.pin(2), 255, "GND")
    for number, net, x in ((1, "GND", 665), (2, VCC, 665), (5, "GND", 505), (6, VCC, 505),
                           (7, "GND", 505), (8, VCC, 505)):
        local_label(page, u2.pin(number), x, net)
    local_label(page, u3.pin(7), 905, "GND")

    decoupling = {}
    for ref, length in DECOUPLING_LEADS.items():
        leads = {}
        for net, number, kind, direction in ((VCC, 1, "Power", 1), ("GND", 2, "Ground", -1)):
            pin = parts[ref].pin(number)
            end = (pin.x, pin.y + direction * length)
            trace = page.trace(pin, end)
            flag = page.add_net_flag(net, at=end, kind=kind)
            flag_pin = flag["pins"][0]
            require((flag_pin["x"], flag_pin["y"]) == end and len(trace.segments) == 1,
                    f"{ref}.{number} needs one straight lead to its {net} symbol")
            flags.append(flag)
            leads[net] = {"length": length, "segment": trace.segments[0], "flag_pin_id": flag_pin["pinId"]}
        decoupling[ref] = leads

    no_connect = [parts[ref].pin(number).set_no_connect() for ref, number in NC]
    page.add_rectangle(at=(75, 245), width=945, height=440)
    page.add_text(TITLE, at=(85, 670))
    page.add_text("3.3 V LOGIC  |  100 kHz NOMINAL", at=(740, 670))
    for name, (caption, at, refs, _) in MODULES.items():
        page.add_text(caption, at=at)
        project.module(name, [parts[ref] for ref in refs], page=page)
    return {"i2c_buses": buses, "flags": flags, "no_connect": no_connect, "decoupling": decoupling}


def check_svg(path, geometry):
    root = ET.parse(path).getroot()
    labels = {"".join(node.itertext()).strip(): node for node in root.iter() if node.tag.endswith("}text")}
    require({TITLE, *PARTS, "SDA", "SCL", "3V3", *(item[0] for item in MODULES.values())} <= labels.keys(),
            "Native SVG is missing Test 04 text")
    title_gap = float(labels[MODULES["pullups"][0]].get("y")) - float(labels[TITLE].get("y"))
    require(title_gap >= 20, "Pull-up caption crowds the schematic title")
    elements = {node.get("id"): node for node in root.iter() if node.get("id")}
    require(all(elements.get(pin["pinId"]) is not None and elements[pin["pinId"]].get("noconnect") == "1"
                for pin in geometry["no_connect"]), "Native SVG is missing an SHT30 NC mark")

    segments, junctions = set(), set()
    for node in root.iter():
        if node.tag.endswith("}polyline") and node.get("c_partid") == "wire":
            coords = [float(v) for v in re.split(r"[\s,]+", node.get("points").strip())]
            points = list(zip(coords[::2], (-y for y in coords[1::2])))
            segments.update(frozenset(pair) for pair in zip(points, points[1:]))
        if node.tag.endswith("}circle") and node.get("r") == "2.5":
            junctions.add((float(node.get("cx")), -float(node.get("cy"))))
    buses = geometry["i2c_buses"]
    for net, bus in buses.items():
        require(set(map(tuple, bus["junctions"])) <= junctions, f"Missing a native {net} T junction")
        require(all(frozenset((tuple(s[:2]), tuple(s[2:]))) in segments for s in bus["segments"]),
                f"Missing {net} route in native SVG")
    for ref, leads in geometry["decoupling"].items():
        for net, lead in leads.items():
            x1, y1, x2, y2 = lead["segment"]
            require(x1 == x2 and abs(y2 - y1) == lead["length"] and
                    frozenset(((x1, y1), (x2, y2))) in segments and lead["flag_pin_id"] in elements,
                    f"Missing the single {net} lead for {ref} in native SVG")
    crossings = []
    for net, other in (("SDA", "SCL"), ("SCL", "SDA")):
        for x1, y1, x2, y2 in buses[net]["segments"]:
            if x1 != x2:
                continue
            for left, y, right, y_end in buses[other]["segments"]:
                if y == y_end and min(y1, y2) < y < max(y1, y2) and min(left, right) < x1 < max(left, right):
                    require((x1, y) not in junctions, "SDA and SCL are joined at a crossing")
                    crossings.append((x1, y))
    return {"bytes": path.stat().st_size, "separate_bus_crossings": crossings, "title_to_pullup_caption": title_gap,
            "decoupling_lead_lengths": {ref: {net: lead["length"] for net, lead in leads.items()}
                                        for ref, leads in geometry["decoupling"].items()},
            "bus_junctions": {net: len(bus["junctions"]) for net, bus in buses.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="empty artifact directory")
    output = parser.parse_args().output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "report.json"
    start = time.perf_counter()
    stamp = time.time_ns()
    timings = {}
    with Project.create(f"Test 04 - I2C Sensors - {stamp}", project_name=f"SDK-Test04-I2C-{stamp}",
                        description="Shared 3.3 V bus for temperature, humidity, pressure and EEPROM") as project:
        page = project.sch("Schematic1/P1")
        print(f"EDA project: {project.manifest}", flush=True)
        stage = time.perf_counter()
        parts, catalog = place_parts(project, page)
        timings["library_and_placement"] = round(time.perf_counter() - stage, 3)
        print("Placed and verified all ten library devices", flush=True)
        stage = time.perf_counter()
        geometry = draw(page, project, parts)
        timings["routing"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        electrical = page.verify_netlist(EXPECTED)
        components = page.netlist()["components"]
        nc_readback = {f"{ref}.{pin}": str(pin) in components.get(ref, {}) and components[ref][str(pin)] is None
                       for ref, pin in NC}
        drc = project.validate(page)
        source = page.validate_source()
        probe = {net: page.highlight_nets(net) for net in ("SDA", "SCL")}
        timings["validation"] = round(time.perf_counter() - stage, 3)
        report = {"test": "04", "title": TITLE, "drawing_prompt_version": "2.2",
                  "eda_project": str(project.manifest),
                  "packaged_project": f"{project.manifest.stem}/{project.manifest.name}",
                  "page": "Schematic1/P1", "page_uuid": page.scope, "catalog": catalog,
                  "i2c_devices": I2C_DEVICES,
                  "bus_design": {"logic_v": 3.3, "target_clock_hz": 100000, "pullups_ohms": 4700,
                                 "pullups_max_estimated_bus_capacitance_pf_at_1us_rise": 251,
                                 "note": "External host supplies 3.3 V. Check actual capacitance and rise time at J1."},
                  "electrical": electrical, "intentional_nc": nc_readback,
                  "eda_drc": drc, "source_format": source, "native_cross_probe": probe, "geometry": geometry,
                  "visual_review": "pending_user_review", "visual_score_out_of_100": None,
                  "timings_seconds": timings,
                  "sdk_usage": {"explicit_uuid_inputs": 0, "sdk_bypasses": 0, "new_api": ["Page.highlight_nets"]}}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(electrical["passed"] and all(nc_readback.values()), f"Pin netlist or NC mismatch: {report_path}")
        require(drc == [], f"EDA reported DRC findings: {report_path}")
        require(source["ok"] and source["summary"]["error"] == 0, f"Source validation failed: {report_path}")
        require(all(probe.values()), f"Native I2C cross-probe failed: {report_path}")
        print("Exact pin netlist, zero DRC findings, and both nets cross-probed", flush=True)

        stage = time.perf_counter()
        exports = [("preview.png", FRAME, 3000), ("full-sheet.png", None, 3200)]
        for name, (_, _, _, (left, bottom, right, top)) in MODULES.items():
            bounds = {"minX": left, "minY": bottom, "maxX": right, "maxY": top}
            exports.append((f"{name}.png", bounds, 1500))
        images = {name: check_png(page.render(path=name, region=region, format="png", width=width), width)
                  for name, region, width in exports}
        images["preview.svg"] = check_svg(page.render(path="preview.svg", region=FRAME), geometry)
        timings["native_export"] = round(time.perf_counter() - stage, 3)
        root, manifest = project.root, project.manifest

    stage = time.perf_counter()
    package(root, manifest, output, images)
    shutil.copy2(Path(__file__).resolve(), output / "draw_test04.py")
    timings["packaging"] = round(time.perf_counter() - stage, 3)
    report.update(script="draw_test04.py", images=images, automated_checks="passed",
                  elapsed_seconds=round(time.perf_counter() - start, 2))
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Artifacts: {output}", flush=True)


if __name__ == "__main__":
    main()
