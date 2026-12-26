import unittest

from schematic.state import Conflict, Entity, State, apply_patch, plan
from schematic.netlist import compare, parse


class StateTests(unittest.TestCase):
    def test_netlist_contract_checks_exact_membership(self):
        actual = parse({"projectId":"p", "components":{
            "gge1":{"props":{"Designator":"J1"}, "pinInfoMap":{
                "1":{"net":"IN1"}, "2":{"net":"GND"}}},
            "gge2":{"props":{"Designator":"R1"}, "pinInfoMap":{
                "1":{"net":"IN1"}, "2":{"net":"LED1"}}}}})
        self.assertTrue(compare(actual, {"IN1":[("J1","1"),("R1","1")],
                                "GND":[("J1","2")], "LED1":[("R1","2")]})["passed"])
        report = compare(actual, {"IN1":[("J1","1")], "GND":[("J1","2")]})
        self.assertFalse(report["passed"])
        self.assertEqual([("R1","1")], report["unexpected"]["IN1"])

    def test_netlist_contract_rejects_a_pin_claimed_by_two_nets(self):
        actual = parse({"components":{}})
        with self.assertRaises(Conflict):
            compare(actual, {"A":[("R1","1")], "B":[("R1","1")]})

    def test_netlist_does_not_merge_duplicate_designators(self):
        component = {"props": {"Designator": "R1"}, "pinInfoMap": {}}
        with self.assertRaises(Conflict):
            parse({"components": {"gge1": component, "gge2": component}})

    def test_netlist_contract_does_not_split_a_bare_pin_string(self):
        with self.assertRaises(ValueError):
            compare(parse({"components": {}}), {"A": ["R1"]})

    def make_state(self):
        state = State()
        page = state.add("page", data={"name":"P1"})
        component = state.add("component", data={"ref":"R1", "page":page},
                             geometry={"x":100, "y":100}, links={"page":[page]})
        return state, page, component

    def test_three_way_merge_preserves_unrelated_manual_changes(self):
        base, page, component = self.make_state()
        current = base.clone()
        current.objects[component].data["ref"] = "R8"
        current.objects[component].data["note"] = "human"
        desired = base.clone()
        desired.objects[component].geometry["x"] = 200
        patch = plan(base, current, desired, "revision")
        merged = apply_patch(current, patch)
        self.assertEqual("R8", merged.objects[component].data["ref"])
        self.assertEqual("human", merged.objects[component].data["note"])
        self.assertEqual(200, merged.objects[component].geometry["x"])

    def test_same_property_change_reports_conflict(self):
        base, _, component = self.make_state()
        current = base.clone()
        current.objects[component].data["ref"] = "R8"
        desired = base.clone()
        desired.objects[component].data["ref"] = "R9"
        patch = plan(base, current, desired, "revision")
        self.assertEqual(1, len(patch.conflicts))
        self.assertEqual([component, "data", "ref"], patch.conflicts[0]["path"])

    def test_stale_patch_is_rejected(self):
        base, _, component = self.make_state()
        desired = base.clone()
        desired.objects[component].geometry["x"] = 200
        patch = plan(base, base, desired, "revision")
        current = base.clone()
        current.objects[component].geometry["x"] = 300
        with self.assertRaises(Conflict):
            apply_patch(current, patch)

    def test_missing_references_and_page_local_duplicate_refs_are_checked(self):
        state, page, component = self.make_state()
        state.objects[component].links["missing"] = ["gone"]
        with self.assertRaises(Conflict):
            state.check()
        state.objects[component].links["missing"] = []
        duplicate = state.add("component", data={"ref":"R1", "page":page})
        with self.assertRaises(Conflict):
            state.check()
        state.objects[duplicate].data["page"] = state.add("page", data={"name":"P2"})
        state.check()


class UnnamedNetTests(unittest.TestCase):
    def setUp(self):
        self.named = {"GND": [("J1", "2"), ("LED1", "2")]}
        self.series = {"LED_A": [("R2", "2"), ("LED1", "1")]}
        self.actual = {"components": {"J1": {}, "R2": {}, "LED1": {}},
                       "nets": {"GND": self.named["GND"], "EDA-generated": self.series["LED_A"]}}

    def test_unnamed_net_is_matched_by_exact_pin_membership(self):
        result = compare(self.actual, self.named, unnamed=self.series)
        self.assertTrue(result["passed"])
        self.assertEqual({"LED_A": "EDA-generated"}, result["unnamed_net_names"])

    def test_extra_pin_or_split_unnamed_net_fails(self):
        for nets in ({"EDA-generated": [*self.series["LED_A"], ("J1", "1")]},
                     {"N1": [("R2", "2")], "N2": [("LED1", "1")]}):
            with self.subTest(nets=nets):
                self.actual["nets"] = {**self.named, **nets}
                result = compare(self.actual, self.named, unnamed=self.series)
                self.assertFalse(result["passed"])
                self.assertIn("LED_A", result["missing"])
                self.assertEqual(set(nets), result["unexpected"].keys())

    def test_named_net_cannot_be_reused_for_an_unnamed_expectation(self):
        self.actual["nets"] = {"GND": self.series["LED_A"]}
        result = compare(self.actual, self.named, unnamed=self.series)
        self.assertFalse(result["passed"])
        self.assertIn("LED_A", result["missing"])


if __name__ == "__main__":
    unittest.main()
