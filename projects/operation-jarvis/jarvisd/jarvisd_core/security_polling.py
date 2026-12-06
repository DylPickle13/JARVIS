"""Opt-in, serial sensor polling. Read adapter owns retries and write exclusion.

No credentials/registry reads at import. No parallel hub traffic, catch-up bursts,
alerts, persistent history, or automatic control operations.

Shared-snapshot gaps are confirmed before they are recorded. The departure watcher
deletes its snapshot while reconnecting to the hub (routinely ~11-19 s), so one
missed sample is not evidence of a sensor-read outage. Such a miss is held only
while the previous recorded observation is still available; it is re-read from
the local snapshot every CONFIRM_DELAY seconds, and recorded (with every held
failure) once CONFIRM_READS re-reads also fail. Device-path failures, exceptions
and reads without a prior available observation are recorded immediately. Held
reads never refresh the previous observation's age; TTL expiry still applies.
"""
import re
import threading
import time


def aliases_from_config(raw):
    values = tuple(part.strip() for part in raw.split(',') if part.strip())
    if (len(values) > 8 or len(set(values)) != len(values) or
            any(not re.fullmatch(r'[a-z][a-z0-9-]{0,47}', value) for value in values)):
        raise ValueError('Invalid security polling aliases')
    return values


# Only a missing/stale local shared snapshot is treated as a possible reconnect gap.
# Re-reading it is a local file read: no extra hub or device traffic.
CONFIRMABLE_ERRORS = frozenset({'shared_snapshot_unavailable'})
CONFIRM_DELAY = 10.0
CONFIRM_READS = 3


class SecurityPoller:
    def __init__(self, cli_path, aliases, *, reader, interval=60.0, clock=time.monotonic):
        if not 30 <= interval <= 300:
            raise ValueError('Security poll interval must be 30 to 300 seconds')
        self.cli_path, self.aliases = cli_path, tuple(aliases)
        self.reader, self.interval, self.clock = reader, interval, clock
        self._stop = threading.Event()
        self._thread = None
        self._due = {alias: 0.0 for alias in self.aliases}
        self._held = {alias: 0 for alias in self.aliases}

    def tick(self):
        """A bounded fair sweep. Completion-relative cadence; no overlapping reads."""
        for alias in self.aliases:
            if self._stop.is_set():
                return
            if self.clock() < self._due[alias]:
                continue
            delay = self.interval
            try:
                delay = self._poll(alias)
            except Exception:
                # Reader normally sanitizes failures; an unexpected bug must not
                # silently leave an old success fresh or terminate the worker.
                self._record(alias, False)
            finally:
                self._due[alias] = self.clock() + delay

    def _poll(self, alias):
        from .read_health import SECURITY_HEALTH
        from .security_status import health_outcome
        code, body = self.reader(self.cli_path, alias, record=False)
        outcome = health_outcome(code, body)
        if outcome is None:
            # No new check occurred (contention); keep any confirmation pending.
            return CONFIRM_DELAY if self._held[alias] else self.interval
        if outcome:
            self._record(alias, True)
            return self.interval
        previous = SECURITY_HEALTH.snapshot().get(alias)
        if (body.get('errorCode') in CONFIRMABLE_ERRORS and self._held[alias] < CONFIRM_READS
                and isinstance(previous, dict) and previous.get('availability') == 'available'):
            self._held[alias] += 1
            return CONFIRM_DELAY
        self._record(alias, False)
        return self.interval

    def _record(self, alias, success):
        from .read_health import SECURITY_HEALTH
        # A confirmed outage reports every held failure; a recovery discards them.
        for _ in range(0 if success else self._held[alias]):
            SECURITY_HEALTH.record(alias, False)
        self._held[alias] = 0
        SECURITY_HEALTH.record(alias, success)

    def _run(self):
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(1.0)

    def start(self):
        if self._thread is not None or not self.aliases:
            return
        self._thread = threading.Thread(target=self._run, name='jarvisd-security-poll', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            # An in-flight subprocess is bounded by the adapter's 65s deadline.
            self._thread.join(timeout=66)
