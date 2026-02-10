import pytest
from unittest.mock import MagicMock, patch
import sys
import os

# Pytest handles pythonpath via pytest.ini now, but imports might need adjustment if not installed as package
# With pythonpath=src in pytest.ini, we can import directly from module names in src

from main import format_pace
from ble_service import BLEService
from pm3_driver import PM3Driver

def test_format_pace():
    assert format_pace(120) == "2:00"
    assert format_pace(125) == "2:05"
    assert format_pace(65) == "1:05"
    assert format_pace(0) == "--:--"
    assert format_pace(None) == "--:--"

def test_ble_service_safety():
    """Test that building data with edge cases (0 pace) doesn't crash."""
    with patch('ble_service.BLEService.update_rower_data'):
        # Initialize service (will use dummy if libs missing, or real if present)
        service = BLEService(mode='rsc')
        
        # Test data
        metrics = {'pace': 0, 'power': 100, 'spm': 20}
        
        try:
            # We want to test _build_runner_data specifically
            # It might not exist on the Dummy class if dependencies are missing
            if hasattr(service, '_build_runner_data'):
                service._build_runner_data(metrics)
            else:
                pytest.skip("BLE dependencies missing, skipping deep inspection")
                
        except ZeroDivisionError:
            pytest.fail("BLEService._build_runner_data raised ZeroDivisionError on 0 pace")

@patch('pm3_driver.find')
def test_pm3_driver_resilience(mock_find):
    """Test that the driver handles connection failures gracefully."""
    driver = PM3Driver()
    
    # Test connect failure returns empty dict
    mock_find.return_value = None
    assert driver.update() == {}
    
    # Test exception during find returns empty dict
    mock_find.side_effect = Exception("USB Error")
    assert driver.update() == {}
