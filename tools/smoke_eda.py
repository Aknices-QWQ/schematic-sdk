"""Create a disposable EDA project and exercise the real Source adapter."""

import json
import time

from schematic import EDAError, Project, wire
from schematic.state import Conflict


def main():
    with Project.create(f"SchematicSDK-Smoke-{time.time_ns()}") as project:
        print(f"project={project.manifest} session={project.adapter.session}", flush=True)
        page = project.sch(next(iter(project.pages)))
        a = page.add("C21190", ref="R901", at=(400, 400), key="resistor-a")
        same = page.add("C21190", ref="R901", at=(400, 400), key="resistor-a")
        assert same.id == a.id
        b = page.add("C21190", ref="R902", at=(500, 400))
        identity = (a.id, a.short_id, a.native_uuid, a.unique_id, a.pin(2).id)
        project.alias("test_resistor", a.id)
        with project.transaction() as edit:
            edit.rename(a.id, "R902")
            edit.rename(b.id, "R901")
            edit.move(a.id, y=410)
        assert (a.ref, b.ref, a.y) == ("R902", "R901", 410)
        project.undo()
        assert (a.ref, b.ref, a.y) == ("R901", "R902", 400)
        project.redo()
        assert (a.ref, b.ref, a.y) == ("R902", "R901", 410)
        occupied = page.add("C21190", ref="R904", at=(600, 400))
        # Simulate a concurrent write that was not in the caller's occupancy snapshot.
        # The second final update fails in Source after staging, a move, and the first final update.
        renames = project._rename_records([{"id":a.id, "old":a.ref, "new":b.ref},
                                          {"id":b.id, "old":b.ref, "new":occupied.ref}])
        move = {"identity":a.id, "primitiveId":a.native_uuid, "schematic":page.info["schematic"],
                "page":page.name, "expectedRef":a.ref, "before":dict(a.entity.geometry), "y":430}
        try:
            project.adapter.invoke({"action":"rename", "projectId":project.project_id,
                "changes":renames, "moves":[move], "currentRefs":{page.scope:[a.ref,b.ref]}})
        except EDAError as error:
            assert "rollbackFailures" not in str(error), str(error)
            project.refresh()
            assert (a.ref, b.ref, occupied.ref, a.y) == ("R902", "R901", "R904", 410), str(error)
            print(f"rollback verified: {error}", flush=True)
        else:
            raise AssertionError("expected the official API to reject an occupied designator")
        a.lock_ref()
        try:
            a.rename("R903")
        except Conflict:
            pass
        else:
            raise AssertionError("locked reference changed")
        with Project.open(project.manifest) as second:
            same = second.component("test_resistor")
            assert same.entity.metadata["ref_locked"]
            assert (same.id, same.short_id, same.native_uuid, same.unique_id, same.pin(2).id) == identity
        a.lock_ref(False)
        project.adapter.invoke({"action":"update", "projectId":project.project_id,
            "schematic":page.info["schematic"], "page":page.name, "primitiveId":a.native_uuid,
            "designator":"R903"})
        project.refresh()
        assert project.resolve("R903") == project.resolve("test_resistor") == a.id
        assert a.pin(2).id == identity[-1]
        assert page.add("C21190", ref="R901", at=(400, 400), key="resistor-a").id == a.id
        project.snapshot()
        desired = project.state.clone()
        desired.objects[occupied.id].geometry["x"] += 10
        patch = project.plan(desired)
        assert not patch.conflicts and patch.changes
        project.apply(patch)
        assert occupied.x == 610
        connection = wire(a.pin(2), b.pin(1), net="smoke_link")
        assert {pin.id for pin in connection.pins} == {a.pin(2).id, b.pin(1).id}
        print(f"wire {connection.net}: {connection.segments}", flush=True)
        violations = project.validate(page)
        for format in ("svg", "png"):
            output = project.render(page, format=format)
            assert output.stat().st_size > 0
            print(output, flush=True)
        print(json.dumps({"pages":len(project.pages), "ref":a.ref, "stable":a.id,
                          "net":connection.net, "drc_result_type":type(violations).__name__}), flush=True)


if __name__ == "__main__":
    main()
