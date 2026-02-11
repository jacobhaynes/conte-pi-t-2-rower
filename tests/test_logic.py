import pytest
import struct
from unittest.mock import MagicMock, patch, call
import sys
import os
import json

from main import format_pace
from ble_service import BLEService, BaseBLEService
from pm3_driver import PM3Driver
from mqtt_client import MQTTClient


# --- format_pace ---

class TestFormatPace:
    def test_even_minutes(self):
        assert format_pace(120) == "2:00"

    def test_with_seconds(self):
        assert format_pace(125) == "2:05"
        assert format_pace(65) == "1:05"

    def test_zero(self):
        assert format_pace(0) == "--:--"

    def test_none(self):
        assert format_pace(None) == "--:--"

    def test_sub_minute(self):
        assert format_pace(45) == "0:45"

    def test_large_pace(self):
        assert format_pace(300) == "5:00"


# --- BLE Data Builders ---

class TestBLERowerData:
    """Test FTMS Rower Data characteristic (0x2AD1) packet building."""

    def setup_method(self):
        self.builder = BaseBLEService()

    def test_full_metrics(self):
        metrics = {'spm': 28, 'distance': 1000, 'pace': 120, 'power': 200, 'hr': 150}
        data = self.builder._build_rower_data(metrics)

        # Parse flags (first 2 bytes, little-endian)
        flags = struct.unpack("<H", data[:2])[0]
        assert flags & (1 << 1)  # SPM present
        assert flags & (1 << 2)  # Distance present
        assert flags & (1 << 3)  # Pace present
        assert flags & (1 << 5)  # Power present
        assert flags & (1 << 9)  # HR present

    def test_zero_pace_excluded(self):
        """Zero pace should NOT set the pace flag (avoids division issues downstream)."""
        metrics = {'pace': 0, 'spm': 20}
        data = self.builder._build_rower_data(metrics)
        flags = struct.unpack("<H", data[:2])[0]
        assert not (flags & (1 << 3))  # Pace NOT present

    def test_zero_hr_excluded(self):
        """Zero HR should NOT set the HR flag."""
        metrics = {'hr': 0, 'spm': 20}
        data = self.builder._build_rower_data(metrics)
        flags = struct.unpack("<H", data[:2])[0]
        assert not (flags & (1 << 9))  # HR NOT present

    def test_empty_metrics(self):
        """Empty metrics should produce just 2 bytes of zero flags."""
        data = self.builder._build_rower_data({})
        assert len(data) == 2
        assert data == b'\x00\x00'

    def test_distance_uint24(self):
        """Distance should be encoded as UINT24 (3 bytes)."""
        metrics = {'distance': 5000}
        data = self.builder._build_rower_data(metrics)
        # Skip 2-byte flags, read 3 bytes as UINT24
        dist_bytes = data[2:5]
        dist = dist_bytes[0] + (dist_bytes[1] << 8) + (dist_bytes[2] << 16)
        assert dist == 5000

    def test_spm_value(self):
        """SPM should be encoded as UINT8."""
        metrics = {'spm': 30}
        data = self.builder._build_rower_data(metrics)
        spm = struct.unpack("<B", data[2:3])[0]
        assert spm == 30


class TestBLERunnerData:
    """Test RSC Measurement characteristic (0x2A53) packet building."""

    def setup_method(self):
        self.builder = BaseBLEService()

    def test_packet_structure(self):
        """RSC packet should be: flags(1) + speed(2) + cadence(1) + distance(4) = 8 bytes."""
        metrics = {'pace': 120, 'spm': 28, 'distance': 500}
        data = self.builder._build_runner_data(metrics)
        assert len(data) == 8

    def test_flags_distance_present(self):
        metrics = {'pace': 120, 'spm': 28, 'distance': 500}
        data = self.builder._build_runner_data(metrics)
        flags = data[0]
        assert flags == 0x02  # Distance Present bit

    def test_speed_encoding(self):
        """Speed should be m/s * 256. pace=100 -> speed=5.0 m/s -> encoded=1280."""
        metrics = {'pace': 100, 'spm': 0, 'distance': 0}
        data = self.builder._build_runner_data(metrics)
        speed_encoded = struct.unpack("<H", data[1:3])[0]
        expected = int((500.0 / 100.0) * 256)  # 1280
        assert speed_encoded == expected

    def test_zero_pace_speed(self):
        """Zero pace should produce zero speed (no division error)."""
        metrics = {'pace': 0, 'spm': 0, 'distance': 0}
        data = self.builder._build_runner_data(metrics)
        speed_encoded = struct.unpack("<H", data[1:3])[0]
        assert speed_encoded == 0

    def test_distance_encoding(self):
        """Distance should be encoded as meters * 10."""
        metrics = {'pace': 120, 'spm': 0, 'distance': 250}
        data = self.builder._build_runner_data(metrics)
        dist_encoded = struct.unpack("<I", data[4:8])[0]
        assert dist_encoded == 2500  # 250 * 10

    def test_missing_fields_default_zero(self):
        """Missing metrics should default to zero, not crash."""
        data = self.builder._build_runner_data({})
        assert len(data) == 8
        speed = struct.unpack("<H", data[1:3])[0]
        cadence = data[3]
        dist = struct.unpack("<I", data[4:8])[0]
        assert speed == 0
        assert cadence == 0
        assert dist == 0


# --- BLE Service ---

class TestBLEServiceInit:
    def test_default_mode(self):
        service = BLEService()
        assert service.mode == 'rsc'

    def test_custom_mode(self):
        service = BLEService(mode='ftms')
        assert service.mode == 'ftms'

    def test_server_initially_none(self):
        service = BLEService()
        assert service.server is None

    def test_update_without_server_is_noop(self):
        """Calling update_rower_data before start() should not crash."""
        service = BLEService()
        service.update_rower_data({'pace': 120, 'spm': 28, 'distance': 100})
        # No exception = pass


# --- PM3 Driver ---

class TestPM3Driver:
    @patch('pm3_driver.find')
    def test_connect_failure(self, mock_find):
        driver = PM3Driver()
        mock_find.return_value = None
        assert driver.update() == {}

    @patch('pm3_driver.find')
    def test_find_exception(self, mock_find):
        driver = PM3Driver()
        mock_find.side_effect = Exception("USB Error")
        assert driver.update() == {}

    @patch('pm3_driver.find')
    def test_connect_cooldown(self, mock_find):
        """Should not retry connection within 5 seconds."""
        driver = PM3Driver()
        mock_find.return_value = None

        driver.update()  # First attempt
        driver.update()  # Should be throttled

        # find() should only be called once due to cooldown
        assert mock_find.call_count == 1

    def test_close_idempotent(self):
        """Calling close() multiple times should not crash."""
        driver = PM3Driver()
        driver.close()
        driver.close()
        assert driver.pyrow is None
        assert driver.connected is False

    def test_disconnect_detection(self):
        """If pyrow.dev becomes None, update should reset state."""
        driver = PM3Driver()
        driver.connected = True
        driver.pyrow = MagicMock()
        driver.pyrow.dev = None  # Simulate hardware disconnect

        result = driver.update()
        assert result == {}
        assert driver.connected is False


# --- MQTT Client ---

class TestMQTTClient:
    def test_publish_when_disconnected(self):
        """Should silently skip when not connected."""
        client = MQTTClient()
        # Should not raise
        client.publish({'pace': 120, 'spm': 28})

    def test_set_callback(self):
        client = MQTTClient()
        cb = MagicMock()
        client.set_callback(cb)
        assert client.on_message_callback is cb

    @patch('mqtt_client.mqtt.Client')
    def test_on_connect_success(self, mock_mqtt_class):
        client = MQTTClient(control_topic="rower/control")
        client.on_connect(None, None, None, 0)
        assert client.connected is True

    @patch('mqtt_client.mqtt.Client')
    def test_on_connect_failure(self, mock_mqtt_class):
        client = MQTTClient()
        client.on_connect(None, None, None, 1)
        assert client.connected is False

    def test_on_message_callback_invoked(self):
        client = MQTTClient(control_topic="rower/control")
        cb = MagicMock()
        client.set_callback(cb)

        msg = MagicMock()
        msg.topic = "rower/control"
        msg.payload = json.dumps({"mode": "row"}).encode()

        client.on_message(None, None, msg)
        cb.assert_called_once_with(json.dumps({"mode": "row"}))

    def test_on_message_wrong_topic(self):
        client = MQTTClient(control_topic="rower/control")
        cb = MagicMock()
        client.set_callback(cb)

        msg = MagicMock()
        msg.topic = "rower/other"
        msg.payload = b"test"

        client.on_message(None, None, msg)
        cb.assert_not_called()
