import unittest

from schematic.identity import IdentityMap, Observation
from schematic.state import Conflict


class IdentityTests(unittest.TestCase):
    def test_designator_change_preserves_stable_identity(self):
        mapping = IdentityMap()
        before = Observation("page/device-1", "page", "component", "C123",
                             "gge8", attributes=(("Value", "1uF"),))
        stable = mapping.reconcile([before])[before.native]
        after = Observation("page/device-1", "page", "component", "C123",
                            "gge8", attributes=(("Value", "1uF"),))
        recovered = mapping.reconcile([after])[after.native]
        self.assertEqual(stable, recovered)

    def test_new_native_id_recovers_from_persisted_identity_marker(self):
        mapping = IdentityMap()
        stable = mapping.register()
        first = Observation("page/device-1", "page", "component", "C123",
                            "gge8", marker=stable, attributes=(("Value", "1uF"),))
        mapping.reconcile([first])
        second = Observation("page/device-2", "page", "component", "C123",
                             "gge9", marker=stable, attributes=(("Value", "1uF"),))
        recovered = mapping.reconcile([second])
        self.assertEqual(stable, recovered[second.native])
        self.assertEqual("page/device-2", mapping.native(stable))

    def test_new_native_id_recovers_from_unique_id(self):
        mapping = IdentityMap()
        first = Observation("page/device-1", "page", "component", "C123", "gge8")
        stable = mapping.reconcile([first])[first.native]
        second = Observation("page/device-2", "page", "component", "C123", "gge8")
        self.assertEqual(stable, mapping.reconcile([second])[second.native])

    def test_native_uuid_reuse_with_different_unique_id_is_ambiguous(self):
        mapping = IdentityMap()
        topology = (("1", "netA"),)
        first = Observation("page/device-1", "page", "component", "C123", "gge8", topology=topology)
        mapping.reconcile([first])
        second = Observation("page/device-1", "page", "component", "C123", "gge9", topology=topology)
        with self.assertRaises(Conflict):
            mapping.reconcile([second])

    def test_topology_fallback_survives_missing_unique_id(self):
        mapping = IdentityMap()
        first = Observation("page/device-1", "page", "component", "C123",
                            topology=(("1", "netA"),), attributes=(("Value", "1uF"),))
        stable = mapping.reconcile([first])[first.native]
        second = Observation("page/device-2", "page", "component", "C123",
                             topology=(("1", "netA"),), attributes=(("Value", "1uF"),))
        self.assertEqual(stable, mapping.reconcile([second])[second.native])

    def test_ambiguous_replacement_requires_resolution(self):
        mapping = IdentityMap()
        first = Observation("page/old-1", "page", "component", "C123", "gge1")
        second = Observation("page/old-2", "page", "component", "C123", "gge2")
        mapping.reconcile([first, second])
        replacement = Observation("page/new", "page", "component", "C123")
        with self.assertRaises(Conflict):
            mapping.reconcile([replacement])

    def test_short_ids_and_aliases_are_persistent(self):
        mapping = IdentityMap()
        stable = mapping.register()
        short = mapping.records[stable]["short"]
        mapping.alias("power", stable)
        reopened = IdentityMap(mapping.encode())
        self.assertEqual(stable, reopened.stable(short))
        self.assertEqual(stable, reopened.stable("power"))


if __name__ == "__main__":
    unittest.main()
