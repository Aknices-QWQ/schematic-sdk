import unittest

from schematic.numbering import Numbering, plan
from schematic.state import Conflict, State


class NumberingTests(unittest.TestCase):
    def make_state(self):
        state = State()
        first_page = state.add("page", data={"name":"P1"})
        second_page = state.add("page", data={"name":"P2"})
        components = []
        for reference, page, x in (("R9", first_page, 100), ("R1", first_page, 20),
                                   ("R4", second_page, 50), ("R20", first_page, 200)):
            components.append(state.add("component", data={"ref":reference, "page":page},
                                        geometry={"x":x, "y":10}))
        return state, first_page, second_page, components

    def test_coordinate_order_is_deterministic_and_per_page(self):
        state, first, second, identities = self.make_state()
        changes = plan(state, Numbering())
        by_id = {identity:item.data["ref"] for identity, item in state.select("component")}
        by_id.update({change["id"]:change["new"] for change in changes})
        self.assertEqual("R1", by_id[identities[1]])
        self.assertEqual("R2", by_id[identities[0]])
        self.assertEqual("R3", by_id[identities[3]])
        self.assertEqual("R1", by_id[identities[2]])

    def test_locked_reference_is_reserved(self):
        state, first_page, _, identities = self.make_state()
        changes = plan(state, Numbering(scope=first_page, locked=frozenset({identities[1]})))
        self.assertNotIn(identities[1], {change["id"] for change in changes})
        self.assertNotIn("R1", {change["new"] for change in changes})

    def test_prefix_filter_and_custom_start(self):
        state, _, _, identities = self.make_state()
        changes = plan(state, Numbering(start=10, prefix="C"))
        self.assertEqual({"C10", "C11", "C12"}, {change["new"] for change in changes})
        self.assertTrue(all(change["id"] in identities for change in changes))

    def test_duplicate_current_references_are_detected(self):
        state, first, _, _ = self.make_state()
        identity = state.add("component", data={"ref":"R1", "page":first}, geometry={"x":500})
        with self.assertRaises(Conflict):
            plan(state, Numbering(locked=frozenset({identity})))

    def test_bad_range_is_rejected(self):
        state, _, _, _ = self.make_state()
        with self.assertRaises(ValueError):
            plan(state, Numbering(step=0))

    def test_repeated_numbering_at_same_coordinate_is_idempotent(self):
        state = State()
        for number in range(1, 13):
            state.add("component", data={"ref":f"R{number}"}, geometry={"x":10,"y":10})
        for change in plan(state, Numbering()):
            state.objects[change["id"]].data["ref"] = change["new"]
        self.assertEqual([], plan(state, Numbering()))


if __name__ == "__main__":
    unittest.main()
