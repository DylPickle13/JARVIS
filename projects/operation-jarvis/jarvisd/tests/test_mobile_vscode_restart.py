import datetime as dt
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[2] / "jarvis-app" / "scripts" / "jarvis-mobile-vscode-restart.py"
spec = importlib.util.spec_from_file_location("jarvis_mobile_vscode_restart", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
restart = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = restart
spec.loader.exec_module(restart)


class MobileVscodeRestartTests(unittest.TestCase):
    def fixture(self, *, lifecycle_by_slot=None, now=None):
        root = Path(self.tempdir.name) / "JARVIS"
        (root / ".pi" / "runtime" / "local-pi-sessions").mkdir(parents=True)
        (root / "projects").mkdir()
        home = Path(self.tempdir.name) / "home"
        session_dir = restart.session_directory(root, home)
        session_dir.mkdir(parents=True)
        status_dir = root / ".pi" / "runtime" / "local-pi-sessions"
        now = now or dt.datetime(2026, 9, 4, 18, 0, tzinfo=dt.timezone.utc)
        lifecycle_by_slot = lifecycle_by_slot or {}
        pane_lines = []
        session_files = {}
        for slot, name in restart.SLOT_NAMES.items():
            pid = 10_000 + slot
            pane_id = f"%{slot - 1}"
            session_file = session_dir / f"2026-09-04T18-00-00-000Z_slot{slot}.jsonl"
            session_file.write_text("{\"type\":\"session\"}\n", encoding="utf-8")
            session_files[slot] = session_file
            payload = {
                "version": 2,
                "id": f"local:{pid}",
                "pid": pid,
                "lifecycle": lifecycle_by_slot.get(slot, "idle"),
                "source": restart.STATUS_SOURCE,
                "reason": "test",
                "cwd": str(root),
                "sessionFile": str(session_file),
                "updatedAt": now.isoformat().replace("+00:00", "Z"),
            }
            (status_dir / f"{pid}-session.json").write_text(json.dumps(payload), encoding="utf-8")
            pane_lines.append(f"{name}\t0\t0\t{pane_id}\t0\t{pid}\t80\t24")
        return root, status_dir, session_dir, now, "\n".join(pane_lines), session_files

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tempdir.cleanup()

    def test_snapshots_bind_fixed_panes_to_their_exact_session_files(self):
        root, status_dir, session_dir, now, pane_output, session_files = self.fixture()
        snapshots = restart.snapshots_from_panes(
            pane_output,
            project_root=root,
            status_dir=status_dir,
            expected_session_dir=session_dir,
            now=now,
        )

        self.assertEqual([item.slot for item in snapshots], list(range(1, 11)))
        self.assertEqual([item.pane_id for item in snapshots], [f"%{i}" for i in range(10)])
        self.assertEqual([item.session_file for item in snapshots], [session_files[index] for index in range(1, 11)])
        self.assertTrue(all(item.lifecycle == "idle" for item in snapshots))

    def test_quit_slot_is_recreated_without_guessing_history(self):
        root, status_dir, session_dir, now, output, files = self.fixture()
        output = "\n".join(line for line in output.splitlines() if not line.startswith("jarvis-ios-2\t"))
        (status_dir / "10002-session.json").unlink()
        snapshots = restart.snapshots_from_panes(
            output, project_root=root, status_dir=status_dir,
            expected_session_dir=session_dir, now=now)
        missing = snapshots[1]
        self.assertEqual(missing.pane_id, "")
        self.assertEqual(missing.session_file.parent, session_dir)
        self.assertNotIn(missing.session_file, files.values())
        args = restart.respawn_arguments(missing, root)
        self.assertEqual(args[:4], ["new-session", "-d", "-s", "jarvis-ios-2"])
        self.assertIn(str(missing.session_file), args[-1])
        self.assertNotIn("--continue", args[-1])
        self.assertEqual(snapshots[0].session_file, files[1])

    def test_dead_slot_without_descriptor_respawns_in_place(self):
        root, status_dir, session_dir, now, output, _ = self.fixture()
        output = output.replace("%1\t0\t10002", "%1\t1\t10002")
        (status_dir / "10002-session.json").unlink()
        snapshots = restart.snapshots_from_panes(
            output, project_root=root, status_dir=status_dir,
            expected_session_dir=session_dir, now=now)
        self.assertEqual(snapshots[1].pane_id, "%1")
        self.assertEqual(restart.respawn_arguments(snapshots[1], root)[0], "respawn-pane")

    def test_all_quit_slots_get_distinct_explicit_sessions(self):
        root, status_dir, session_dir, now, _, _ = self.fixture()
        snapshots = restart.snapshots_from_panes(
            "", project_root=root, status_dir=status_dir,
            expected_session_dir=session_dir, now=now)
        self.assertEqual(len({s.session_file for s in snapshots}), 10)
        self.assertTrue(all(not s.pane_id for s in snapshots))

    def test_missing_slot_does_not_bypass_busy_live_slot(self):
        root, status_dir, session_dir, now, output, _ = self.fixture(lifecycle_by_slot={3: "running"})
        output = "\n".join(line for line in output.splitlines() if not line.startswith("jarvis-ios-2\t"))
        with self.assertRaisesRegex(restart.RestartError, "non-idle"):
            restart.snapshots_from_panes(
                output, project_root=root, status_dir=status_dir,
                expected_session_dir=session_dir, now=now)

    def test_new_sessions_are_quiescent_and_preserve_exact_history_paths(self):
        root, status_dir, session_dir, now, pane_output, session_files = self.fixture(
            lifecycle_by_slot={1: "new", 7: "new", 8: "new", 9: "new", 10: "new"})
        snapshots = restart.snapshots_from_panes(
            pane_output, project_root=root, status_dir=status_dir,
            expected_session_dir=session_dir, now=now)
        self.assertEqual([item.session_file for item in snapshots], list(session_files.values()))
        self.assertEqual(snapshots[8].lifecycle, "new")
        self.assertEqual(snapshots[9].lifecycle, "new")

    def test_legacy_waiting_and_unknown_still_block_restart(self):
        root, status_dir, session_dir, now, pane_output, _ = self.fixture()
        status_path = status_dir / "10009-session.json"
        payload = json.loads(status_path.read_text())
        for lifecycle in ("waiting", "unknown", "running", "compacting"):
            with self.subTest(lifecycle=lifecycle):
                payload["lifecycle"] = lifecycle
                status_path.write_text(json.dumps(payload))
                with self.assertRaisesRegex(restart.RestartError, "non-idle"):
                    restart.snapshots_from_panes(
                        pane_output, project_root=root, status_dir=status_dir,
                        expected_session_dir=session_dir, now=now)

    def test_task_catalog_has_only_two_visible_actions_and_ten_hidden_attachments(self):
        catalog = json.loads((SCRIPT_PATH.parent.parent / "config/jarvis-mobile-vscode-tasks.json").read_text())
        tasks = {task["label"]: task for task in catalog["tasks"]}
        visible = [task for task in tasks.values() if not task.get("hide", False)]
        self.assertEqual([task["label"] for task in visible], [
            "JARVIS: Show all 10 Pi sessions", "JARVIS: Restart and show all 10 Pi sessions"])
        show, restart_task = visible
        self.assertEqual(len(show["dependsOn"]), 10)
        self.assertEqual(len(set(show["dependsOn"])), 10)
        self.assertEqual(restart_task["dependsOn"][1:], show["dependsOn"])
        self.assertEqual(restart_task["dependsOrder"], "sequence")
        worker = tasks[restart_task["dependsOn"][0]]
        self.assertTrue(worker["hide"])
        self.assertEqual(worker["type"], "process")
        self.assertEqual(worker["args"][0], "-u")
        self.assertFalse(worker["presentation"]["close"])
        self.assertFalse(worker["presentation"]["clear"])
        groups = {}
        for label in show["dependsOn"]:
            task = tasks[label]
            self.assertTrue(task["hide"])
            self.assertEqual(task["runOptions"]["instanceLimit"], 1)
            self.assertIn("attach-session -f ignore-size", task["command"])
            self.assertNotIn("respawn", task["command"])
            groups.setdefault(task["presentation"]["group"], []).append(label)
        self.assertEqual(sorted(map(len, groups.values())), [1, 3, 3, 3])
        for name in restart.SLOT_NAMES.values():
            self.assertEqual(sum(f"-t '={name}:'" in tasks[label]["command"] for label in show["dependsOn"]), 1)

    def test_any_non_idle_slot_refuses_the_whole_restart(self):
        root, status_dir, session_dir, now, pane_output, _ = self.fixture(lifecycle_by_slot={10: "running"})

        with self.assertRaisesRegex(restart.RestartError, r"slot 10 .*running"):
            restart.snapshots_from_panes(
                pane_output,
                project_root=root,
                status_dir=status_dir,
                expected_session_dir=session_dir,
                now=now,
            )

    def test_stale_status_refuses_without_guessing_a_session(self):
        stale_now = dt.datetime(2026, 9, 4, 17, 59, 40, tzinfo=dt.timezone.utc)
        root, status_dir, session_dir, now, pane_output, _ = self.fixture(now=stale_now)
        current = now + dt.timedelta(seconds=11)

        with self.assertRaisesRegex(restart.RestartError, "stale"):
            restart.snapshots_from_panes(
                pane_output,
                project_root=root,
                status_dir=status_dir,
                expected_session_dir=session_dir,
                now=current,
            )

    def test_empty_current_session_path_is_valid(self):
        root, status_dir, session_dir, now, pane_output, session_files = self.fixture()
        session_files[5].unlink()

        snapshots = restart.snapshots_from_panes(
            pane_output,
            project_root=root,
            status_dir=status_dir,
            expected_session_dir=session_dir,
            now=now,
        )
        self.assertEqual(snapshots[4].session_file, session_files[5])
        self.assertFalse(snapshots[4].session_file.exists())

    def test_session_path_must_stay_inside_the_fixed_project_directory(self):
        root, status_dir, session_dir, now, pane_output, _ = self.fixture()
        outside = Path(self.tempdir.name) / "outside.jsonl"
        outside.write_text("not selected", encoding="utf-8")
        status_path = status_dir / "10001-session.json"
        payload = json.loads(status_path.read_text(encoding="utf-8"))
        payload["sessionFile"] = str(outside)
        status_path.write_text(json.dumps(payload), encoding="utf-8")

        with self.assertRaisesRegex(restart.RestartError, "outside"):
            restart.snapshots_from_panes(
                pane_output,
                project_root=root,
                status_dir=status_dir,
                expected_session_dir=session_dir,
                now=now,
            )

    def test_newest_descriptor_wins_for_a_process_that_switched_sessions(self):
        root, status_dir, session_dir, now, pane_output, session_files = self.fixture()
        old_path = status_dir / "10001-old.json"
        newest_path = status_dir / "10001-new.json"
        old_payload = json.loads((status_dir / "10001-session.json").read_text(encoding="utf-8"))
        old_payload["updatedAt"] = (now - dt.timedelta(seconds=2)).isoformat().replace("+00:00", "Z")
        old_path.write_text(json.dumps(old_payload), encoding="utf-8")
        new_session = session_dir / "2026-09-04T18-01-00-000Z_new.jsonl"
        new_session.write_text("{\"type\":\"session\"}\n", encoding="utf-8")
        newest_payload = dict(old_payload)
        newest_payload["updatedAt"] = now.isoformat().replace("+00:00", "Z")
        newest_payload["sessionFile"] = str(new_session)
        newest_path.write_text(json.dumps(newest_payload), encoding="utf-8")
        (status_dir / "10001-session.json").unlink()

        snapshots = restart.snapshots_from_panes(
            pane_output,
            project_root=root,
            status_dir=status_dir,
            expected_session_dir=session_dir,
            now=now,
        )
        self.assertEqual(snapshots[0].session_file, new_session)
        self.assertNotEqual(snapshots[0].session_file, session_files[0 + 1])

    def test_respawn_command_has_fixed_identity_and_no_tmux_server_kill(self):
        root, status_dir, session_dir, now, pane_output, session_files = self.fixture()
        snapshots = restart.snapshots_from_panes(
            pane_output,
            project_root=root,
            status_dir=status_dir,
            expected_session_dir=session_dir,
            now=now,
        )
        arguments = restart.respawn_arguments(snapshots[0], root)

        self.assertEqual(arguments[:6], ["respawn-pane", "-k", "-c", str(root), "-t", "=jarvis-ios:0.0"])
        self.assertIn("--tui-mode regular", arguments[6])
        self.assertIn(f"--session {session_files[0 + 1]}", arguments[6])
        self.assertIn("-u SSH_CONNECTION", arguments[6])
        self.assertNotIn("kill-session", arguments[6])
        self.assertNotIn("kill-server", arguments[6])

    def test_child_reenters_project_from_deleted_server_cwd(self):
        # Reproduce the stale cwd of the long-lived live tmux server without
        # touching it. Exercise quoting and exec/PID preservation as well.
        root = Path(self.tempdir.name) / "project with ' quotes"
        root.mkdir()
        deleted = Path(self.tempdir.name) / "deleted-build"
        deleted.mkdir()
        fake_pi = Path(self.tempdir.name) / "fake-pi"
        fake_pi.write_text(
            "#!/usr/bin/python3\nimport json, os, sys\n"
            "print(json.dumps([os.getcwd(), os.getpid(), sys.argv[1:]]))\n"
        )
        fake_pi.chmod(0o700)
        session = root / "explicit session.jsonl"
        with patch.object(restart, "PI_BIN", fake_pi):
            command = restart.pi_shell_command(session, root)
        launcher = (
            "import os, sys; os.chdir(sys.argv[1]); os.rmdir(sys.argv[1]); "
            "os.execv('/bin/zsh', ['/bin/zsh', '-c', sys.argv[2]])"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", launcher, str(deleted), command],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, stderr)
        cwd, pid, arguments = json.loads(stdout)
        self.assertEqual(Path(cwd).resolve(), root.resolve())
        self.assertEqual(pid, process.pid)
        self.assertEqual(arguments, ["--tui-mode", "regular", "--session", str(session)])

    def test_respawn_retains_failed_panes_in_same_command_queue(self):
        root, status_dir, session_dir, now, output, _ = self.fixture()
        for output in (output, ""):
            snapshot = restart.snapshots_from_panes(
                output, project_root=root, status_dir=status_dir,
                expected_session_dir=session_dir, now=now,
            )[0]
            with patch.object(restart, "_run_tmux") as run:
                run.return_value = subprocess.CompletedProcess([], 0, "", "")
                restart._respawn(snapshot, root)
            args = run.call_args.args[0]
            retain = ["set-option", "-p", "-t", "=jarvis-ios:0.0", "remain-on-exit", "failed"]
            spawn = restart.respawn_arguments(snapshot, root)
            self.assertEqual(args, retain + [";"] + spawn if snapshot.pane_id else spawn + [";"] + retain)

    def test_busy_preflight_is_opt_in_and_unknown_still_blocks(self):
        root, status, sessions, now, output, _ = self.fixture(lifecycle_by_slot={1: "running"})
        kwargs = dict(project_root=root, status_dir=status, expected_session_dir=sessions, now=now)
        with self.assertRaises(restart.RestartError):
            restart.snapshots_from_panes(output, **kwargs)
        snapshots = restart.snapshots_from_panes(output, allow_busy=True, **kwargs)
        self.assertEqual(snapshots[0].lifecycle, "running")
        path = status / "10001-session.json"
        payload = json.loads(path.read_text())
        payload["lifecycle"] = "unknown"
        path.write_text(json.dumps(payload))
        with self.assertRaises(restart.RestartError):
            restart.snapshots_from_panes(output, allow_busy=True, **kwargs)

    def test_idle_slots_start_without_waiting_for_busy_slot_or_readiness(self):
        root, status, sessions, now, output, _ = self.fixture()
        snapshots = restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                                expected_session_dir=sessions, now=now)[:3]
        events = []
        checks = 0
        def inspect(snapshot, *, starting=False):
            nonlocal checks
            if starting:
                events.append(("ready", snapshot.slot))
            elif snapshot.slot == 1:
                checks += 1
                if checks == 1:
                    return None, restart.replace(snapshot, lifecycle="running")
            pane = restart.PaneEvidence(snapshot.name, "0", "0", snapshot.pane_id,
                                        "0", snapshot.pane_pid + 100, 80, 24)
            return pane, snapshot
        with patch.object(restart, "_slot_status", side_effect=inspect), \
             patch.object(restart, "_respawn", side_effect=lambda s, r: events.append(("spawn", s.slot))), \
             patch.object(restart, "_set_latest_window_size"), \
             patch.object(restart.time, "sleep"):
            progress = []
            restart._restart_when_idle(snapshots, progress=progress.append)
        self.assertEqual(events[:2], [("spawn", 2), ("spawn", 3)])
        self.assertLess(events.index(("ready", 2)), events.index(("spawn", 1)))
        self.assertEqual(progress, [1, 2, 3])

    def test_unsafe_slot_and_startup_timeout_do_not_block_other_slots(self):
        root, status, sessions, now, output, _ = self.fixture()
        snapshots = restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                                expected_session_dir=sessions, now=now)[:3]
        def inspect(snapshot, *, starting=False):
            if snapshot.slot == 1:
                raise restart.RestartError("stale status")
            if starting and snapshot.slot == 2:
                raise restart.RestartError("no startup heartbeat")
            return restart.PaneEvidence(snapshot.name, "0", "0", snapshot.pane_id,
                                        "0", snapshot.pane_pid + 100, 80, 24), snapshot
        with patch.object(restart, "_slot_status", side_effect=inspect), \
             patch.object(restart, "_respawn") as spawn, \
             patch.object(restart, "_set_latest_window_size"), \
             patch.object(restart, "READY_TIMEOUT_SECONDS", 0):
            progress = []
            with self.assertRaisesRegex(restart.RestartError, "stale status.*no startup heartbeat"):
                restart._restart_when_idle(snapshots, progress=progress.append)
        self.assertEqual([call.args[0].slot for call in spawn.call_args_list], [2, 3])
        self.assertEqual(progress, [1])

    def test_repeat_requeues_only_ready_slots_with_new_pid(self):
        root, status, sessions, now, output, _ = self.fixture()
        snapshots = restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                                expected_session_dir=sessions, now=now)[:3]
        requests = restart.queue.Queue()
        ticks = 0
        def tick(_):
            nonlocal ticks
            ticks += 1
            if ticks == 1:
                requests.put([1, 2, 3])
                requests.put([2])  # rapid duplicates coalesce
        def inspect(snapshot, *, starting=False):
            if snapshot.slot == 1 and ticks < 3:
                return None, restart.replace(snapshot, lifecycle='running')
            if snapshot.slot == 3 and starting and ticks < 2:
                raise restart.RestartError('still starting')
            pane = restart.PaneEvidence(snapshot.name, '0', '0', snapshot.pane_id,
                                        '0', snapshot.pane_pid + 100, 80, 24)
            return pane, snapshot
        with patch.object(restart, '_slot_status', side_effect=inspect), \
             patch.object(restart, '_respawn') as spawn, \
             patch.object(restart, '_set_latest_window_size'), \
             patch.object(restart.time, 'sleep', side_effect=tick):
            restart._restart_when_idle(snapshots, requests=requests)
        self.assertEqual([c.args[0].slot for c in spawn.call_args_list], [2, 3, 2, 1])
        self.assertEqual(spawn.call_args_list[2].args[0].pane_pid, snapshots[1].pane_pid + 100)

    def test_request_reader_rejects_invalid_slots(self):
        import io
        requests = restart.queue.Queue()
        restart._read_restart_requests(io.StringIO('oops\n[true]\n[11]\n{}\n[2, 10]\n'), requests)
        self.assertEqual(requests.get_nowait(), [2, 10])
        self.assertTrue(requests.empty())

    def test_idle_timeout_never_respawns(self):
        root, status, sessions, now, output, _ = self.fixture()
        snapshots = restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                                expected_session_dir=sessions, now=now)
        with patch.object(restart, "IDLE_TIMEOUT_SECONDS", 0), patch.object(restart, "_respawn") as spawn:
            with self.assertRaisesRegex(restart.RestartError, "timed out waiting for idle"):
                restart._restart_when_idle(snapshots)
        spawn.assert_not_called()

    def test_slot_recheck_is_independent_and_rejects_changed_conversation(self):
        root, status, sessions, now, output, _ = self.fixture(lifecycle_by_slot={2: "running"})
        snapshots = restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                                expected_session_dir=sessions, now=now, allow_busy=True)
        with patch.object(restart, "PROJECT_ROOT", root), patch.object(restart, "STATUS_DIR", status), \
             patch.object(restart, "SESSION_DIR", sessions), patch.object(restart, "_utc_now", return_value=now), \
             patch.object(restart, "_list_fixed_panes", return_value=restart.parse_fixed_panes(output)):
            self.assertEqual(restart._slot_status(snapshots[0])[1].lifecycle, "idle")
            path = status / "10001-session.json"
            payload = json.loads(path.read_text())
            payload["sessionFile"] = str(sessions / "different.jsonl")
            path.write_text(json.dumps(payload))
            with self.assertRaisesRegex(restart.RestartError, "different conversation"):
                restart._slot_status(snapshots[0])

    def test_fixed_pane_parser_rejects_missing_or_extra_panes(self):
        with self.assertRaisesRegex(restart.RestartError, "missing or ambiguous"):
            restart.parse_fixed_panes("jarvis-ios\t0\t0\t%0\t0\t1001\t80\t24")

        rows = []
        for slot, name in restart.SLOT_NAMES.items():
            rows.append(f"{name}\t0\t0\t%{slot - 1}\t0\t{1000 + slot}\t80\t24")
        rows.append("jarvis-ios\t0\t1\t%9\t0\t1099\t80\t24")
        with self.assertRaisesRegex(restart.RestartError, "missing or ambiguous"):
            restart.parse_fixed_panes("\n".join(rows))


class PiUpdateRestartTests(unittest.TestCase):
    """`--update-pi`: fake Pi executables and fixture installs only."""
    fixture = MobileVscodeRestartTests.fixture
    setUp = MobileVscodeRestartTests.setUp
    tearDown = MobileVscodeRestartTests.tearDown

    def snapshots(self, versions=None):
        if not hasattr(self, "_fixture"):
            self._fixture = self.fixture()
        root, status, sessions, now, output, _ = self._fixture
        for slot in restart.SLOT_NAMES:
            path = status / f"{10_000 + slot}-session.json"
            payload = json.loads(path.read_text())
            payload.pop("piVersion", None)
            if slot in (versions or {}):
                payload["piVersion"] = versions[slot]
            path.write_text(json.dumps(payload))
        return restart.snapshots_from_panes(output, project_root=root, status_dir=status,
                                            expected_session_dir=sessions, now=now)

    def install(self, version="1.9.1"):
        root = Path(self.tempdir.name) / "install"
        root.mkdir(exist_ok=True)
        (root / "current-version").write_text(version + "\n")
        return root

    def fake_pi(self, install_root, *, update_to="1.10.0", exit_code=0, sleep=0, version_output=None):
        script = Path(self.tempdir.name) / "pi"
        report = f"printf '%s\\n' '{version_output}'" if version_output else f"cat '{install_root}/current-version'"
        script.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = update ]; then\n"
            f"  sleep {sleep}\n"
            "  printf 'Updating managed pi installation...\\n'\n"
            "  printf '\\033[32mUpdated pi\\033[0m\\n'\n"
            f"  [ {exit_code} -eq 0 ] && printf '{update_to}\\n' > '{install_root}/current-version'\n"
            f"  exit {exit_code}\n"
            "fi\n"
            f"[ \"$1\" = --version ] && {report}\n")
        script.chmod(0o700)
        return script

    def test_snapshots_carry_reported_pi_versions(self):
        snapshots = self.snapshots({1: "1.9.1", 2: "not a version"})
        self.assertEqual([item.pi_version for item in snapshots[:3]], ["1.9.1", None, None])

    def test_installed_version_is_validated(self):
        root = self.install("1.9.1")
        version, switched = restart.installed_pi_version(root)
        self.assertEqual(version, "1.9.1")
        self.assertGreater(switched, 0)
        for content in ("", "latest", "../1.9.0", "1.9.1 && rm"):
            with self.subTest(content=content):
                (root / "current-version").write_text(content)
                with self.assertRaises(restart.RestartError):
                    restart.installed_pi_version(root)
        (root / "current-version").unlink()
        with self.assertRaisesRegex(restart.RestartError, "unavailable"):
            restart.installed_pi_version(root)
        (root / "current-version").symlink_to(root / "target")
        (root / "target").write_text("1.9.1")
        with self.assertRaisesRegex(restart.RestartError, "symlink"):
            restart.installed_pi_version(root)

    def test_release_guard_uses_reported_versions_then_start_times(self):
        snapshots = self.snapshots({slot: "1.9.1" for slot in range(1, 11)})
        restart.require_installed_release(snapshots, "1.9.1", 1000.0, {})
        mixed = self.snapshots({1: "1.9.0"})
        started = {item.pane_pid: 1001.0 for item in mixed}
        with self.assertRaisesRegex(restart.RestartError, r"before any change; slot 1 runs Pi 1\.9\.0"):
            restart.require_installed_release(mixed, "1.9.1", 1000.0, started)
        legacy = self.snapshots()
        restart.require_installed_release(legacy, "1.9.1", 1000.0, {item.pane_pid: 1001.0 for item in legacy})
        # ps reports whole seconds: a start in the same second as the switch is ambiguous.
        started = {item.pane_pid: 1001.0 for item in legacy}
        started[legacy[2].pane_pid] = 1000.0
        del started[legacy[4].pane_pid]
        with self.assertRaisesRegex(restart.RestartError,
                                    "slot 3 started before Pi 1.9.1.*slot 5 start time is unknown"):
            restart.require_installed_release(legacy, "1.9.1", 1000.4, started)
        # A quit slot runs nothing and starts fresh on the new release.
        dead = [restart.replace(item, status_path=Path(self.tempdir.name)) for item in legacy]
        restart.require_installed_release(dead, "1.9.1", 1000.0, {})

    def test_process_start_times_parse_ps_lstart(self):
        output = "  101 Fri Dec 11 14:44:31 2026\n  102 garbage\n"
        completed = subprocess.CompletedProcess([], 0, stdout=output, stderr="")
        with patch.object(restart.subprocess, "run", return_value=completed) as run:
            started = restart.process_start_times([102, 101, 0, True])
        expected = restart.time.mktime(restart.time.strptime("Fri Dec 11 14:44:31 2026", "%a %b %d %H:%M:%S %Y"))
        self.assertEqual(started, {101: expected})
        self.assertEqual(run.call_args.args[0], ["/bin/ps", "-o", "pid=,lstart=", "-p", "101,102"])
        self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")
        self.assertEqual(restart.process_start_times([]), {})

    def test_update_runs_pi_only_from_home_and_verifies_the_new_release(self):
        root = self.install()
        pi = self.fake_pi(root)
        with patch("builtins.print") as output:
            self.assertEqual(restart.run_pi_update("1.9.1", pi_bin=pi, install_root=root), "1.10.0")
        lines = [call.args[0] for call in output.call_args_list]
        self.assertEqual(lines[0], "update: updating Pi 1.9.1…")
        self.assertIn("update-log: Updated pi", lines)  # ANSI removed
        self.assertEqual(lines[-1], "update: installed Pi 1.10.0 (was 1.9.1); restarting sessions")
        with patch.object(restart.subprocess, "Popen", wraps=restart.subprocess.Popen) as popen, \
             patch("builtins.print"):
            restart.run_pi_update("1.10.0", pi_bin=pi, install_root=root)
        update = popen.call_args_list[0]
        self.assertEqual(update.args[0], [str(pi), "update"])
        self.assertEqual(update.kwargs["cwd"], str(Path.home()))
        self.assertIs(update.kwargs["stdin"], subprocess.DEVNULL)
        self.assertNotIn("TMUX", update.kwargs["env"])
        self.assertTrue(update.kwargs["start_new_session"])

    def test_already_latest_still_restarts(self):
        root = self.install("1.10.0")
        pi = self.fake_pi(root, update_to="1.10.0")
        with patch("builtins.print") as output:
            self.assertEqual(restart.run_pi_update("1.10.0", pi_bin=pi, install_root=root), "1.10.0")
        self.assertIn("already the latest", output.call_args_list[-1].args[0])

    def test_failed_unverified_or_timed_out_update_restarts_nothing(self):
        root = self.install()
        for options, pattern in (({"exit_code": 3}, r"failed \(exit 3\)"),
                                 ({"version_output": "1.9.1"}, "did not verify"),
                                 ({"sleep": 5}, "timed out")):
            with self.subTest(options=options):
                (root / "current-version").write_text("1.9.1\n")
                pi = self.fake_pi(root, **options)
                with patch("builtins.print"), \
                     self.assertRaisesRegex(restart.RestartError, pattern + ".*no sessions were restarted"):
                    restart.run_pi_update("1.9.1", pi_bin=pi, install_root=root, timeout=1)

    def test_update_mode_order_and_guard_failure_changes_nothing(self):
        snapshots = self.snapshots()
        calls = []
        listing = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        common = dict(
            _restart_lock=lambda: __import__("contextlib").nullcontext(),
            _run_tmux=lambda *a, **k: listing,
            snapshots_from_panes=lambda *a, **k: snapshots,
            installed_pi_version=lambda: (calls.append("installed"), ("1.9.1", 1000.0))[1],
            process_start_times=lambda pids: (calls.append(("started", len(pids))), {})[1],
            run_pi_update=lambda installed: (calls.append(("update", installed)), "1.10.0")[1],
            _source_profile=lambda: calls.append("profile"),
            _restart_when_idle=lambda s, **k: calls.append(("restart", k["expected_version"])),
        )
        guard = lambda *a: calls.append("guard")
        with patch.multiple(restart, **common, require_installed_release=guard), \
             patch.object(restart.Path, "is_dir", return_value=True), \
             patch.object(restart.Path, "is_file", return_value=True):
            restart.restart_all(update_pi=True)
            self.assertEqual(calls, ["installed", ("started", 10), "guard", ("update", "1.9.1"),
                                     "profile", ("restart", "1.10.0")])
            calls.clear()
            restart.restart_all()
            self.assertEqual(calls, ["profile", ("restart", None)])
            calls.clear()
            with patch("builtins.print") as output:
                restart.restart_all(update_pi=True, dry_run=True)
            self.assertNotIn(("update", "1.9.1"), calls)
            self.assertIn("would run pi update from 1.9.1", output.call_args_list[0].args[0])
            calls.clear()
        def refuse(*args):
            raise restart.RestartError("Pi update refused before any change; slot 1 runs Pi 1.9.0")
        with patch.multiple(restart, **common, require_installed_release=refuse), \
             patch.object(restart.Path, "is_dir", return_value=True), \
             patch.object(restart.Path, "is_file", return_value=True):
            with self.assertRaisesRegex(restart.RestartError, "refused before any change"):
                restart.restart_all(update_pi=True)
        self.assertEqual(calls, ["installed", ("started", 10)])

    def test_restarted_pi_on_a_different_release_is_a_slot_failure(self):
        snapshots = self.snapshots()[:3]
        loaded = {1: "1.10.0", 2: "1.9.1", 3: None}
        def inspect(snapshot, *, starting=False):
            pane = restart.PaneEvidence(snapshot.name, "0", "0", snapshot.pane_id,
                                        "0", snapshot.pane_pid + 100, 80, 24)
            if starting:
                return pane, restart.replace(snapshot, pi_version=loaded[snapshot.slot])
            return pane, snapshot
        with patch.object(restart, "_slot_status", side_effect=inspect), \
             patch.object(restart, "_respawn"), patch.object(restart, "_set_latest_window_size"), \
             patch.object(restart.time, "sleep"), patch("builtins.print") as output:
            progress = []
            with self.assertRaisesRegex(restart.RestartError, r"slot 2: new Pi loaded 1\.9\.1, not 1\.10\.0"):
                restart._restart_when_idle(snapshots, progress=progress.append, expected_version="1.10.0")
        self.assertEqual(progress, [1, 2])  # slot 3's older extension reports nothing
        self.assertTrue(any("slot 1: ready" in call.args[0] for call in output.call_args_list))

    def test_cli_flag_reaches_restart_all(self):
        with patch.object(restart, "restart_all") as run:
            self.assertEqual(restart.main(["--all", "--update-pi"]), 0)
        self.assertTrue(run.call_args.kwargs["update_pi"])
        with patch.object(restart, "restart_all") as run:
            restart.main(["--all"])
        self.assertFalse(run.call_args.kwargs["update_pi"])


if __name__ == "__main__":
    unittest.main()
