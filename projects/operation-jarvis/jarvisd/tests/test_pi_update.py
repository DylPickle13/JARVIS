"""Pi release check: fixture files and fake fetchers only; no network or installs."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from daemon_loader import load_daemon
jarvisd = load_daemon("jarvisd_pi_update_test")


class PiUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.installed("1.9.1")
        self.patchers = [
            mock.patch.object(jarvisd, "PI_INSTALL_ROOT", self.root),
            mock.patch.dict(jarvisd._PI_LATEST, {"version": None, "checkedAt": None,
                                                 "attemptedAt": None, "error": None}),
        ]
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()
        self.temp.cleanup()

    def installed(self, value):
        (self.root / "current-version").write_text(value)

    def test_newer_release_is_available_and_check_is_cached(self):
        fetch = mock.Mock(return_value="1.10.0")
        result = jarvisd._pi_update(now=1000.0, fetch=fetch)
        self.assertEqual((result["ok"], result["installedVersion"], result["latestVersion"],
                          result["updateAvailable"], result["latestStale"]),
                         (True, "1.9.1", "1.10.0", True, False))
        self.assertEqual(result["latestCheckedAt"], "1970-01-01T00:16:40Z")
        # A local file changes immediately; the release check stays hourly.
        self.installed("1.10.0\n")
        result = jarvisd._pi_update(now=1000.0 + 3599, fetch=fetch)
        self.assertEqual(fetch.call_count, 1)
        self.assertFalse(result["updateAvailable"])
        self.assertEqual(result["latestAgeSeconds"], 3599.0)
        jarvisd._pi_update(now=1000.0 + 3600, fetch=fetch)
        self.assertEqual(fetch.call_count, 2)

    def test_semver_precedence_not_string_order(self):
        cases = (("1.10.0", "1.9.9", True), ("1.9.1", "1.9.1", False), ("1.9.0", "1.9.1", False),
                 ("2.0.0", "2.0.0-rc.1", True), ("2.0.0-rc.2", "2.0.0-rc.10", False),
                 ("2.0.0-rc.1", "2.0.0-beta", True), ("1.9.1+build.2", "1.9.1", False))
        for latest, installed, expected in cases:
            with self.subTest(latest=latest, installed=installed):
                self.assertEqual(jarvisd._pi_version_key(latest) > jarvisd._pi_version_key(installed), expected)

    def test_failed_or_expired_check_is_not_evidence_of_an_update(self):
        failing = mock.Mock(side_effect=OSError("network body must not leak"))
        result = jarvisd._pi_update(now=50.0, fetch=failing)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["updateAvailable"])
        self.assertEqual(result["latestError"], "Latest Pi version check failed")
        self.assertNotIn("leak", json.dumps(result))
        # Failure retries sooner than the hourly success cadence.
        jarvisd._pi_update(now=50.0 + 599, fetch=failing)
        self.assertEqual(failing.call_count, 1)
        ok = mock.Mock(return_value="1.10.0")
        self.assertTrue(jarvisd._pi_update(now=50.0 + 600, fetch=ok)["updateAvailable"])
        # A failed refresh keeps the last result only while it is fresh.
        result = jarvisd._pi_update(now=650.0 + 3600, fetch=failing)
        self.assertTrue(result["updateAvailable"])
        result = jarvisd._pi_update(now=650.0 + jarvisd.PI_LATEST_FRESH_SECONDS + 1, fetch=failing)
        self.assertIsNone(result["updateAvailable"])
        self.assertTrue(result["latestStale"])

    def test_invalid_or_missing_installed_version_fails_closed(self):
        fetch = mock.Mock(return_value="1.10.0")
        for content in ("", "../1.9.1", "1.9", "x" * 200, "1.9.1; rm -rf /"):
            with self.subTest(content=content):
                self.installed(content)
                jarvisd._PI_LATEST.update(attemptedAt=None)
                result = jarvisd._pi_update(now=10.0, fetch=fetch)
                self.assertFalse(result["ok"])
                self.assertIsNone(result["installedVersion"])
                self.assertIsNone(result["updateAvailable"])
        (self.root / "current-version").unlink()
        (self.root / "current-version").symlink_to(self.root / "elsewhere")
        (self.root / "elsewhere").write_text("1.9.1")
        self.assertIsNone(jarvisd._pi_installed_version())

    def test_fetch_accepts_only_bounded_version_payloads(self):
        class Response:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return self.body[:limit]

        for body, expected in ((b'{"ok":true,"version":"1.10.0","packageName":"x"}', "1.10.0"),
                               (b'{"version":" 1.10.0 "}', "1.10.0")):
            with mock.patch.object(jarvisd.urllib.request, "urlopen", return_value=Response(body)):
                self.assertEqual(jarvisd._fetch_pi_latest_version(), expected)
        for body in (b'{"version":"latest"}', b'[]', b'{"version":"1.10.0<script>"}',
                     b'{"version":"' + b'1' * (jarvisd.PI_LATEST_MAX_BYTES + 10) + b'"}'):
            with self.subTest(body=body[:40]):
                with mock.patch.object(jarvisd.urllib.request, "urlopen", return_value=Response(body)):
                    with self.assertRaises(ValueError):
                        jarvisd._fetch_pi_latest_version()
        with mock.patch.dict(jarvisd.os.environ, {"PI_OFFLINE": "1"}), \
             mock.patch.object(jarvisd.urllib.request, "urlopen") as urlopen:
            with self.assertRaises(RuntimeError):
                jarvisd._fetch_pi_latest_version()
            urlopen.assert_not_called()

    def test_coordinator_marks_pi_update_noncritical(self):
        self.assertIn("piUpdate", jarvisd.StateCoordinator.NONCRITICAL_SUBSYSTEMS)
        coordinator = jarvisd.StateCoordinator()
        self.assertIs(coordinator.collectors["piUpdate"], jarvisd._pi_update)
        self.assertEqual(coordinator.intervals["piUpdate"], 10.0)

    def test_session_rows_report_only_valid_running_versions(self):
        self.assertEqual(jarvisd._mobile_pi_state(3, "idle", None, "1.9.1"),
                         {"sessionID": 3, "lifecycle": "idle", "active": False, "piVersion": "1.9.1"})
        for value in (None, 1.9, "", "1.9.1\n", "v1.9.1", "x" * 70):
            with self.subTest(value=value):
                self.assertNotIn("piVersion", jarvisd._mobile_pi_state(3, "idle", None, value))

    def test_session_rows_carry_version_from_fresh_status(self):
        payload = {"version": 2, "pid": 222, "source": "pi-extension-local-session-status",
                   "lifecycle": "running", "piVersion": "1.10.0", "sessionFile": "",
                   "updatedAt": jarvisd.dt.datetime.now(jarvisd.dt.timezone.utc).isoformat()}
        status = self.root / "status"
        status.mkdir()
        (status / "222-session.json").write_text(json.dumps(payload))
        listing = "".join(f"{name}\t0\t{222 if session_id == 2 else 9_000 + session_id}\n"
                          for session_id, name in jarvisd.MOBILE_TMUX_SESSIONS)
        completed = subprocess.CompletedProcess([], 0, stdout=listing, stderr="")
        with mock.patch.object(jarvisd, "PI_LOCAL_SESSIONS", status), \
             mock.patch.object(jarvisd.subprocess, "run", return_value=completed):
            rows = jarvisd._mobile_pi_session_states()
        self.assertEqual(rows[1]["piVersion"], "1.10.0")
        self.assertEqual(rows[1]["lifecycle"], "running")
        self.assertNotIn("piVersion", rows[0])


if __name__ == "__main__":
    unittest.main()
