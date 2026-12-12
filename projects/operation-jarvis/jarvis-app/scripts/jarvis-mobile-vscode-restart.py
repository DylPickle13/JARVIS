#!/usr/bin/env python3
"""Restart the ten local Pi processes without losing their conversations.

This is intentionally a host-only maintenance command for the local VS Code
workspace. It restarts each Pi command in its existing fixed tmux pane; it does
not kill a tmux session/server, attach a client, resize a live pane, or guess a
session with ``--continue``. Missing/dead slots reopen as fresh sessions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import queue
import threading
import re
import shlex
import signal
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterator, Mapping, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[4]
TMUX_BIN = Path("/opt/homebrew/bin/tmux")
TMUX_SOCKET = "jarvis-mobile"
TMUX_CONFIG = PROJECT_ROOT / "projects/operation-jarvis/jarvis-app/config/jarvis-mobile.tmux.conf"
PI_BIN = PROJECT_ROOT / ".pi/scripts/pi-cli"
STATUS_DIR = PROJECT_ROOT / ".pi/runtime/local-pi-sessions"
SESSION_DIR = (
    Path.home()
    / ".pi/agent/sessions"
    / ("--" + str(PROJECT_ROOT).strip("/").replace("/", "-") + "--")
)
LOCK_PATH = PROJECT_ROOT / ".pi/runtime/jarvis-mobile-vscode-restart.lock"
# Managed Pi install: the launcher execs releases/<current-version>. `pi update`
# installs into a staged release, switches current-version atomically, then
# deletes every other release except the new one and the one running the update.
PI_INSTALL_ROOT = Path.home() / ".pi/agent/install"
PI_VERSION_PATTERN = re.compile(
    r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
PI_UPDATE_TIMEOUT_SECONDS = 10 * 60
PI_VERSION_TIMEOUT_SECONDS = 60
ANSI_PATTERN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")

SLOT_NAMES = {
    1: "jarvis-ios",
    2: "jarvis-ios-2",
    3: "jarvis-ios-3",
    4: "jarvis-ios-4",
    5: "jarvis-ios-5",
    6: "jarvis-ios-6",
    7: "jarvis-ios-7",
    8: "jarvis-ios-8",
    9: "jarvis-ios-9",
    10: "jarvis-ios-10",
}
# Legacy Waiting remains busy/fail-closed during owner-controlled reloads.
VALID_LIFECYCLES = frozenset({"new", "idle", "running", "waiting", "compacting", "unknown"})
QUIESCENT_LIFECYCLES = frozenset({"new", "idle"})
STATUS_SOURCE = "pi-extension-local-session-status"
MAX_STATUS_BYTES = 16 * 1024
MAX_STATUS_FILES_PER_PID = 8
MAX_STATUS_AGE_SECONDS = 10.0
MAX_STATUS_FUTURE_SKEW_SECONDS = 5.0
READY_TIMEOUT_SECONDS = 30.0
POLL_SECONDS = 0.10
IDLE_TIMEOUT_SECONDS = 30 * 60

# These are removed because a tmux server originally created through SSH can
# retain the original connection environment for later local respawns. TMUX
# itself is deliberately preserved and is supplied by tmux to the child.
STALE_SSH_VARIABLES = (
    "SSH_CONNECTION",
    "SSH_CLIENT",
    "SSH_TTY",
    "SSH_ORIGINAL_COMMAND",
)


class RestartError(RuntimeError):
    """A fail-closed preflight, tmux, or postcondition error."""


@dataclass(frozen=True)
class PaneEvidence:
    name: str
    window_index: str
    pane_index: str
    pane_id: str
    pane_dead: str
    pane_pid: int
    width: int
    height: int


@dataclass(frozen=True)
class SessionEvidence:
    slot: int
    name: str
    pane_id: str
    pane_pid: int
    session_file: Path
    lifecycle: str
    updated_at: dt.datetime
    status_path: Path
    width: int
    height: int
    pi_version: str | None = None  # Reported by newer status extensions only.


def _pi_version(value: object) -> str | None:
    if isinstance(value, str) and len(value) <= 64 and PI_VERSION_PATTERN.fullmatch(value):
        return value
    return None


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse_timestamp(value: object) -> dt.datetime:
    if not isinstance(value, str) or not value or len(value) > 64:
        raise RestartError("Pi status timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise RestartError("Pi status timestamp is invalid") from error
    if parsed.tzinfo is None:
        raise RestartError("Pi status timestamp has no timezone")
    return parsed.astimezone(dt.timezone.utc)


def _require_fresh_timestamp(updated_at: dt.datetime, now: dt.datetime) -> None:
    age = (now - updated_at).total_seconds()
    if age < -MAX_STATUS_FUTURE_SKEW_SECONDS or age > MAX_STATUS_AGE_SECONDS:
        raise RestartError("Pi status heartbeat is stale or has an invalid clock")


def session_directory(project_root: Path = PROJECT_ROOT, home: Path | None = None) -> Path:
    """Return Pi's encoded session directory for this exact working tree."""
    home_path = (home or Path.home()).resolve()
    encoded_root = "--" + str(project_root.resolve()).strip("/").replace("/", "-") + "--"
    return home_path / ".pi/agent/sessions" / encoded_root


def _validate_session_file(raw_value: object, expected_dir: Path) -> Path:
    if not isinstance(raw_value, str) or not raw_value or "\x00" in raw_value:
        raise RestartError("Pi status did not contain a valid session file")
    candidate = Path(raw_value)
    expected_dir = expected_dir.resolve()
    try:
        candidate_parent = candidate.parent.resolve(strict=True)
    except OSError as error:
        raise RestartError("Pi session file directory is unavailable") from error
    if not candidate.is_absolute() or candidate_parent != expected_dir:
        raise RestartError("Pi session file is outside the fixed JARVIS session directory")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.jsonl", candidate.name):
        raise RestartError("Pi session file name is invalid")
    if candidate.is_symlink():
        raise RestartError("Pi session file may not be a symlink")
    # Pi deliberately does not materialize a new, empty session until its
    # first assistant message. A fresh session path is still a valid explicit
    # --session target and must be preserved across this restart.
    if not candidate.exists():
        return candidate
    try:
        resolved = candidate.resolve(strict=True)
        stat_result = candidate.stat()
    except OSError as error:
        raise RestartError("Pi session file is unavailable") from error
    if resolved.parent != expected_dir:
        raise RestartError("Pi session file resolved outside the fixed directory")
    if not candidate.is_file() or stat_result.st_uid != os.getuid():
        raise RestartError("Pi session file is not an owner-readable regular file")
    if not os.access(candidate, os.R_OK | os.W_OK):
        raise RestartError("Pi session file is not readable and writable by the owner")
    return candidate


def _status_paths(status_dir: Path, pane_pid: int) -> list[Path]:
    try:
        paths = [
            path
            for path in status_dir.glob(f"{pane_pid}-*.json")
            if not path.is_symlink() and path.is_file()
        ]
        direct = status_dir / f"{pane_pid}.json"
        if direct.exists() and not direct.is_symlink() and direct.is_file():
            paths.append(direct)
    except OSError as error:
        raise RestartError("Pi status directory could not be inspected") from error
    # More descriptors than the runtime contract permits is ambiguous. Do not
    # select one merely because it happens to look newest.
    if len(paths) > MAX_STATUS_FILES_PER_PID:
        raise RestartError(f"too many Pi status descriptors for PID {pane_pid}")
    return sorted(set(paths))


def _read_status_for_pid(
    status_dir: Path,
    pane_pid: int,
    expected_root: Path,
    expected_session_dir: Path,
    now: dt.datetime,
) -> tuple[Path, Mapping[str, object]]:
    candidates: list[tuple[dt.datetime, Path, Mapping[str, object]]] = []
    for path in _status_paths(status_dir, pane_pid):
        try:
            if path.stat().st_size > MAX_STATUS_BYTES:
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("source") != STATUS_SOURCE or payload.get("version") != 2:
            continue
        if type(payload.get("pid")) is not int or payload.get("pid") != pane_pid:
            continue
        lifecycle = payload.get("lifecycle")
        if lifecycle not in VALID_LIFECYCLES:
            continue
        cwd = payload.get("cwd")
        try:
            if not isinstance(cwd, str) or Path(cwd).resolve() != expected_root.resolve():
                continue
        except OSError:
            continue
        try:
            updated_at = _parse_timestamp(payload.get("updatedAt"))
        except RestartError:
            continue
        candidates.append((updated_at, path, payload))

    if not candidates:
        raise RestartError(f"no valid Pi status descriptor for PID {pane_pid}")
    updated_at, status_path, payload = max(candidates, key=lambda item: item[0])
    _require_fresh_timestamp(updated_at, now)
    # Validate before any restart. This also prevents an invalid newest
    # descriptor from silently falling back to an older session selection.
    _validate_session_file(payload.get("sessionFile"), expected_session_dir)
    return status_path, payload


def parse_fixed_panes(stdout: str, *, allow_unavailable: bool = False) -> dict[str, PaneEvidence]:
    """Parse exactly one fixed pane per allowlisted session."""
    rows: dict[str, list[PaneEvidence | None]] = {name: [] for name in SLOT_NAMES.values()}
    for raw_line in stdout.splitlines():
        fields = raw_line.split("\t")
        if not fields or fields[0] not in rows:
            continue
        if len(fields) != 8:
            rows[fields[0]].append(None)
            continue
        try:
            pane = PaneEvidence(
                name=fields[0],
                window_index=fields[1],
                pane_index=fields[2],
                pane_id=fields[3],
                pane_dead=fields[4],
                pane_pid=int(fields[5]),
                width=int(fields[6]),
                height=int(fields[7]),
            )
        except ValueError:
            rows[fields[0]].append(None)
        else:
            rows[fields[0]].append(pane)

    result: dict[str, PaneEvidence] = {}
    for name, matching_rows in rows.items():
        if not matching_rows and allow_unavailable:
            continue
        if len(matching_rows) != 1 or matching_rows[0] is None:
            raise RestartError(f"fixed tmux session {name} is missing or ambiguous")
        pane = matching_rows[0]
        assert pane is not None
        if pane.window_index != "0" or pane.pane_index != "0":
            raise RestartError(f"fixed tmux session {name} is not pane 0.0")
        if pane.pane_dead not in ({"0", "1"} if allow_unavailable else {"0"}) or pane.pane_pid <= 0:
            raise RestartError(f"fixed tmux session {name} does not have a live pane")
        if not re.fullmatch(r"%[0-9]+", pane.pane_id):
            raise RestartError(f"fixed tmux session {name} has an invalid pane identity")
        if pane.width <= 0 or pane.height <= 0:
            raise RestartError(f"fixed tmux session {name} has invalid dimensions")
        result[name] = pane
    return result


def snapshots_from_panes(
    pane_output: str,
    *,
    project_root: Path = PROJECT_ROOT,
    status_dir: Path = STATUS_DIR,
    expected_session_dir: Path | None = None,
    now: dt.datetime | None = None,
    allow_busy: bool = False,
) -> list[SessionEvidence]:
    """Build and validate all ten immutable preflight snapshots."""
    project_root = project_root.resolve()
    expected_session_dir = (expected_session_dir or session_directory(project_root)).resolve()
    observed_at = now or _utc_now()
    panes = parse_fixed_panes(pane_output, allow_unavailable=True)
    snapshots: list[SessionEvidence] = []
    errors: list[str] = []

    for slot, name in SLOT_NAMES.items():
        pane = panes.get(name)
        if pane is None or pane.pane_dead == "1":
            # /quit removes the runtime descriptor. Never guess history from
            # another slot or use --continue; allocate an explicit fresh file.
            fresh = expected_session_dir / (
                observed_at.strftime("%Y-%m-%dT%H-%M-%S-000Z_") + str(uuid.uuid4()) + ".jsonl"
            )
            snapshots.append(SessionEvidence(
                slot=slot, name=name, pane_id=pane.pane_id if pane else "",
                pane_pid=pane.pane_pid if pane else 0, session_file=fresh,
                lifecycle="new", updated_at=observed_at, status_path=status_dir,
                width=pane.width if pane else 80, height=pane.height if pane else 24,
            ))
            continue
        try:
            status_path, payload = _read_status_for_pid(
                status_dir,
                pane.pane_pid,
                project_root,
                expected_session_dir,
                observed_at,
            )
            session_file = _validate_session_file(payload.get("sessionFile"), expected_session_dir)
            updated_at = _parse_timestamp(payload.get("updatedAt"))
            snapshots.append(
                SessionEvidence(
                    slot=slot,
                    name=name,
                    pane_id=pane.pane_id,
                    pane_pid=pane.pane_pid,
                    session_file=session_file,
                    lifecycle=str(payload["lifecycle"]),
                    updated_at=updated_at,
                    status_path=status_path,
                    width=pane.width,
                    height=pane.height,
                    pi_version=_pi_version(payload.get("piVersion")),
                )
            )
        except RestartError as error:
            errors.append(f"slot {slot} ({name}): {error}")

    if errors:
        raise RestartError("; ".join(errors))
    busy = [
        f"slot {snapshot.slot} ({snapshot.name}) is {snapshot.lifecycle}"
        for snapshot in snapshots
        if snapshot.lifecycle not in QUIESCENT_LIFECYCLES
    ]
    if busy and not allow_busy:
        raise RestartError("refusing to restart non-idle Pi process: " + "; ".join(busy))
    if any(item.lifecycle == "unknown" for item in snapshots):
        raise RestartError("refusing to restart a Pi process with unknown lifecycle")
    return snapshots


def _run_tmux(arguments: Sequence[str], *, timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [str(TMUX_BIN), "-L", TMUX_SOCKET, *arguments],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RestartError(f"tmux command could not be executed: {error}") from error


def _list_fixed_panes() -> dict[str, PaneEvidence]:
    result = _run_tmux(
        [
            "list-panes",
            "-a",
            "-F",
            "#{session_name}\t#{window_index}\t#{pane_index}\t#{pane_id}\t#{pane_dead}\t#{pane_pid}\t#{pane_width}\t#{pane_height}",
        ]
    )
    if result.returncode != 0:
        if "no server running" in (result.stderr or "") or "No such file or directory" in (result.stderr or ""):
            return {}
        detail = (result.stderr or "").strip().splitlines()
        suffix = f": {detail[0][:200]}" if detail else ""
        raise RestartError("jarvis-mobile tmux server is unavailable" + suffix)
    return parse_fixed_panes(result.stdout or "", allow_unavailable=True)


def pi_shell_command(session_file: Path, project_root: Path = PROJECT_ROOT) -> str:
    command: list[str] = ["/usr/bin/env"]
    for variable in STALE_SSH_VARIABLES:
        command.extend(["-u", variable])
    command.extend(
        [
            "PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            str(PI_BIN),
            "--tui-mode",
            "regular",
            "--session",
            str(session_file),
        ]
    )
    # A long-lived tmux server can retain a deleted build-artifact cwd. On
    # macOS Node failed with uv_cwd even with tmux's -c supplied. Resolve the
    # live directory in the child too; exec keeps pane_pid equal to Pi's PID.
    return f"cd -- {shlex.quote(str(project_root))} && exec {shlex.join(command)}"


def respawn_arguments(snapshot: SessionEvidence, project_root: Path = PROJECT_ROOT) -> list[str]:
    if not snapshot.pane_id:
        return [
            "new-session", "-d", "-s", snapshot.name,
            "-c", str(project_root), "-x", str(snapshot.width), "-y", str(snapshot.height),
            pi_shell_command(snapshot.session_file, project_root),
        ]
    return [
        "respawn-pane",
        "-k",
        "-c",
        str(project_root),
        "-t",
        f"={snapshot.name}:0.0",
        pi_shell_command(snapshot.session_file, project_root),
    ]


def _respawn(snapshot: SessionEvidence, project_root: Path) -> None:
    target = f"={snapshot.name}:0.0"
    retain_failure = ["set-option", "-p", "-t", target, "remain-on-exit", "failed"]
    arguments = respawn_arguments(snapshot, project_root)
    # Retain crashes but not normal /quit. Install before respawning, or in
    # the same tmux command queue as creation so early failures remain visible.
    if snapshot.pane_id:
        arguments = [*retain_failure, ";", *arguments]
    else:
        arguments = [*arguments, ";", *retain_failure]
    result = _run_tmux(arguments, timeout=15.0)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        suffix = f": {detail[0][:200]}" if detail else ""
        raise RestartError(f"slot {snapshot.slot} ({snapshot.name}) could not be respawned{suffix}")


def _slot_status(snapshot: SessionEvidence, *, starting: bool = False) -> tuple[PaneEvidence | None, SessionEvidence]:
    """Inspect only this slot; other slots may be busy or still starting."""
    pane = _list_fixed_panes().get(snapshot.name)
    if snapshot.pane_id and (pane is None or pane.pane_id != snapshot.pane_id):
        raise RestartError("pane identity changed while restart was pending")
    if not starting:
        if not snapshot.pane_id:
            if pane is not None:
                raise RestartError("missing slot was created while restart was pending")
            return pane, snapshot
        if pane.pane_pid != snapshot.pane_pid:
            raise RestartError("Pi PID changed while restart was pending")
        if pane.pane_dead == "1":
            if snapshot.status_path == STATUS_DIR:
                return pane, snapshot  # Already dead during initial preflight.
            raise RestartError("Pi exited while restart was pending; refusing to guess history")
    elif pane is None or pane.pane_dead != "0" or pane.pane_pid == snapshot.pane_pid:
        raise RestartError("new Pi is not running yet")
    status_path, payload = _read_status_for_pid(STATUS_DIR, pane.pane_pid, PROJECT_ROOT, SESSION_DIR, _utc_now())
    session_file = _validate_session_file(payload.get("sessionFile"), SESSION_DIR)
    if session_file != snapshot.session_file:
        raise RestartError("Pi session file changed; refusing to restart a different conversation")
    if payload["lifecycle"] == "unknown":
        raise RestartError("Pi lifecycle is unknown")
    return pane, replace(snapshot, lifecycle=str(payload["lifecycle"]), status_path=status_path,
                         updated_at=_parse_timestamp(payload['updatedAt']),
                         pi_version=_pi_version(payload.get("piVersion")))


def _restart_when_idle(snapshots: list[SessionEvidence], *, progress: Callable[[int], None] | None = None,
                       requests: queue.Queue | None = None, expected_version: str | None = None) -> None:
    pending = {item.slot: item for item in snapshots}
    starting: dict[int, tuple[SessionEvidence, float]] = {}
    errors: list[str] = []
    completed = 0
    ready: dict[int, SessionEvidence] = {}
    idle_deadlines = {item.slot: time.monotonic() + IDLE_TIMEOUT_SECONDS for item in snapshots}
    for item in snapshots:
        print(f"slot {item.slot}: queued; waiting for idle (up to 30 minutes)", flush=True)
    while pending or starting or (requests is not None and not requests.empty()):
        if requests is not None:
            # Coalesce rapid presses. Only completed slots can be requeued;
            # busy/startup slots retain their identities and original deadlines.
            requested = set()
            while True:
                try:
                    requested.update(requests.get_nowait())
                except queue.Empty:
                    break
            for slot in sorted(requested):
                if slot not in ready:
                    continue
                pending[slot] = ready.pop(slot)
                idle_deadlines[slot] = time.monotonic() + IDLE_TIMEOUT_SECONDS
                completed -= 1
                print(f"slot {slot}: queued; requested again, waiting for idle (up to 30 minutes)", flush=True)
        for slot, snapshot in list(pending.items()):
            try:
                if time.monotonic() >= idle_deadlines[slot]:
                    raise RestartError("timed out waiting for idle; session was not restarted")
                _, current = _slot_status(snapshot)
                if current.lifecycle not in QUIESCENT_LIFECYCLES:
                    continue
                print(f"slot {slot}: restarting {snapshot.session_file.name}", flush=True)
                _respawn(snapshot, PROJECT_ROOT)
                # Register before configuration so a successful spawn is still
                # monitored even if a subsequent tmux policy update fails.
                starting[slot] = (snapshot, time.monotonic() + READY_TIMEOUT_SECONDS)
                if not snapshot.pane_id:
                    _source_profile()
                _set_latest_window_size(snapshot.name)
            except RestartError as error:
                message = f"slot {slot}: {error}"
                errors.append(message)
                print(message, flush=True)
            del pending[slot]
        for slot, (snapshot, deadline) in list(starting.items()):
            try:
                pane, current = _slot_status(snapshot, starting=True)
                if current.lifecycle not in QUIESCENT_LIFECYCLES:
                    raise RestartError(f"new Pi is {current.lifecycle}, not idle/new")
            except RestartError as error:
                if time.monotonic() < deadline:
                    continue
                message = f"slot {slot}: did not become ready: {error}"
                errors.append(message)
                print(message, flush=True)
            else:
                if expected_version and current.pi_version and current.pi_version != expected_version:
                    # A reporting Pi that loaded another release is a real failure,
                    # not a startup race. Older extensions report nothing; accept them.
                    message = f"slot {slot}: new Pi loaded {current.pi_version}, not {expected_version}"
                    errors.append(message)
                    print(message, flush=True)
                    del starting[slot]
                    continue
                completed += 1
                ready[slot] = replace(current, pane_id=pane.pane_id, pane_pid=pane.pane_pid)
                print(f"slot {slot}: ready (PID {snapshot.pane_pid}->{pane.pane_pid}, {current.session_file.name})", flush=True)
                if progress:
                    progress(completed)
            del starting[slot]
        if pending or starting:
            time.sleep(POLL_SECONDS)
    if errors:
        raise RestartError("; ".join(errors))


def _source_profile() -> None:
    result = _run_tmux(["source-file", str(TMUX_CONFIG)])
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        suffix = f": {detail[0][:200]}" if detail else ""
        raise RestartError("tmux profile could not be reloaded" + suffix)


def _set_latest_window_size(name: str) -> None:
    # This changes only tmux's future sizing policy; it does not resize the
    # current pane and leaves the active client's dimensions authoritative.
    result = _run_tmux(["set-option", "-w", "-t", f"={name}:0", "window-size", "latest"])
    if result.returncode != 0:
        raise RestartError(f"tmux sizing policy could not be reapplied for {name}")


@contextmanager
def _restart_lock(path: Path = LOCK_PATH) -> Iterator[None]:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    file_handle = path.open("a+")
    try:
        os.chmod(path, 0o600)
        try:
            fcntl.flock(file_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RestartError("another JARVIS Pi restart is already running") from error
        yield
    finally:
        try:
            fcntl.flock(file_handle.fileno(), fcntl.LOCK_UN)
        finally:
            file_handle.close()


def installed_pi_version(install_root: Path = PI_INSTALL_ROOT) -> tuple[str, float]:
    """The managed launcher's active release and when it was last switched."""
    path = install_root / "current-version"
    try:
        if path.is_symlink():
            raise RestartError("installed Pi version file is a symlink")
        modified = path.stat().st_mtime
        with path.open("rb") as handle:
            raw = handle.read(129)
    except OSError as error:
        raise RestartError("installed Pi version is unavailable") from error
    version = _pi_version(raw.decode("ascii", "replace").strip()) if len(raw) <= 128 else None
    if version is None:
        raise RestartError("installed Pi version is invalid")
    return version, modified


def process_start_times(pids: Sequence[int]) -> dict[int, float]:
    """Whole-second process start times (macOS ps lstart), in this process's time zone."""
    pids = sorted({pid for pid in pids if type(pid) is int and pid > 0})
    if not pids:
        return {}
    try:
        result = subprocess.run(
            ["/bin/ps", "-o", "pid=,lstart=", "-p", ",".join(map(str, pids))],
            capture_output=True, text=True, timeout=10, check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RestartError("Pi process start times are unavailable") from error
    started: dict[int, float] = {}
    for line in (result.stdout or "").splitlines():
        fields = line.strip().split(None, 1)
        if len(fields) != 2 or not fields[0].isdecimal():
            continue
        try:
            started[int(fields[0])] = time.mktime(time.strptime(fields[1].strip(), "%a %b %d %H:%M:%S %Y"))
        except (ValueError, OverflowError):
            continue
    return started


def require_installed_release(snapshots: Sequence[SessionEvidence], installed: str, switched_at: float,
                              started: Mapping[int, float]) -> None:
    """Refuse `pi update` while any live Pi may run a release the update would delete.

    `pi update` keeps only the new release and the installed one. A live Pi on
    any other release could crash on a lazy import while it waits for idle.
    """
    errors: list[str] = []
    for snapshot in snapshots:
        if snapshot.status_path.suffix != ".json":
            continue  # Quit/dead slot: nothing running, it starts fresh.
        if snapshot.pi_version is not None:
            if snapshot.pi_version != installed:
                errors.append(f"slot {snapshot.slot} runs Pi {snapshot.pi_version}, not installed {installed}")
            continue
        # Older status extensions do not report a version. The launcher reads
        # current-version at exec, so a process started after its last switch
        # loaded the installed release. ps rounds down; ties are ambiguous.
        start = started.get(snapshot.pane_pid)
        if start is None:
            errors.append(f"slot {snapshot.slot} start time is unknown")
        elif start <= switched_at:
            errors.append(f"slot {snapshot.slot} started before Pi {installed} was installed")
    if errors:
        raise RestartError(
            "Pi update refused before any change; " + "; ".join(errors)
            + ". Restart first (y) so the update cannot remove a running release"
        )


def _clean_output(line: str) -> str:
    text = ANSI_PATTERN.sub("", line)
    return "".join(character for character in text if character.isprintable()).strip()[:200]


def _pi_environment() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if key not in STALE_SSH_VARIABLES and key not in ("TMUX", "TMUX_PANE")}
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    env["NO_COLOR"] = "1"
    return env


def run_pi_update(installed: str, *, pi_bin: Path = PI_BIN, install_root: Path = PI_INSTALL_ROOT,
                  timeout: float = PI_UPDATE_TIMEOUT_SECONDS) -> str:
    """Run Pi's own self-update (Pi only, never extensions), then verify the result."""
    print(f"update: updating Pi {installed}…", flush=True)
    try:
        # Home, not the project: no project-local settings or trust prompts.
        # A separate process group lets a timeout stop npm children too.
        process = subprocess.Popen(
            [str(pi_bin), "update"], cwd=str(Path.home()), env=_pi_environment(),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", start_new_session=True,
        )
    except OSError as error:
        raise RestartError("Pi update could not start; no sessions were restarted") from error
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
        raise RestartError("Pi update timed out; no sessions were restarted") from error
    for line in (output or "").splitlines()[-60:]:
        if cleaned := _clean_output(line):
            print(f"update-log: {cleaned}", flush=True)
    if process.returncode != 0:
        raise RestartError(f"Pi update failed (exit {process.returncode}); no sessions were restarted")
    current, _ = installed_pi_version(install_root)
    try:
        check = subprocess.run([str(pi_bin), "--version"], cwd=str(Path.home()), env=_pi_environment(),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               timeout=PI_VERSION_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise RestartError(f"Pi {current} could not be verified; no sessions were restarted") from error
    reported = [_clean_output(line) for line in (check.stdout or "").splitlines() if line.strip()]
    if check.returncode != 0 or reported[-1:] != [current]:
        raise RestartError(f"Pi {current} did not verify (pi --version); no sessions were restarted")
    if current == installed:
        print(f"update: Pi {current} is already the latest; restarting sessions", flush=True)
    else:
        print(f"update: installed Pi {current} (was {installed}); restarting sessions", flush=True)
    return current


def restart_all(*, dry_run: bool = False, progress: Callable[[int], None] | None = None,
                requests: queue.Queue | None = None, update_pi: bool = False) -> None:
    """Preflight, restart, and verify all ten fixed Pi panes; optionally update Pi first."""
    if not PROJECT_ROOT.is_dir():
        raise RestartError(f"JARVIS project root is missing: {PROJECT_ROOT}")
    if not TMUX_BIN.is_file() or not PI_BIN.is_file() or not TMUX_CONFIG.is_file():
        raise RestartError("required tmux, Pi, or tmux profile executable is missing")
    if not STATUS_DIR.is_dir():
        raise RestartError(f"Pi status directory is missing: {STATUS_DIR}")
    if not SESSION_DIR.is_dir():
        raise RestartError(f"Pi session directory is missing: {SESSION_DIR}")

    with _restart_lock():
        pane_result = _run_tmux(
            [
                "list-panes",
                "-a",
                "-F",
                "#{session_name}\t#{window_index}\t#{pane_index}\t#{pane_id}\t#{pane_dead}\t#{pane_pid}\t#{pane_width}\t#{pane_height}",
            ]
        )
        if pane_result.returncode != 0:
            # An absent server means every slot was quit. Other failures must
            # remain errors rather than being mistaken for missing sessions.
            detail = pane_result.stderr or ""
            if "no server running" not in detail and "No such file or directory" not in detail:
                raise RestartError("jarvis-mobile tmux server is unavailable")
            pane_result.stdout = ""
        snapshots = snapshots_from_panes(pane_result.stdout or "", allow_busy=True)
        if update_pi:
            # Every session check above passed. Refuse before touching the install
            # if the update could delete a release that a live Pi still runs.
            installed, switched_at = installed_pi_version()
            live = [item.pane_pid for item in snapshots if item.status_path.suffix == ".json"]
            require_installed_release(snapshots, installed, switched_at, process_start_times(live))

        if dry_run:
            if update_pi:
                print(f"update: would run pi update from {installed}, then restart")
            for snapshot in snapshots:
                print(
                    f"slot {snapshot.slot}: {snapshot.name} {snapshot.pane_id} "
                    f"would reload {snapshot.session_file.name} when idle ({snapshot.lifecycle})"
                )
            return

        expected_version = run_pi_update(installed) if update_pi else None
        # Validate every identity and status before mutation. Busy slots wait;
        # immediately before each respawn, recheck that slot's identity and idle state.
        if any(snapshot.pane_id for snapshot in snapshots):
            _source_profile()
        _restart_when_idle(snapshots, progress=progress, requests=requests,
                           expected_version=expected_version)


def _read_restart_requests(stream, requests: queue.Queue) -> None:
    for line in stream:
        try:
            slots = json.loads(line)
        except ValueError:
            continue
        if isinstance(slots, list) and len(slots) <= 10 and all(
            type(slot) is int and slot in SLOT_NAMES for slot in slots
        ):
            requests.put(slots)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Restart all ten local JARVIS Pi processes in-place while preserving sessions."
    )
    parser.add_argument("--all", action="store_true", help="restart all ten fixed Pi panes")
    parser.add_argument("--dry-run", action="store_true", help="perform preflight without restarting")
    parser.add_argument('--interactive-restarts', action='store_true',
                        help='accept ready-slot restart requests as JSON arrays on stdin')
    parser.add_argument("--update-pi", action="store_true",
                        help="run `pi update` (Pi only) after preflight, then restart all ten")
    args = parser.parse_args(argv)
    if not args.all:
        parser.error("--all is required")
    requests = None
    if args.interactive_restarts and not args.dry_run:
        requests = queue.Queue()
        threading.Thread(target=_read_restart_requests, args=(sys.stdin, requests), daemon=True).start()
    try:
        restart_all(dry_run=args.dry_run, requests=requests, update_pi=args.update_pi)
    except KeyboardInterrupt:
        print("Pi restart cancelled before completion.", file=sys.stderr)
        return 130
    except RestartError as error:
        print(f"JARVIS Pi restart refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
