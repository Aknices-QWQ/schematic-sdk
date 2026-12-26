import tempfile
import unittest
from pathlib import Path

from tools.draw_test01 import CHANNELS, GROUND_NET_X, GROUND_SYMBOL_X, RETURN_X, RETURN_Y, ROW_SPACING, check_svg


class Test01LayoutTests(unittest.TestCase):
    def test_feedback_spacing_uses_grid_aligned_sixty_unit_rows(self):
        row_positions = [channel[5] for channel in CHANNELS]
        self.assertEqual([60, 60, 60], [top - bottom for top, bottom in zip(row_positions, row_positions[1:])])
        self.assertEqual(60, ROW_SPACING)

    def test_input_breakout_columns_are_distinct(self):
        turn_columns = [channel[6] for channel in CHANNELS]
        self.assertEqual(len(CHANNELS), len(set(turn_columns)))

    def test_return_line_uses_the_next_grid_aligned_led_row(self):
        self.assertEqual(ROW_SPACING, CHANNELS[-1][5] - RETURN_Y)
        for coordinate in (RETURN_Y, RETURN_X, GROUND_SYMBOL_X, GROUND_NET_X):
            self.assertEqual(0, coordinate % 10)
        self.assertLess(RETURN_X, GROUND_SYMBOL_X)
        self.assertLess(GROUND_SYMBOL_X, GROUND_NET_X)

    def test_preview_requires_ground_symbol_geometry_instead_of_gnd_text(self):
        labels = [*(f"IN{i}" for i in range(1, 5)), *(f"LED_{c[0]}_A" for c in CHANNELS),
                  *(c[0] for c in CHANNELS)]
        text = "".join(f"<text>{label}</text>" for label in labels)
        symbol = '<g c_partid="netflag"><g id="ground-e15" c_partid="part_pin"/>' \
                 '<polyline id="ground-e41" points="540 -340 560 -340"/></g>'
        ground = {"primitiveId": "ground", "pins": [{"pinId": "ground-e15"}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preview.svg"
            path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg">{text}<text>GND</text></svg>')
            with self.assertRaisesRegex(RuntimeError, "ground symbol"):
                check_svg(path, ground)
            path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg">{text}{symbol}</svg>')
            self.assertEqual(1, check_svg(path, ground)["ground_symbol_count"])
