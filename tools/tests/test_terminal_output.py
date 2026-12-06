"""Complete-row updates reduce output volume and repair stale terminal rows."""

import io
import unittest
from unittest.mock import patch

from engine.render import TerminalOutput


def frame(first="first", second="second"):
    return "\x1b[?2026h\x1b[?7l\x1b[H\x1b[1;1f" + first + "\x1b[0m\x1b[K\x1b[2;1f" + second + "\x1b[0m\x1b[K\x1b[0m\x1b[?7h\x1b[?2026l"


class TerminalOutputTests(unittest.TestCase):
    def test_only_changed_rows_are_sent_and_each_row_resets_color(self):
        stream = io.StringIO()
        writer = TerminalOutput(stream)
        with patch("engine.render.time.monotonic", return_value=1):
            writer.write(frame())
            first = stream.getvalue()
            writer.write(frame())
            self.assertEqual(stream.getvalue(), first)
            writer.write(frame(second="changed"))
        delta = stream.getvalue()[len(first):]
        self.assertNotIn("\x1b[1;1f", delta)
        self.assertIn("\x1b[2;1f\x1b[0mchanged", delta)
        self.assertTrue(delta.endswith("\x1b[?2026l"))
        self.assertNotIn("\r\n", delta)

    def test_periodic_repair_and_resize_resend_all_rows(self):
        stream = io.StringIO()
        writer = TerminalOutput(stream)
        with patch("engine.render.time.monotonic", return_value=1):
            writer.write(frame())
        first = len(stream.getvalue())
        with patch("engine.render.time.monotonic", return_value=3):
            writer.write(frame())
            self.assertIn("\x1b[1;1f", stream.getvalue()[first:])
            writer.invalidate()
            second = len(stream.getvalue())
            writer.write(frame())
        self.assertIn("\x1b[2;1f", stream.getvalue()[second:])


if __name__ == "__main__":
    unittest.main()
