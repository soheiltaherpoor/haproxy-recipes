import importlib.util
import io
import json
import unittest
from pathlib import Path

RECIPE = Path(__file__).resolve().parent.parent / "recipes" / "07-access-log-and-peak-users"
spec = importlib.util.spec_from_file_location("peak_users", RECIPE / "peak_users.py")
pu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pu)

BASE = 1795687200  # 2026-11-26T10:00:00Z


def line(offset, ip, backend="be_app/app1", status=200, prefix=""):
    return f'{prefix}{BASE + offset} {ip} fe_app {backend} {status} 512 7 "GET /x HTTP/1.1"'


class ParseTests(unittest.TestCase):
    def test_plain_line(self):
        rec = pu.parse_line(line(5, "10.0.0.1"))
        self.assertEqual((rec["ip"], rec["frontend"], rec["backend"], rec["server"], rec["status"]),
                         ("10.0.0.1", "fe_app", "be_app", "app1", 200))
        self.assertEqual(rec["request"], "GET /x HTTP/1.1")

    def test_syslog_prefix_and_ipv6(self):
        rec = pu.parse_line(line(5, "2001:db8::1", prefix="Nov 26 10:00:05 host haproxy[812]: "))
        self.assertEqual(rec["ip"], "2001:db8::1")

    def test_no_server(self):
        rec = pu.parse_line(line(5, "10.0.0.1", backend="be_app/<NOSRV>", status=503))
        self.assertEqual((rec["server"], rec["status"]), ("<NOSRV>", 503))

    def test_garbage(self):
        for bad in ["", "hello", "[WARNING] something", "1795687200 10.0.0.1 only three fields"]:
            self.assertIsNone(pu.parse_line(bad), bad)


class WindowTests(unittest.TestCase):
    def test_distinct_ips_per_window(self):
        lines = [line(1, "a"), line(2, "a"), line(3, "b"), line(301, "a"), line(302, "b"), line(303, "c")]
        buckets, skipped = pu.windows(lines, 300)
        self.assertEqual({k - BASE: len(v) for k, v in buckets.items()}, {0: 2, 300: 3})
        self.assertEqual(skipped, 0)

    def test_filters(self):
        lines = [line(1, "a"), line(2, "b", backend="be_admin/x"), line(3, "c")]
        b, _ = pu.windows(lines, 300, backend="be_app")
        self.assertEqual(len(b[BASE]), 2)
        b, _ = pu.windows(lines, 300, frontend="nope")
        self.assertEqual(len(b), 0)

    def test_date_filter_is_utc(self):
        lines = [line(0, "a"), line(86400, "b")]
        b, _ = pu.windows(lines, 300, date="2026-11-27")
        self.assertEqual([len(v) for v in b.values()], [1])

    def test_skipped_counted(self):
        _, skipped = pu.windows(["noise", line(1, "a"), "more noise"], 300)
        self.assertEqual(skipped, 2)


class CliTests(unittest.TestCase):
    def run_cli(self, text, *args):
        out = io.StringIO()
        code = pu.main(list(args), stdin=io.StringIO(text), stdout=out)
        return code, out.getvalue()

    def test_text_output_and_ordering(self):
        text = "\n".join([line(1, "a"), line(301, "a"), line(302, "b"), line(601, "a")])
        code, out = self.run_cli(text, "--top", "2")
        self.assertEqual(code, 0)
        rows = out.strip().splitlines()[1:]
        self.assertEqual(rows[0], "2026-11-26T10:05:00Z  2")
        self.assertEqual(len(rows), 2)

    def test_json_output(self):
        code, out = self.run_cli(line(1, "a") + "\nnoise\n", "--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["top"], [{"start": "2026-11-26T10:00:00Z", "distinct_ips": 1}])
        self.assertEqual(data["skipped_lines"], 1)

    def test_empty_input_fails(self):
        code, _ = self.run_cli("nothing useful\n")
        self.assertEqual(code, 1)

    def test_sample_log_in_recipe(self):
        out = io.StringIO()
        code = pu.main([str(RECIPE / "sample.log"), "--top", "3"], stdout=out)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip().splitlines()[1:],
                         ["2026-11-26T10:05:00Z  8", "2026-11-26T10:10:00Z  4", "2026-11-26T10:00:00Z  3"])


if __name__ == "__main__":
    unittest.main()
