"""Build the Test 01 four-channel LED schematic using the public SDK and real EDA."""

import argparse
import json
import shutil
import struct
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from schematic import Project


TOP_ROW = 590
ROW_SPACING = 60
CHANNELS = (
    ("RED", "红色", "C2286", "2", "1", TOP_ROW, 330),
    ("YELLOW", "黄色", "C72038", "1", "2", TOP_ROW - ROW_SPACING, 360),
    ("GREEN", "绿色", "C2297", "2", "1", TOP_ROW - ROW_SPACING * 2, 390),
    ("WHITE", "白色", "C2290", "2", "1", TOP_ROW - ROW_SPACING * 3, 420),
)
RESISTOR = "C21190"
INPUT_HEADER = "C124379"
GROUND_NET_X, RETURN_X, GROUND_SYMBOL_X = 790, 320, 550
RETURN_Y = CHANNELS[-1][5] - ROW_SPACING
CIRCUIT_REGION = {"minX": 250, "minY": 315, "maxX": 835, "maxY": 680}
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "test-01"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def point(pin):
    return pin.x, pin.y


def draw(project, page):
    header = page.add(INPUT_HEADER, ref="J1", at=(290, 470), mirror=True, key="inputs")
    ground_pin = header.pin(5)
    require(ground_pin.x < RETURN_X < GROUND_NET_X and ground_pin.y > RETURN_Y,
            f"Unexpected ground terminal pin pose: {point(ground_pin)}, {ground_pin.side}")

    expected = {"GND": [(header.ref, "5")]}
    rows = []
    cathode_pins = []
    for i, (color, library_color, lcsc, cathode, anode, y, turn_x) in enumerate(CHANNELS, 1):
        r = page.add_centered(RESISTOR, ref=f"R{i}", center=(470, y), key=f"limit-{i}")
        # Align on the electrical pin axis, which need not coincide with the symbol anchor.
        device = project.resolve_device(lcsc)
        library_pins = {pin["pinNumber"]: pin for pin in device["geometry"]["pins"]}
        rotation = 180 if color == "WHITE" else 0
        mirror = rotation == 0
        offset_x, offset_y = library_pins[anode]["x"], library_pins[anode]["y"]
        cathode_x, cathode_y = library_pins[cathode]["x"], library_pins[cathode]["y"]
        if mirror:
            offset_x, cathode_x = -offset_x, -cathode_x
        if rotation == 180:
            offset_x, offset_y = -offset_x, -offset_y
            cathode_x, cathode_y = -cathode_x, -cathode_y
        require(cathode_y == offset_y, f"{lcsc} pins are not collinear")
        led = page.add(lcsc, ref=f"LED{i}", at=(635, y - offset_y),
                       rotation=rotation, mirror=mirror, key=f"led-{i}")
        a, k, left, right, source = led.pin(anode), led.pin(cathode), r.pin(1), r.pin(2), header.pin(i)

        require(a.name == "A" and k.name in {"K", "C"}, f"{led.ref} library polarity changed")
        require(library_color in led.properties.get("Illumination Color", ""), f"{led.ref} color mismatch")
        require(r.part == RESISTOR and r.value == "1kΩ", f"{r.ref} is not the specified 1 kΩ part")
        require(left.y == right.y == a.y == k.y == y, f"Channel {i} is not horizontally aligned")
        require(source.x < RETURN_X < turn_x < left.x < right.x < a.x < k.x < GROUND_NET_X and
                a.x < k.x and a.x == 635 + offset_x and k.x == 635 + cathode_x,
                f"Channel {i} has unexpected source pin coordinates or orientation")

        input_net = f"IN{i}"
        led_net = f"LED_{color}_A"
        fanout = page.trace(left, (turn_x, y), (turn_x, source.y), source, net=input_net)
        link = page.trace(right, a, net=led_net)
        page.add_text(color, at=(700, y + 18))
        expected[input_net] = [(header.ref, str(i)), (r.ref, "1")]
        expected[led_net] = [(r.ref, "2"), (led.ref, anode)]
        expected["GND"].append((led.ref, cathode))
        box = device["geometry"]["bodyBBox"]
        body_center_y = (box["minY"] + box["maxY"]) / 2
        body_center_y = -body_center_y if rotation == 180 else body_center_y
        body_center_x = (box["minX"] + box["maxX"]) / 2
        if mirror:
            body_center_x = -body_center_x
        if rotation == 180:
            body_center_x = -body_center_x
        led_body_center = (635 + body_center_x, y - offset_y + body_center_y)
        rows.append({"channel": i, "color": color, "led_part": lcsc, "row_y": y,
                     "led_rotation": rotation, "led_body_center": led_body_center,
                     "parts": {r.ref: r.part, led.ref: led.part}, "anode": anode, "cathode": cathode,
                     "pins_xy": {"input": point(source), "resistor_in": point(left),
                          "resistor_out": point(right), "anode": point(a), "cathode": point(k)},
                     "segments": {"input": fanout.segments, "series": link.segments}})
        cathode_pins.append(k)

    # Keep every cathode T-junction split inside the same unnamed EDA wire group.
    spine = [(GROUND_NET_X, row["row_y"]) for row in rows]
    return_path = [ground_pin, (RETURN_X, ground_pin.y), (RETURN_X, RETURN_Y),
                   (GROUND_SYMBOL_X, RETURN_Y), (GROUND_NET_X, RETURN_Y), *reversed(spine)]
    branches = list(zip(cathode_pins, spine))
    ground_wire = page.trace_connected(return_path, *branches)
    ground_symbol = page.add_net_flag("GND", at=(GROUND_SYMBOL_X, RETURN_Y))
    ground_pins = ground_symbol.get("pins", [])
    require(len(ground_pins) == 1 and (ground_pins[0]["x"], ground_pins[0]["y"]) == (GROUND_SYMBOL_X, RETURN_Y),
            "The ground symbol pin must coincide with the common return junction")
    for row, (cathode, junction) in zip(rows, branches):
        row["segments"]["cathode"] = [[*point(cathode), *junction]]
    page.add_text("FOUR-CHANNEL LED INDICATORS", at=(270, 655))
    page.add_text("1-4: INPUTS", at=(270, 530))
    page.add_text("5: COMMON RETURN", at=(270, 510))

    spacings = [top["row_y"] - bottom["row_y"] for top, bottom in zip(rows, rows[1:])]
    require(spacings == [ROW_SPACING] * (len(rows) - 1), f"Unequal row spacing: {spacings}")
    require(rows[-1]["row_y"] - RETURN_Y == ROW_SPACING and RETURN_Y % 10 == 0,
            "The common return must be one grid-aligned row below the lowest LED")
    require(len({turn_x for *_, turn_x in CHANNELS}) == len(CHANNELS),
            "Each input branch needs its own vertical breakout column")
    body_centers = [row["led_body_center"] for row in rows]
    body_y_offsets = [center_y - row["row_y"] for row, (_, center_y) in zip(rows, body_centers)]
    require(max(body_y_offsets) - min(body_y_offsets) <= 2,
            f"LED body outlines do not align with their row axes: {body_centers}")
    require(max(x for x, _ in body_centers) - min(x for x, _ in body_centers) <= 4,
            f"LED body outlines do not share one vertical alignment: {body_centers}")
    for pin in ("resistor_in", "resistor_out", "anode", "cathode"):
        require(len({row["pins_xy"][pin][0] for row in rows}) == 1, f"{pin} column is not aligned")
    require({part.ref for part in page.components} == {ref for pins in expected.values() for ref, _ in pins},
            "Unexpected component inventory in construction page")
    geometry = {"channels": rows, "row_spacing": spacings, "ground_return_y": RETURN_Y,
                "ground_wire_segments": ground_wire.segments, "ground_symbol": ground_symbol,
                "ground_symbol_anchor": [GROUND_SYMBOL_X, RETURN_Y]}
    return expected, geometry


def check_png(path, min_width):
    with path.open("rb") as image:
        header = image.read(24)
    require(header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR", f"Invalid PNG: {path}")
    width, height = struct.unpack(">II", header[16:24])
    require(width >= min_width and height > 0, f"EDA returned an undersized image: {width} x {height}")
    return {"width": width, "height": height, "bytes": path.stat().st_size}


def check_svg(path, ground_symbol):
    svg = ET.parse(path).getroot()
    require(svg.tag.endswith("}svg") and len(svg) > 2, "Invalid or empty EDA SVG")
    text = [part.strip() for part in svg.itertext()]
    labels = [*(f"IN{i}" for i in range(1, 5)),
              *(f"LED_{channel[0]}_A" for channel in CHANNELS),
              *(row[0] for row in CHANNELS)]
    require(all(label in text for label in labels), f"Missing SVG labels: {[x for x in labels if x not in text]}")
    # EDA renders the standard Ground flag with geometry and no GND text.
    flags = [node for node in svg.iter() if node.get("c_partid") == "netflag"]
    pin_id = ground_symbol["pins"][0]["pinId"]
    symbol_prefix = f"{ground_symbol['primitiveId']}-"
    require(len(flags) == 1 and
            any(node.get("c_partid") == "part_pin" and node.get("id") == pin_id for node in flags[0].iter()) and
            any(node.tag.endswith("}polyline") and node.get("id", "").startswith(symbol_prefix)
                for node in flags[0].iter()),
            "Expected one rendered ground symbol matching the EDA primitive and pin")
    require("GND" not in text, "Unexpected redundant GND text label")
    return {"bytes": path.stat().st_size, "labels_found": labels, "ground_symbol_count": len(flags)}


def render(page, ground_symbol):
    settings = (
        ("preview.png", "png", CIRCUIT_REGION, 3000),
        ("preview.svg", "svg", CIRCUIT_REGION, None),
        ("full-sheet.png", "png", None, 3200),
    )
    images = {}
    for name, fmt, region, width in settings:
        path = page.render(path=name, region=region, format=fmt, width=width)
        if fmt == "png":
            images[name] = check_png(path, width)
        else:
            images[name] = check_svg(path, ground_symbol)
    return images


def package(root, manifest, output, images):
    # Copy EDA's saved folder project as-is. The SDK sidecar contains a local-path ID.
    destination = output / manifest.stem
    shutil.copytree(root, destination, ignore=shutil.ignore_patterns(
        ".schematic-sdk.json", ".schematic-sdk.lock", *images))
    with ZipFile(output / "project.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for file in sorted(destination.rglob("*")):
            if file.is_file():
                bundle.write(file, file.relative_to(output))
    with ZipFile(output / "project.zip") as bundle:
        require(bundle.testzip() is None, "Project zip failed integrity verification")
    for name in images:
        shutil.copy2(root / name, output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="empty artifact directory")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    stamp = time.time_ns()
    with Project.create(f"Test 01 - Four-channel LED - {stamp}", project_name=f"SDK-Test01-LED-{stamp}",
                        description="Four independent active-high LED inputs with a common ground return") as project:
        page = project.sch(next(iter(project.pages)))
        print(f"EDA project: {project.manifest} ({page.info['schematic']}/{page.name})", flush=True)
        expected, geometry = draw(project, page)
        comparison = page.verify_netlist(expected)
        drc = project.validate(page)
        require(isinstance(drc, list), "DRC endpoint did not return the detailed violations list")
        report = {"test": "01", "eda_project": str(project.manifest),
                  "packaged_project": f"{project.manifest.stem}/{project.manifest.name}",
                  "page": f"{page.info['schematic']}/{page.name}", "page_uuid": page.scope,
                  "electrical": comparison, "geometry": geometry, "eda_drc": drc,
                  "visual_review": "pending_user_review",
                  "visual_feedback_applied": "公共回线与四条无名支路合为同一导线组，并在该组上放置唯一真实 GND 地符号。底部回线位于最下排 LED 的下一条等距行（60 units），与 10-unit EDA 网格对齐。"}
        report_path = output / "report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(comparison["passed"], f"Netlist contract mismatch; see {report_path}")
        require(not drc, f"EDA reported DRC violations; see {report_path}")
        print("Exact netlist match and zero DRC findings", flush=True)
        images = render(page, geometry["ground_symbol"])
        root, manifest = project.root, project.manifest

    package(root, manifest, output, images)
    report.update(images=images, elapsed_seconds=round(time.perf_counter() - started, 2),
                  automated_checks="passed")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Artifacts: {output}", flush=True)


if __name__ == "__main__":
    main()
