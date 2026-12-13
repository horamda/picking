"""Optional device telemetry is minimal, private and never required by picking."""
import json
import os
import unittest
from unittest.mock import patch

from test_load_control import ControlFlowTest, tearDownModule
from models import LogEntry


class Fixture(ControlFlowTest):
    pass


for name in dir(ControlFlowTest):
    if name.startswith('test_'):
        setattr(Fixture, name, None)


class DeviceTelemetryTest(Fixture):
    def event(self, payload, user='picker', expected=201):
        response = self.client.post('/api/load-control/device-events', json=payload,
            headers={'Authorization': 'Bearer ' + self.tokens[user]})
        self.assertEqual(response.status_code, expected, response.get_data(as_text=True))
        return response.json

    def diagnostics(self, query='', user='admin', expected=200):
        response = self.client.get('/api/load-control/device-diagnostics' + query,
            headers={'Authorization': 'Bearer ' + self.tokens[user]})
        self.assertEqual(response.status_code, expected, response.get_data(as_text=True))
        return response.json

    def test_disabled_endpoint_is_non_blocking_and_does_not_write(self):
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '0'}):
            result = self.event({'event': 'voice_ready', 'platform': 'web'}, expected=202)
        self.assertFalse(result['recorded'])
        self.assertEqual(LogEntry.query.filter_by(entity='device_telemetry').count(), 0)

    def test_enabled_event_stores_only_allowlisted_context(self):
        payload = {'event': 'voice_ready', 'platform': 'android', 'client_version': '1.2.3',
                   'duration_ms': 850, 'transcript': 'dato que no debe persistir',
                   'device_token': 'secreto'}
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            self.assertTrue(self.event(payload)['recorded'])
            report = self.diagnostics()
        row = LogEntry.query.filter_by(entity='device_telemetry').one()
        details = json.loads(row.details)
        self.assertEqual(details, {'version': 1, 'platform': 'android',
                                   'client_version': '1.2.3', 'duration_ms': 850})
        self.assertEqual(report['counts']['voice_ready'], 1)
        self.assertEqual(report['latency']['voice_ready']['average_ms'], 850)
        self.assertNotIn('transcript', json.dumps(report))
        self.assertNotIn('secreto', json.dumps(report))

    def test_recognition_events_do_not_accept_arbitrary_names_or_errors(self):
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            self.event({'event': 'audio_upload', 'platform': 'web'}, expected=400)
            self.event({'event': 'voice_activation_failed', 'platform': 'web',
                        'error_code': 'mensaje con espacios'}, expected=400)
            self.event({'event': 'recognition_rejected', 'platform': 'web'})

    def test_health_allowlist_and_unknown_battery(self):
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            self.event({'event': 'device_health', 'platform': 'android',
                        'battery_percent': 18, 'charging': False,
                        'bluetooth_audio_available': True, 'headset_battery_percent': None,
                        'battery_temperature_tenths': 320, 'device_token': 'secret'})
            report = self.diagnostics()
        detail = json.loads(LogEntry.query.filter_by(entity='device_telemetry').one().details)
        self.assertEqual(detail['battery_percent'], 18)
        self.assertNotIn('headset_battery_percent', detail)
        self.assertNotIn('device_token', detail)
        self.assertEqual(report['recent'][0]['battery_temperature_tenths'], 320)

    def test_health_rejects_invalid_values(self):
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            for fields in ({'battery_percent': 101}, {'battery_percent': True},
                           {'headset_battery_percent': -1}, {'charging': 'false'},
                           {'battery_temperature_tenths': 1001}, {'platform': 'web'}):
                self.event(dict({'event': 'device_health', 'platform': 'android'}, **fields), expected=400)
        self.assertEqual(LogEntry.query.filter_by(entity='device_telemetry').count(), 0)

    def test_health_installation_identifier(self):
        identifier = '12345678-1234-4234-8234-123456789abc'
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            self.event({'event': 'device_health', 'platform': 'android',
                        'installation_id': identifier, 'headset_battery_percent': 0})
            self.event({'event': 'device_health', 'platform': 'android',
                        'installation_id': 'hardware-address'}, expected=400)
            report = self.diagnostics()
        self.assertEqual(report['recent'][0]['installation_id'], identifier)
        self.assertEqual(report['recent'][0]['headset_battery_percent'], 0)
        self.assertEqual(LogEntry.query.filter_by(entity='device_telemetry').count(), 1)

    def test_health_history_pagination_and_permissions(self):
        with patch.dict(os.environ, {'DEVICE_TELEMETRY_ENABLED': '1'}):
            for percent in (80, 60, 40):
                self.event({'event': 'device_health', 'platform': 'android', 'battery_percent': percent})
            self.event({'event': 'voice_ready', 'platform': 'android'})
            url = '/api/load-control/device-health-history'
            admin = {'Authorization': 'Bearer ' + self.tokens['admin']}
            picker = {'Authorization': 'Bearer ' + self.tokens['picker']}
            first = self.client.get(url + '?limit=2', headers=admin)
            self.assertEqual(first.status_code, 200)
            self.assertEqual([r['battery_percent'] for r in first.json['items']], [40, 60])
            second = self.client.get(url + '?limit=2&before=' + str(first.json['next_before']), headers=admin)
            self.assertEqual([r['battery_percent'] for r in second.json['items']], [80])
            self.assertIsNone(second.json['next_before'])
            self.assertEqual(self.client.get(url, headers=picker).status_code, 403)
            self.assertEqual(self.client.get(url + '?limit=201', headers=admin).status_code, 400)

    def test_shared_health_settings(self):
        url = '/api/load-control/device-health-settings'
        admin = {'Authorization': 'Bearer ' + self.tokens['admin']}
        picker = {'Authorization': 'Bearer ' + self.tokens['picker']}
        self.assertEqual(self.client.get(url, headers=admin).json['warning'], 20)
        self.assertEqual(self.client.get(url, headers=picker).status_code, 403)
        values = dict(warning=25, critical=12, stale_seconds=180)
        self.assertEqual(self.client.put(url, json=values, headers=picker).status_code, 403)
        self.assertEqual(self.client.put(url, json=dict(values, critical=30), headers=admin).status_code, 400)
        self.assertEqual(self.client.put(url, json=values, headers=admin).status_code, 200)
        self.assertEqual(self.client.get(url, headers=admin).json['stale_seconds'], 180)
        self.assertEqual(LogEntry.query.filter_by(entity='device_health_configuration').count(), 1)

    def test_diagnostics_permissions_and_range(self):
        self.diagnostics(user='picker', expected=403)
        self.diagnostics('?days=0', expected=400)
        self.diagnostics('?days=texto', expected=400)


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromTestCase(DeviceTelemetryTest)


if __name__ == '__main__':
    unittest.main()
