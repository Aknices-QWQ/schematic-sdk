"""Draw a bus-powered USB-C to 3.3 V UART bridge in LCEDA Pro."""

import argparse
import json
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from schematic import Project
from tools.draw_test01 import check_png, package, point, require


TITLE = "05  |  USB-C TO UART"
OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "test-05-usb-uart-review"
FRAME = {"minX": 55, "maxX": 1065, "minY": 185, "maxY": 740}
PARTS = {  # LCSC, manufacturer part, origin, rotation, mirror
    "J1": ("C165948", "TYPE-C-31-M-12", (145, 465), 0, True),
    "D1": ("C7519", "USBLC6-2SC6", (400, 465), 0, False),
    "U1": ("C84681", "CH340C", (600, 475), 0, False),
    "J2": ("C124378", "B-2100S04P-A110", (985, 465), 0, False),
    "U2": ("C51118", "AP2112K-3.3TRG1", (570, 650), 0, False),
    "U3": ("C105251", "SN74LVC2G04DCKR", (760, 325), 0, False),
    "R1": ("C23186", "0603WAF5101T5E", (165, 320), 270, False),
    "R2": ("C23186", "0603WAF5101T5E", (245, 320), 270, False),
    "R3": ("C25804", "0603WAF1002T5E", (875, 465), 270, False),
    "R4": ("C21190", "0603WAF1001T5E", (880, 365), 0, False),
    "R5": ("C21190", "0603WAF1001T5E", (880, 285), 0, False),
    "C1": ("C19666", "CL10A475KO8NNNC", (430, 605), 270, False),
    "C2": ("C19666", "CL10A475KO8NNNC", (670, 605), 270, False),
    "C3": ("C1591", "CL10B104KB8NNNC", (600, 365), 270, False),
    "C4": ("C1591", "CL10B104KB8NNNC", (760, 250), 270, False),
    "LED1": ("C2286", "KT-0603R", (955, 325), 90, False),
    "LED2": ("C2286", "KT-0603R", (955, 245), 90, False),
}
PIN_NAMES = {
    "J1": {"A1B12": "GND", "B1A12": "GND", "A4B9": "VBUS", "B4A9": "VBUS", "A5": "CC1",
           "B5": "CC2", "A6": "DP1", "B6": "DP2", "A7": "DN1", "B7": "DN2", "A8": "SBU1",
           "B8": "SBU2", **{str(i): "EH" for i in range(1, 5)}},
    "U1": dict(zip(map(str, range(1, 17)), ("GND", "TXD", "RXD", "V3", "D+", "D-", "NC.", "OUT#",
                                          "CTS#", "DSR#", "RI#", "DCD#", "DTR#", "RTS#", "R232", "VCC"))),
    "U2": dict(zip(map(str, range(1, 6)), ("VIN", "GND", "EN", "NC", "VOUT"))),
    "U3": dict(zip(map(str, range(1, 7)), ("1A", "GND", "2A", "2Y", "VCC", "1Y"))),
}
EXPECTED = {
    "USB_DP": [("J1", "A6"), ("J1", "B6"), ("D1", "1"), ("D1", "6"), ("U1", "5")],
    "USB_DM": [("J1", "A7"), ("J1", "B7"), ("D1", "3"), ("D1", "4"), ("U1", "6")],
    "CC1": [("J1", "A5"), ("R1", "1")],
    "CC2": [("J1", "B5"), ("R2", "1")],
    "VBUS": [("J1", "A4B9"), ("J1", "B4A9"), ("D1", "5"), ("U2", "1"), ("U2", "3"), ("C1", "1")],
    "3V3": [("U2", "5"), ("C2", "1"), ("U1", "4"), ("U1", "16"), ("C3", "1"),
            ("J2", "1"), ("R3", "1"), ("U3", "5"), ("C4", "1")],
    "UART_TX": [("U1", "2"), ("J2", "2"), ("U3", "1")],
    "UART_RX": [("U1", "3"), ("J2", "3"), ("U3", "3"), ("R3", "2")],
    "GND": [("J1", "A1B12"), ("J1", "B1A12"), *(("J1", str(i)) for i in range(1, 5)),
            ("D1", "2"), ("U1", "1"), ("U1", "15"), ("U2", "2"), ("U3", "2"), ("J2", "4"),
            ("R1", "2"), ("R2", "2"), ("LED1", "2"), ("LED2", "2"), *((f"C{i}", "2") for i in range(1, 5))],
}
UNNAMED = {
    "TX_DRV": [("U3", "6"), ("R4", "1")], "RX_DRV": [("U3", "4"), ("R5", "1")],
    "TX_LED_A": [("R4", "2"), ("LED1", "1")], "RX_LED_A": [("R5", "2"), ("LED2", "1")],
}
NC = (("J1", "A8"), ("J1", "B8"), ("U2", "4"), *(("U1", str(i)) for i in range(7, 15)))
MODULES = {
    "usb": ("USB-C INPUT", (92, 562), ("J1", "R1", "R2"), (70, 260, 282, 578)),
    "esd": ("USB ESD", (375, 552), ("D1",), (290, 380, 520, 568)),
    "power": ("3.3 V REGULATOR", (400, 700), ("U2", "C1", "C2"), (400, 548, 725, 718)),
    "uart": ("USB BRIDGE", (558, 557), ("U1", "C3"), (500, 306, 702, 573)),
    "header": ("UART  |  3.3 V ONLY", (912, 555), ("J2", "R3"), (850, 411, 1045, 572)),
    "leds": ("TX / RX ACTIVITY", (728, 396), ("U3", "R4", "R5", "LED1", "LED2", "C4"), (670, 195, 1040, 412)),
}
DATASHEETS = {
    "USB-C": "https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf",
    "CH340C": "https://www.wch-ic.com/downloads/CH340DS1_PDF.html",
    "USBLC6-2SC6": "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
    "AP2112K": "https://www.diodes.com/assets/Datasheets/AP2112.pdf",
    "SN74LVC2G04DCKR": "https://www.ti.com/lit/gpn/SN74LVC2G04",
}


def place_parts(project, page):
    layout = project.layout(page, grid=5)
    planned, catalog = {}, {}
    for ref, (lcsc, mpn, origin, rotation, mirror) in PARTS.items():
        device = project.resolve_device(lcsc)
        attrs = device["properties"]
        require(attrs.get("Manufacturer Part") == mpn and attrs.get("Supplier Part") == lcsc and
                attrs.get("Footprint"), f"Incorrect library device or footprint: {ref}")
        item = layout.component(ref, lcsc, rotation=rotation, mirror=mirror)
        layout.place(item, at=origin, anchor="origin")
        actual = {str(pin["pinNumber"]): pin["pinName"] for pin in item.geometry["pins"]}
        require(ref not in PIN_NAMES or actual == PIN_NAMES[ref], f"{ref} symbol pin map differs from datasheet")
        tracked = {number for pins in (*EXPECTED.values(), *UNNAMED.values(), NC)
                   for designator, number in pins if designator == ref}
        require(tracked == actual.keys(), f"{ref} has pins missing from the electrical contract")
        require(all(layout.snap(v) == v for number in actual for v in item.pin(number).position),
                f"{ref} has off-grid symbol pins")
        catalog[ref] = {"lcsc": lcsc, "manufacturer_part": mpn, "package": attrs.get("Supplier Footprint"),
                        "catalog_url": f"https://www.lcsc.com/product-detail/{lcsc}.html"}
        planned[ref] = item

    parts = {}
    for ref, item in planned.items():
        part = page.add(item.lcsc, ref=ref, at=(item.x, item.y), rotation=item.rotation, mirror=item.mirror,
                        key=ref.lower())
        attrs = part.properties
        require(attrs.get("Footprint") and attrs.get("Add into BOM") == "yes" and
                attrs.get("Supplier Part") == item.lcsc, f"Unexpected device readback: {ref}")
        require(all(tuple(point(part.pin(pin["pinNumber"]))) == item.pin(pin["pinNumber"]).position
                    for pin in item.geometry["pins"]), f"{ref} differs from planned pin geometry")
        catalog[ref].update(footprint=attrs["Footprint"], value=part.value)
        parts[ref] = part

    expected_values = {"R1": "5.1kΩ", "R2": "5.1kΩ", "R3": "10kΩ", "R4": "1kΩ", "R5": "1kΩ",
                       "C1": "4.7uF", "C2": "4.7uF", "C3": "100nF", "C4": "100nF"}
    require(all(parts[ref].value == value for ref, value in expected_values.items()), "Passive value mismatch")
    return parts, catalog


def label_pin(page, pin, net, x):
    end = (x, pin.y)
    page.trace(pin, end)
    return page.add_net_label(net, at=end)


def flag_pin(page, pin, net, end):
    page.trace(pin, end)
    return page.add_net_flag(net, at=end, kind="Ground" if net == "GND" else "Power")


def usb_pair(page, j1, esd, bridge):
    results = {}
    for net, connector_pin, duplicate, esd_left, esd_right, bridge_pin in (
            ("USB_DP", "A6", "B6", 1, 6, 5), ("USB_DM", "A7", "B7", 3, 4, 6)):
        connector, incoming = j1.pin(connector_pin), esd.pin(esd_left)
        outgoing, target = esd.pin(esd_right), bridge.pin(bridge_pin)
        left_label, right_label = (250, connector.y), (530, target.y)
        left = page.trace(connector, left_label, (290, connector.y), (290, incoming.y), incoming)
        right = page.trace(outgoing, (510, outgoing.y), (510, target.y), right_label, target)
        labels = [page.add_net_label(net, at=left_label), page.add_net_label(net, at=right_label),
                  label_pin(page, j1.pin(duplicate), net, 200)]
        results[net] = {"segments": left.segments + right.segments, "labels": labels}
    return results


def draw_power(page, regulator, cin, cout):
    vin, en, ground, vout = (regulator.pin(name) for name in ("VIN", "EN", "GND", "VOUT"))
    input_join, output_join = (490, vin.y), (650, vout.y)
    input_flag, output_flag = (490, vin.y + 10), (650, vout.y + 10)
    page.trace_connected((vin, input_join, (cin.pin(1).x, vin.y), cin.pin(1)),
                         (en, (490, en.y), input_join), (input_join, input_flag))
    page.trace_connected((vout, output_join, (cout.pin(1).x, vout.y), cout.pin(1)),
                         (output_join, output_flag))
    page.add_net_flag("VBUS", at=input_flag, kind="Power")
    page.add_net_flag("3V3", at=output_flag, kind="Power")
    label_pin(page, ground, "GND", 500)
    for cap in (cin, cout):
        pin = cap.pin(2)
        flag_pin(page, pin, "GND", (pin.x, pin.y - 5))


def draw(page, project, parts):
    j1, j2, esd, bridge, regulator, driver = (parts[name] for name in ("J1", "J2", "D1", "U1", "U2", "U3"))
    pair = usb_pair(page, j1, esd, bridge)
    for pin_number, net, x in (("A1B12", "GND", 215), ("B1A12", "GND", 215),
                               ("A4B9", "VBUS", 215), ("B4A9", "VBUS", 215),
                               ("A5", "CC1", 215), ("B5", "CC2", 215)):
        label_pin(page, j1.pin(pin_number), net, x)
    shield = [j1.pin(i) for i in range(1, 5)]
    shield_end = (85, 390)
    page.trace_connected([shield_end, *((85, p.y) for p in shield)], *((p, (85, p.y)) for p in shield))
    page.add_net_flag("GND", at=shield_end, kind="Ground")
    for ref, net in (("R1", "CC1"), ("R2", "CC2")):
        top, bottom = parts[ref].pin(1), parts[ref].pin(2)
        end = (top.x, top.y + 10)
        page.trace(top, end)
        page.add_net_label(net, at=end)
        flag_pin(page, bottom, "GND", (bottom.x, bottom.y - 5))

    label_pin(page, esd.pin(2), "GND", 310)
    label_pin(page, esd.pin(5), "VBUS", 480)
    for number, net, x in ((1, "GND", 525), (2, "UART_TX", 515), (3, "UART_RX", 515),
                           (4, "3V3", 525), (15, "GND", 665), (16, "3V3", 665)):
        label_pin(page, bridge.pin(number), net, x)
    draw_power(page, regulator, parts["C1"], parts["C2"])

    for number, net in ((1, "3V3"), (2, "UART_TX"), (3, "UART_RX"), (4, "GND")):
        label_pin(page, j2.pin(number), net, 925)
    pullup = parts["R3"]
    flag_pin(page, pullup.pin(1), "3V3", (pullup.x, pullup.pin(1).y + 5))
    rx_corner = (pullup.x, pullup.pin(2).y - 10)
    rx = (900, rx_corner[1])
    page.trace(pullup.pin(2), rx_corner, rx)
    rx_pullup_label = page.add_net_label("UART_RX", at=rx)

    for number, net in ((1, "UART_TX"), (2, "GND"), (3, "UART_RX")):
        label_pin(page, driver.pin(number), net, 675)
    label_pin(page, driver.pin(5), "3V3", 820)
    led_channels = {}
    for channel, number, resistor, led in (("TX", 6, parts["R4"], parts["LED1"]),
                                           ("RX", 4, parts["R5"], parts["LED2"])):
        tip, sink = driver.pin(number), resistor.pin(1)
        lead = page.trace(tip, (830, tip.y), (830, sink.y), sink)
        anode, cathode = led.pin(1), led.pin(2)
        resistor_to_led = page.trace(resistor.pin(2), (anode.x, sink.y), anode)
        ground = flag_pin(page, cathode, "GND", (1015, cathode.y))
        page.add_text(channel, at=(875, sink.y + 20))
        led_channels[channel] = {"drive": lead.segments, "resistor_to_led": resistor_to_led.segments,
                                 "ground_flag": ground}
    for cap in (parts["C3"], parts["C4"]):
        for number, net, direction in ((1, "3V3", 1), (2, "GND", -1)):
            pin = cap.pin(number)
            flag_pin(page, pin, net, (pin.x, pin.y + direction * 5))

    nc_marks = [parts[ref].pin(pin).set_no_connect() for ref, pin in NC]
    page.add_rectangle(at=(65, 195), width=990, height=535)
    page.add_text(TITLE, at=(77, 713))
    page.add_text("USB 2.0 FULL SPEED  |  BUS POWERED", at=(820, 713))
    for name, (caption, at, refs, _) in MODULES.items():
        page.add_text(caption, at=at)
        project.module(name, [parts[ref] for ref in refs], page=page)
    return {"usb_pair": pair, "led_channels": led_channels, "nc_marks": nc_marks,
            "rx_pullup_label": rx_pullup_label}


def check_svg(path, geometry):
    root = ET.parse(path).getroot()
    labels = {"".join(node.itertext()).strip() for node in root.iter() if node.tag.endswith("}text")}
    require({TITLE, *PARTS, "USB_DP", "USB_DM", "CC1", "CC2", "UART_TX", "UART_RX", "TX", "RX",
             *(item[0] for item in MODULES.values())} <= labels, "Native SVG is missing Test 05 text")
    elements = {node.get("id"): node for node in root.iter() if node.get("id")}
    rx_label = elements.get(geometry["rx_pullup_label"]["primitiveId"])
    require(rx_label is not None and rx_label.get("transform", "").startswith("rotate(0,"),
            "RX pull-up net label should be horizontal")
    require(all(elements.get(pin["pinId"]) is not None and elements[pin["pinId"]].get("noconnect") == "1"
                for pin in geometry["nc_marks"]), "Native SVG is missing a NC mark")
    segments = set()
    for node in root.iter():
        if node.tag.endswith("}polyline") and node.get("c_partid") == "wire":
            coords = [float(v) for v in node.get("points").replace(",", " ").split()]
            points = list(zip(coords[::2], (-y for y in coords[1::2])))
            segments.update(frozenset(pair) for pair in zip(points, points[1:]))
    lengths = {}
    for net, route in geometry["usb_pair"].items():
        require(all(frozenset((tuple(s[:2]), tuple(s[2:]))) in segments for s in route["segments"]),
                f"Incomplete native {net} route")
        lengths[net] = sum(abs(x1 - x2) + abs(y1 - y2) for x1, y1, x2, y2 in route["segments"])
    require(lengths["USB_DP"] == lengths["USB_DM"], "Schematic USB pair breaks routing symmetry")
    tx, rx = (geometry["led_channels"][channel] for channel in ("TX", "RX"))
    require(tx["drive"] == [[x1, 650 - y1, x2, 650 - y2] for x1, y1, x2, y2 in rx["drive"]] and
            tx["resistor_to_led"] == [[x1, y1 + 80, x2, y2 + 80] for x1, y1, x2, y2 in rx["resistor_to_led"]],
            "TX and RX indicator routing differs")
    ground_id = tx["ground_flag"]["primitiveId"]
    ground_x = [float(x) for node in root.iter() if node.tag.endswith("}polyline") and
                node.get("id", "").startswith(f"{ground_id}-")
                for x in node.get("points").replace(",", " ").split()[::2]]
    rx_right = max(max(segment[0], segment[2]) for segment in rx["resistor_to_led"])
    require(ground_x and min(ground_x) - rx_right >= 5, "TX ground glyph overlaps the RX activity path")
    return {"bytes": path.stat().st_size, "schematic_usb_pair_lengths": lengths,
            "indicator_routes_match": True, "tx_ground_to_rx_path_clearance_x": min(ground_x) - rx_right,
            "nc_marks": len(geometry["nc_marks"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="empty artifact directory")
    output = parser.parse_args().output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "report.json"
    stamp = time.time_ns()
    start = time.perf_counter()
    timings = {}
    with Project.create(f"Test 05 - USB-C UART - {stamp}", project_name=f"SDK-Test05-USB-UART-{stamp}",
                        description="Bus-powered USB 2.0 to 3.3 V UART with ESD and buffered activity LEDs") as project:
        page = project.sch("Schematic1/P1")
        print(f"EDA project: {project.manifest}", flush=True)
        stage = time.perf_counter()
        parts, catalog = place_parts(project, page)
        timings["library_and_placement"] = round(time.perf_counter() - stage, 3)
        print(f"Placed {len(parts)} verified library devices", flush=True)
        stage = time.perf_counter()
        geometry = draw(page, project, parts)
        timings["routing"] = round(time.perf_counter() - stage, 3)

        stage = time.perf_counter()
        electrical = page.verify_netlist(EXPECTED, unnamed=UNNAMED)
        components = page.netlist()["components"]
        nc_readback = {f"{ref}.{pin}": pin in components.get(ref, {}) and components[ref][pin] is None
                       for ref, pin in NC}
        drc = project.validate(page)
        source = page.validate_source()
        timings["validation"] = round(time.perf_counter() - stage, 3)
        report = {"test": "05", "title": TITLE, "drawing_prompt_version": "2.2",
                  "eda_project": str(project.manifest),
                  "packaged_project": f"{project.manifest.stem}/{project.manifest.name}",
                  "page": "Schematic1/P1", "page_uuid": page.scope, "catalog": catalog, "datasheets": DATASHEETS,
                  "design_notes": ["J2: 1=3V3 (output), 2=TX out, 3=RX in, 4=GND; 3.3 V logic only.",
                                   "USB-C UFP/sink uses independent 5.1 kΩ Rd and has no USB PD negotiation.",
                                   "CH340C V3 and VCC share the external 3.3 V rail. R232 is grounded for TTL UART.",
                                   "USBLC6 protects D+ and D− via paired I/O pins. Align and match the actual PCB pair separately.",
                                   "Dual inverter drives the LEDs only during low TX/RX intervals; R3 defines unplugged RX idle high."],
                  "electrical": electrical, "intentional_nc": nc_readback, "eda_drc": drc,
                  "source_format": source, "geometry": geometry, "visual_review": "pending_user_review",
                  "visual_score_out_of_100": None, "timings_seconds": timings,
                  "sdk_usage": {"explicit_uuid_inputs": 0, "sdk_bypasses": 0}}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(electrical["passed"] and all(nc_readback.values()), f"Pin netlist or NC mismatch: {report_path}")
        require(drc == [], f"EDA reported DRC findings: {report_path}")
        require(source["ok"] and source["summary"]["error"] == 0, f"Source validation failed: {report_path}")
        print("Exact pin netlist and zero DRC findings", flush=True)

        stage = time.perf_counter()
        exports = [("preview.png", FRAME, 3000), ("full-sheet.png", None, 3200)]
        for name, (_, _, _, (left, bottom, right, top)) in MODULES.items():
            region = {"minX": left, "minY": bottom, "maxX": right, "maxY": top}
            exports.append((f"{name}.png", region, 1500))
        images = {name: check_png(page.render(path=name, region=region, format="png", width=width), width)
                  for name, region, width in exports}
        images["preview.svg"] = check_svg(page.render(path="preview.svg", region=FRAME), geometry)
        timings["native_export"] = round(time.perf_counter() - stage, 3)
        root, manifest = project.root, project.manifest

    stage = time.perf_counter()
    package(root, manifest, output, images)
    shutil.copy2(Path(__file__).resolve(), output / "draw_test05.py")
    timings["packaging"] = round(time.perf_counter() - stage, 3)
    report.update(script="draw_test05.py", images=images, automated_checks="passed",
                  elapsed_seconds=round(time.perf_counter() - start, 2))
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Artifacts: {output}", flush=True)


if __name__ == "__main__":
    main()
