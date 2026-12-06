"""Offline monitoring projections, serial scheduling, and authenticated HTTP."""
import http.client
import json
import threading
import unittest
from unittest.mock import Mock, patch
from jarvisd_core import monitoring, read_health
from jarvisd_core.security_polling import SecurityPoller, aliases_from_config
from test_jarvisd import jarvisd as daemon


class PollTests(unittest.TestCase):
    def test_alias_validation(self):
        self.assertEqual(aliases_from_config('door-sensor, motion-sensor'), ('door-sensor', 'motion-sensor'))
        for raw in ('../private', 'a,a', ','.join('a' + str(i) for i in range(9))):
            with self.assertRaises(ValueError):
                aliases_from_config(raw)
        for interval in (0, 301, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                SecurityPoller('', (), reader=Mock(), interval=interval)

    def test_serial_completion_relative_no_catchup_and_stop(self):
        now = [0.0]
        calls = []
        def reader(cli, alias, *, record):
            self.assertIs(record, False)
            calls.append(alias)
            now[0] += 10
            return 200, {'ok': True}
        poller = SecurityPoller('/fixture', ('door', 'motion'), reader=reader, clock=lambda: now[0])
        self.assertEqual(calls, [])
        with patch.object(read_health, 'SECURITY_HEALTH', read_health.ReadHealth()):
            poller.tick()
            self.assertEqual(calls, ['door', 'motion'])
            poller.tick()
            self.assertEqual(len(calls), 2)
            now[0] = 1000
            poller.tick()
            self.assertEqual(calls, ['door', 'motion', 'door', 'motion'])
            poller.stop()
            now[0] = 2000
            poller.tick()
            self.assertEqual(len(calls), 4)

    def test_unexpected_exception_invalidates_health_and_continues(self):
        tracker = read_health.ReadHealth()
        reader = Mock(side_effect=[RuntimeError('PRIVATE'), (200, {'ok': True})])
        with patch.object(read_health, 'SECURITY_HEALTH', tracker):
            SecurityPoller('', ('door', 'motion'), reader=reader).tick()
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(tracker.snapshot()['door']['availability'], 'unavailable')
        self.assertNotIn('PRIVATE', json.dumps(tracker.snapshot()))


class ConfirmationTests(unittest.TestCase):
    """Shared-snapshot reconnect gaps are confirmed before they are recorded."""
    GAP = (503, {'ok': False, 'errorCode': 'shared_snapshot_unavailable'})

    def setUp(self):
        self.now = [0.0]
        self.tracker = read_health.ReadHealth(clock=lambda: self.now[0])
        patcher = patch.object(read_health, 'SECURITY_HEALTH', self.tracker)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.results = []
        self.calls = []
        def reader(cli, alias, *, record):
            self.assertIs(record, False)
            self.calls.append(self.now[0])
            result = self.results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        self.poller = SecurityPoller('/fixture', ('door',), reader=reader, clock=lambda: self.now[0])

    def run_at(self, when, result):
        self.now[0] = when
        self.results.append(result)
        self.poller.tick()
        self.assertEqual(self.results, [], 'read was not due')
        return self.tracker.snapshot()['door']

    def test_reconnect_gap_is_retried_and_never_recorded(self):
        self.assertEqual(self.run_at(0, (200, {'ok': True}))['availability'], 'available')
        row = self.run_at(60, self.GAP)
        self.assertEqual((row['availability'], row['consecutiveFailures'], row['ageSeconds']),
                         ('available', 0, 60.0))  # Held: age is not refreshed.
        self.now[0] = 69
        self.poller.tick()
        self.assertEqual(self.calls, [0, 60])  # Confirmation waits 10 s.
        row = self.run_at(70, self.GAP)
        self.assertEqual(row['availability'], 'available')
        row = self.run_at(80, (200, {'ok': True}))
        self.assertEqual((row['availability'], row['consecutiveFailures'], row['ageSeconds']),
                         ('available', 0, 0.0))
        self.now[0] = 139
        self.poller.tick()
        self.assertEqual(self.calls, [0, 60, 70, 80])  # Normal cadence resumes.

    def test_persistent_gap_records_every_held_failure(self):
        self.run_at(0, (200, {'ok': True}))
        for when in (60, 70, 80):
            self.assertEqual(self.run_at(when, self.GAP)['availability'], 'available')
        row = self.run_at(90, self.GAP)
        self.assertEqual((row['availability'], row['consecutiveFailures'], row['reason']),
                         ('unavailable', 4, 'read_failed'))
        self.now[0] = 149
        self.poller.tick()
        self.assertEqual(self.calls, [0, 60, 70, 80, 90])  # Back to normal cadence.
        row = self.run_at(150, self.GAP)  # Already unavailable: no further hold.
        self.assertEqual((row['availability'], row['consecutiveFailures']), ('unavailable', 5))
        self.assertEqual(self.run_at(210, (200, {'ok': True}))['availability'], 'available')

    def test_no_hold_without_available_observation(self):
        row = self.run_at(0, self.GAP)  # Startup: nothing to protect.
        self.assertEqual((row['availability'], row['consecutiveFailures']), ('unavailable', 1))
        self.run_at(60, (200, {'ok': True}))
        self.tracker.ttl = 50
        row = self.run_at(120, self.GAP)  # Previous observation already expired.
        self.assertEqual((row['availability'], row['reason']), ('unavailable', 'read_failed'))

    def test_device_failures_and_exceptions_record_immediately(self):
        self.run_at(0, (200, {'ok': True}))
        row = self.run_at(60, (503, {'ok': False, 'errorCode': 'timeout'}))
        self.assertEqual(row['availability'], 'unavailable')
        self.run_at(120, (200, {'ok': True}))
        self.run_at(180, self.GAP)  # Held...
        row = self.run_at(190, RuntimeError('PRIVATE'))  # ...then a bug: report both.
        self.assertEqual((row['availability'], row['consecutiveFailures']), ('unavailable', 2))
        self.assertNotIn('PRIVATE', json.dumps(self.tracker.snapshot()))

    def test_contention_is_not_a_check(self):
        busy = (503, {'ok': False, 'errorCode': 'device_busy'})
        self.run_at(0, (200, {'ok': True}))
        row = self.run_at(60, busy)
        self.assertEqual((row['availability'], row['consecutiveFailures'], row['ageSeconds']),
                         ('available', 0, 60.0))
        self.now[0] = 119
        self.poller.tick()
        self.assertEqual(self.calls, [0, 60])  # Normal cadence when nothing is held.
        self.run_at(120, self.GAP)
        self.run_at(130, busy)  # Held confirmation keeps the short cadence.
        row = self.run_at(140, (200, {'ok': True}))
        self.assertEqual((row['availability'], row['consecutiveFailures']), ('available', 0))

    def test_read_status_record_flag(self):
        from jarvisd_core import security_status
        body = {'ok': False, 'errorCode': 'shared_snapshot_unavailable'}
        with patch.object(security_status, '_read_status', return_value=(503, dict(body))):
            security_status.read_status('/fixture', 'door', record=False)
            self.assertNotIn('door', self.tracker.snapshot())
            security_status.read_status('/fixture', 'door')
            self.assertEqual(self.tracker.snapshot()['door']['availability'], 'unavailable')
        self.assertIsNone(security_status.health_outcome(400, {'ok': False}))
        self.assertIsNone(security_status.health_outcome(503, {'errorCode': 'device_busy'}))


class ProjectionTests(unittest.TestCase):
    def test_sensor_expiry_failure_recovery_without_reads(self):
        now = [0.0]
        tracker = read_health.ReadHealth(clock=lambda: now[0])
        def check():
            return monitoring.security('door', enabled=True, configured=('door',), observations=tracker.snapshot())
        self.assertEqual(check()[0], 503)
        tracker.record('door', True)
        self.assertEqual(check()[0], 200)
        self.assertEqual(check()[1]['radioFreshness'], 'unknown')
        now[0] = 121
        self.assertEqual(check()[0], 503)
        tracker.record('door', False)
        self.assertEqual(check()[0], 503)
        tracker.record('door', True)
        self.assertEqual(check()[0], 200)
        self.assertNotIn('data', check()[1])

    def test_idle_omlx_health_is_not_six_second_activity_freshness(self):
        meta = {'ok': True, 'stale': True, 'ageSeconds': 45, 'error': None}
        snapshot = {'subsystemsMeta': {'fixture': meta}}
        self.assertEqual(monitoring.integration('fixture', snapshot)[0], 503)
        self.assertEqual(monitoring.integration('fixture', snapshot, observation_limit=120)[0], 200)
        meta['error'] = 'PRIVATE'
        self.assertEqual(monitoring.integration('fixture', snapshot, observation_limit=120)[0], 503)
        meta['error'], meta['ageSeconds'] = None, 121
        self.assertEqual(monitoring.integration('fixture', snapshot, observation_limit=120)[0], 503)

    def test_integration_freshness_and_sanitization(self):
        for meta, code in [({'ok': True, 'stale': False}, 200),
                           ({'ok': True, 'stale': True}, 503),
                           ({'ok': True, 'stale': False, 'error': 'PRIVATE'}, 503),
                           ({'ok': False, 'stale': False}, 503)]:
            result = monitoring.integration('plugs', {'subsystemsMeta': {'plugs': meta}})
            self.assertEqual(result[0], code)
            self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(monitoring.integration('bad', {})[0], 404)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.reader = Mock(side_effect=AssertionError('monitor must not read hardware'))
        self.coordinator = Mock()
        self.coordinator.snapshot.return_value = {'subsystemsMeta': {'plugs': {'ok': True, 'stale': False}}}
        self.tracker = read_health.ReadHealth()
        for target, name, value in [(daemon, 'API_TOKEN', 'fixture-token'), (daemon, 'AUTH_MODE', 'trusted-network'),
                (daemon, 'MONITORING_ENABLED', True), (daemon, 'SECURITY_POLL_ALIASES', ('door',)),
                (daemon, 'STATE_COORDINATOR', self.coordinator), (daemon, 'ALLOWED_ORIGINS', set()),
                (daemon.security_status, 'read_status', self.reader),
                (read_health, 'SECURITY_HEALTH', self.tracker)]:
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        from http.server import ThreadingHTTPServer
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), daemon.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, path, token='fixture-token'):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        try:
            conn.request('GET', path, headers={'x-jarvis-token': token})
            response = conn.getresponse()
            return response.status, json.loads(response.read()), dict(response.getheaders())
        finally:
            conn.close()

    def test_device_coverage_auth_and_cache_only(self):
        from jarvisd_core.device_health import validate
        inventory = validate({'version': 1, 'devices': [
            {'id': 'speaker', 'name': 'Speaker', 'kind': 'tcp',
             'host': '192.168.1.2', 'port': 8009, 'expectation': 'always'}]})
        probes = Mock()
        probes.snapshot.return_value = {'speaker': {'ok': True, 'ageSeconds': 1}}
        with patch.object(daemon, 'DEVICE_REGISTRY', inventory), patch.object(daemon, 'DEVICE_PROBES', probes):
            self.assertEqual(self.request('/api/v1/health', token='')[0], 401)
            code, body, _ = self.request('/api/v1/health')
            self.assertEqual(code, 200)
            self.assertEqual(body['deviceHealth']['devices'][0]['scope'], 'tcp_reachability')
            self.assertNotIn('192.168.1.2', json.dumps(body))
            probes.tick.assert_not_called()
            self.reader.assert_not_called()
            self.coordinator.snapshot.assert_called_with(client_active=False, start_collectors=False)

    def test_frame_health_reuses_authenticated_cached_overview_without_hardware_reads(self):
        from jarvisd_core.device_health import validate
        inventory = validate({'version': 1, 'devices': [
            {'id': 'picture-frame', 'name': 'Picture frame', 'kind': 'frame', 'expectation': 'always'}]})
        probes = Mock()
        probes.snapshot.return_value = {'picture-frame': {'ok': True, 'ageSeconds': 1,
            'lastAttemptAt': '2026-10-06T00:00:00Z', 'lastSuccessAt': '2026-10-06T00:00:00Z'}}
        monitor = Mock(storage_available=True)
        monitor.store.status.return_value = {}
        with patch.object(daemon, 'DEVICE_REGISTRY', inventory), patch.object(daemon, 'DEVICE_PROBES', probes), \
             patch.object(daemon, 'MONITOR_WORKER', monitor):
            self.assertEqual(self.request('/api/v1/health', token='')[0], 401)
            for path in ('/api/v1/health', '/api/v1/monitor/status', '/api/v1/state?mode=cached'):
                code, body, _ = self.request(path)
                self.assertEqual(code, 200)
                row = body['deviceHealth']['devices'][0]
                self.assertEqual((row['id'], row['state'], row['scope']),
                    ('picture-frame', 'available', 'frame_network_reachability'))
                self.assertEqual(row['lastAttemptAt'], '2026-10-06T00:00:00Z')
            probes.tick.assert_not_called()
            probes.frame.assert_not_called()
            self.reader.assert_not_called()

    def test_dashboard_api_auth_and_private_history(self):
        worker = Mock(storage_available=True)
        worker.store.status.return_value = {'security/door': {'availability': 'unavailable'}}
        worker.store.history.return_value = []
        with patch.object(daemon, 'MONITOR_WORKER', worker):
            self.assertEqual(self.request('/api/v1/monitor/history', token='')[0], 401)
            worker.store.history.assert_not_called()
            self.assertEqual(self.request('/api/v1/monitor/history')[1]['events'], [])
            self.assertEqual(self.request('/api/v1/monitor/status')[0], 200)
            worker.store.history.side_effect = RuntimeError('PRIVATE')
            code, body, _ = self.request('/api/v1/monitor/history')
            self.assertEqual(code, 503)
            self.assertNotIn('PRIVATE', json.dumps(body))
        self.reader.assert_not_called()

    def test_removed_dashboard_routes_return_not_found(self):
        for path in ('/monitoring', '/monitoring.js'):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, token='')[0], 404)
                self.assertEqual(self.request(path)[0], 404)
        self.reader.assert_not_called()
        self.coordinator.snapshot.assert_not_called()

    def test_monitor_auth_and_no_hardware_reads(self):
        path = '/api/v1/monitor/security/door'
        self.assertEqual(self.request(path, token='')[0], 401)
        self.assertEqual(self.request(path)[0], 503)
        self.tracker.record('door', True)
        code, body, headers = self.request(path)
        self.assertEqual(code, 200)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.reader.assert_not_called()
        self.coordinator.snapshot.assert_not_called()
        self.assertEqual(self.request(path + '?refresh=true')[0], 400)

    def test_on_demand_auth_missing_expiry_and_no_polling(self):
        path = '/api/v1/monitor/on-demand/purifier'
        self.assertEqual(self.request(path, token='')[0], 401)
        self.coordinator.snapshot.assert_not_called()
        self.assertEqual(self.request(path)[0], 503)
        self.coordinator.snapshot.assert_called_once_with(client_active=False)
        self.coordinator.snapshot.return_value = {'subsystemsMeta': {
            'purifier': {'ok': True, 'stale': False, 'ageSeconds': 1}}}
        code, body, _ = self.request(path)
        self.assertEqual(code, 200)
        self.assertEqual(body['mode'], 'on_demand')
        self.assertFalse(body['backgroundPolled'])
        self.assertFalse(body['incidentTracking'])
        self.coordinator.snapshot.return_value['subsystemsMeta']['purifier']['stale'] = True
        self.assertEqual(self.request(path)[0], 503)
        self.coordinator.snapshot.reset_mock()
        self.assertEqual(self.request('/api/v1/monitor/on-demand/unknown')[0], 404)
        self.assertEqual(self.request(path + '?refresh=true')[0], 400)
        with patch.object(daemon, 'MONITORING_ENABLED', False):
            self.assertEqual(self.request(path)[0], 503)
        self.coordinator.snapshot.assert_not_called()
        self.coordinator.request_refresh.assert_not_called()
        self.reader.assert_not_called()

    def test_on_demand_read_health_expires_and_recovers(self):
        now = [0.0]
        tracker = read_health.ReadHealth(clock=lambda: now[0])
        with patch.object(read_health, 'ENDPOINT_HEALTH', tracker):
            for name, route in [('presence', '/api/v1/presence'),
                                ('room-audio-pi', '/api/v1/room-audio/pi'),
                                ('room-audio-mac', '/api/v1/room-audio/mac')]:
                path = '/api/v1/monitor/on-demand/' + name
                self.assertEqual(self.request(path)[0], 503)
                tracker.record(route, True)
                self.assertEqual(self.request(path)[0], 200)
                now[0] += 121
                self.assertEqual(self.request(path)[1]['reason'], 'observation_expired')
                tracker.record(route, False)
                self.assertEqual(self.request(path)[0], 503)
                tracker.record(route, True)
                self.assertEqual(self.request(path)[0], 200)
        self.reader.assert_not_called()
        self.coordinator.request_refresh.assert_not_called()

    def test_on_demand_cache_failure_sanitized(self):
        self.coordinator.snapshot.side_effect = RuntimeError('PRIVATE')
        code, body, _ = self.request('/api/v1/monitor/on-demand/purifier')
        self.assertEqual(code, 503)
        self.assertNotIn('PRIVATE', json.dumps(body))

    def test_integrations_cached_only_and_disabled(self):
        path = '/api/v1/monitor/integrations/plugs'
        self.assertEqual(self.request(path)[0], 200)
        self.coordinator.snapshot.assert_called_once_with(client_active=False)
        self.coordinator.request_refresh.assert_not_called()
        with patch.object(daemon, 'MONITORING_ENABLED', False):
            self.assertEqual(self.request(path)[0], 503)
        self.assertEqual(self.coordinator.snapshot.call_count, 1)

    def test_cached_state_does_not_activate_or_refresh(self):
        self.assertEqual(self.request('/api/v1/state?mode=cached')[0], 200)
        self.coordinator.snapshot.assert_called_once_with(client_active=False, start_collectors=False)
        self.coordinator.request_refresh.assert_not_called()
        self.coordinator.snapshot.reset_mock()
        for query in ('mode=cached&refresh=purifier', 'mode=cached&retryCooldown=true',
                      'mode=bad', 'mode=cached&mode=cached', 'mode=', 'mode=cached&refresh='):
            self.assertEqual(self.request('/api/v1/state?' + query)[0], 400)
        self.coordinator.snapshot.assert_not_called()
        self.coordinator.request_refresh.assert_not_called()

    def test_work_diagnostics_are_private_and_cache_only(self):
        self.coordinator.metrics.snapshot.return_value = {}
        self.assertEqual(self.request('/api/v1/diagnostics', token='')[0], 401)
        self.coordinator.metrics.snapshot.assert_not_called()
        self.assertEqual(self.request('/api/v1/diagnostics')[0], 200)
        self.assertEqual(self.request('/api/v1/diagnostics?refresh=true')[0], 400)
        self.coordinator.snapshot.assert_not_called()
        self.coordinator.request_refresh.assert_not_called()
        self.reader.assert_not_called()

    def test_diagnostics_success_does_not_mask_monitor_failure(self):
        self.assertEqual(self.request('/api/v1/security/health')[0], 200)
        self.assertEqual(self.request('/api/v1/monitor/security/door')[0], 503)
        self.assertEqual(self.request('/api/v1/health', token='')[0], 401)
        self.reader.assert_not_called()
