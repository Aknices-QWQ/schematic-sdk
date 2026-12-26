import unittest
from unittest.mock import MagicMock, Mock, call

from schematic import decoupling_bank
from schematic.layout import Layout, LayoutItem


class DecouplingBankTests(unittest.TestCase):
    def test_places_planned_parts_at_an_explicit_center_without_eda_writes(self):
        layout = Layout(None, grid=5)
        parts = [LayoutItem(layout, f"C{i}", "C1525", {}) for i in range(1, 5)]
        self.assertEqual(parts, decoupling_bank(iter(parts), at=(100, 50), pitch=30))
        self.assertEqual([(55, 50), (85, 50), (115, 50), (145, 50)],
                         [(part.x, part.y) for part in parts])

    def test_original_below_option_preserves_horizontal_center_and_uses_transaction(self):
        project = MagicMock()
        transaction = project.transaction.return_value.__enter__.return_value
        parts = [Mock(x=x, project=project, id=ref) for x, ref in ((80, "C1"), (100, "C2"))]
        self.assertEqual(parts, decoupling_bank(parts, below=Mock(y=200), pitch=40))
        self.assertEqual([call("C1", x=70, y=160), call("C2", x=110, y=160)],
                         transaction.move.call_args_list)
