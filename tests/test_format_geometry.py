import unittest

from schematic.format import parse
from schematic.geometry import Relation, position, validate
from schematic.state import Conflict, State


class FormatAndGeometryTests(unittest.TestCase):
    def test_empty_body_deletes_record(self):
        document, = parse('{"type":"DOCHEAD"}||{"docType":"SCH_PAGE","uuid":"a"}|\n'
                          '{"type":"ATTR","id":"gone"}||{"value":"R1"}|\n'
                          '{"type":"ATTR","id":"gone"}|||\n'
                          '{"type":"ATTR","id":"live"}||{"value":"R2"}|\n')
        self.assertEqual(["live"], [record.identity for record in document.records])

    def test_parser_retains_multiple_documents_and_records(self):
        source = ('{"type":"DOCHEAD","ticket":1}||{"docType":"SYMBOL","uuid":"a"}|\n'
                  '{"type":"PART","ticket":2,"id":"p1"}||{"title":"Part"}|\n'
                  '{"type":"DOCHEAD","ticket":3}||{"docType":"SCH_PAGE","uuid":"b"}|\n'
                  '{"type":"META","ticket":4,"id":"META"}||{"title":"P1"}|\n')
        documents = parse(source)
        self.assertEqual(["SYMBOL", "SCH_PAGE"], [document.kind for document in documents])
        self.assertEqual("p1", documents[0].records[0].identity)
        self.assertEqual("P1", documents[1].records[0].data["title"])

    def test_constraint_recomputes_position_by_stable_id(self):
        state = State()
        source = state.add("component", geometry={"x":100, "y":50})
        target = state.add("component", geometry={"x":40, "y":10})
        relations = [Relation(source, target, "left", 30)]
        self.assertEqual(70, position(state, target, relations)["x"])

    def test_constraint_cycle_is_reported(self):
        state = State()
        first = state.add("component", geometry={"x":1,"y":1})
        second = state.add("component", geometry={"x":2,"y":2})
        with self.assertRaises(Conflict):
            validate([Relation(first, second, "left", 10), Relation(second, first, "right", 10)], state)


if __name__ == "__main__":
    unittest.main()
