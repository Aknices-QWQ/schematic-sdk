import unittest
from unittest.mock import patch

from schematic.native import EDAError, NativeAdapter


class NativeAdapterTests(unittest.TestCase):
    def test_open_blank_recovers_a_session_created_before_cli_response_failure(self):
        created = {"sessionId":"new-session", "status":"alive", "origin":"cli",
                   "headless":True, "path":None}
        with patch("schematic.native._command", side_effect=[[],
                EDAError("PostQueuedCompletionStatus: invalid handle"), [created]]) as command:
            adapter = NativeAdapter.open_blank(executable="lceda-pro")
        self.assertEqual("new-session", adapter.session)
        self.assertTrue(adapter.owned)
        self.assertEqual(3, command.call_count)

    def test_open_blank_preserves_error_when_cli_did_not_create_a_session(self):
        failure = EDAError("open failed")
        with patch("schematic.native._command", side_effect=[[], failure, []]):
            with self.assertRaisesRegex(EDAError, "open failed"):
                NativeAdapter.open_blank(executable="lceda-pro")
