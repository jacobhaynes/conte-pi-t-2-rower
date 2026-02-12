import asyncio
import logging
import struct

logger = logging.getLogger(__name__)

# Try to import BLE dependencies
try:
    from bless import (
        BlessServer,
        BlessGATTCharacteristic,
        GATTCharacteristicProperties,
        GATTAttributePermissions
    )
    from bleak.uuids import uuid16_dict
    BLE_AVAILABLE = True
except ImportError:
    BLE_AVAILABLE = False
    logger.warning("BLE dependencies (bless/bleak) not found. BLE service disabled.")

# UUIDs
FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"
ROWER_DATA_UUID = "00002AD1-0000-1000-8000-00805f9b34fb"
CONTROL_POINT_UUID = "00002AD9-0000-1000-8000-00805f9b34fb"

# Runner Mode UUIDs (Running Speed and Cadence)
RSC_SERVICE_UUID = "00001814-0000-1000-8000-00805f9b34fb"
RSC_MEASUREMENT_UUID = "00002A53-0000-1000-8000-00805f9b34fb"
RSC_FEATURE_UUID = "00002A54-0000-1000-8000-00805f9b34fb"

class BaseBLEService:
    def _build_rower_data(self, metrics):
        # Flags (16 bits)
        # Bit 1: SPM Present
        # Bit 2: Total Distance Present
        # Bit 3: Instantaneous Pace Present
        # Bit 5: Instantaneous Power Present
        # Bit 9: Heart Rate Present
        
        flags = 0x0000
        payload = bytearray()
        
        # Field: Stroke Rate (UINT8) - Bit 1
        if 'spm' in metrics:
             flags |= (1 << 1)
             payload += struct.pack("<B", int(metrics['spm']))

        # Field: Total Distance (UINT24) - Bit 2
        if 'distance' in metrics:
            flags |= (1 << 2)
            d = int(metrics['distance'])
            payload += struct.pack("<I", d)[:3] # UINT24
            
        # Field: Instantaneous Pace (UINT16) - Bit 3 - Seconds per 500m
        if 'pace' in metrics and metrics['pace'] > 0:
             flags |= (1 << 3)
             payload += struct.pack("<H", int(metrics['pace']))
             
        # Field: Instantaneous Power (SINT16) - Bit 5
        if 'power' in metrics:
             flags |= (1 << 5)
             payload += struct.pack("<h", int(metrics['power']))
             
        # Field: Heart Rate (UINT8) - Bit 9
        if 'hr' in metrics and metrics['hr'] > 0:
             flags |= (1 << 9)
             payload += struct.pack("<B", int(metrics['hr']))

        # Prepend flags
        return struct.pack("<H", flags) + payload

    def _build_runner_data(self, metrics):
        """Builder for RSC Measurement (0x2A53)"""
        # Flags (8 bits)
        # Bit 0: Instantaneous Stride Length Present (0)
        # Bit 1: Total Distance Present (1)
        # Bit 2: Status (0=Running)
        
        flags = 0x03 # Distance Present (Bit 1) + Stride Length Present (Bit 0)
        payload = bytearray()
        
        # 1. Instantaneous Speed (UINT16, Unit: m/s * 256)
        # Pace is seconds/500m -> Speed (m/s) = 500 / Pace
        speed_mps = 0
        if 'pace' in metrics and metrics['pace'] > 0:
            speed_mps = 500.0 / float(metrics['pace'])
            
            # Zwift Scaling Hack: It seems Zwift interprets the raw value as MPH 
            # (or we need to boost it to match expectation). 
            # 1 m/s = 2.237 mph.
            speed_mps *= 2.23694
        
        speed_encoded = int(speed_mps * 256)
        payload += struct.pack("<H", speed_encoded)
        
        # 2. Instantaneous Cadence (UINT8, Unit: RPM/SPM)
        # Map Rowing SPM (20-40) to Running Cadence (120-240)
        row_spm = int(metrics.get('spm', 0))
        run_cadence = row_spm * 6
        if run_cadence > 255: run_cadence = 255
        
        payload += struct.pack("<B", run_cadence)
        
        # 3. Instantaneous Stride Length (UINT16, Unit: cm)
        # Zwift seems to require this or Speed might be ignored.
        # Speed = Stride * Cadence
        stride_cm = 0
        if run_cadence > 0:
            steps_per_sec = run_cadence / 60.0
            stride_m = speed_mps / steps_per_sec if steps_per_sec > 0 else 0
            stride_cm = int(stride_m * 100)
            
        payload += struct.pack("<H", stride_cm)
        
        # 4. Total Distance (UINT32, Unit: m * 10)
        dist_m = int(metrics.get('distance', 0))
        dist_encoded = dist_m * 10
        payload += struct.pack("<I", dist_encoded)
        
        packet = struct.pack("<B", flags) + payload
        
        # Debug the exact values sent (only on verbose)
        if speed_encoded > 0:
             logger.debug(f"TX RSC: Speed={speed_mps:.2f}m/s Cad={run_cadence} Stride={stride_cm}cm Dist={dist_m}m")
             
        return packet

if BLE_AVAILABLE:
    class BLEService(BaseBLEService):
        def __init__(self, mode='rsc'):
            self.server = None
            self.mode = mode  # 'rsc', 'ftms', or 'dual'


        async def start(self):
            logger.info(f"Starting BLE Service (mode={self.mode})...")
            try:
                self.server = BlessServer(name="Concept2 Run")
                
                # FTMS Rower Service (for rowing apps like ErgData)
                if self.mode in ('ftms', 'dual'):
                    await self.server.add_new_service(FTMS_SERVICE_UUID)
                    await self.server.add_new_characteristic(
                        FTMS_SERVICE_UUID,
                        ROWER_DATA_UUID,
                        GATTCharacteristicProperties.notify,
                        None,
                        GATTAttributePermissions.readable
                    )
                    logger.info("  Added FTMS Rower service")
                
                # RSC Runner Service (for Zwift running)
                if self.mode in ('rsc', 'dual'):
                    await self.server.add_new_service(RSC_SERVICE_UUID)
                    await self.server.add_new_characteristic(
                        RSC_SERVICE_UUID,
                        RSC_FEATURE_UUID,
                        GATTCharacteristicProperties.read,
                        bytearray([0x03, 0x00]), # Support Stride Length (Bit 0) and Total Distance (Bit 1)
                        GATTAttributePermissions.readable
                    )
                    await self.server.add_new_characteristic(
                        RSC_SERVICE_UUID,
                        RSC_MEASUREMENT_UUID,
                        GATTCharacteristicProperties.notify,
                        None,
                        GATTAttributePermissions.readable
                    )
                    logger.info("  Added RSC Runner service")
                
                await self.server.start()
                logger.info(f"BLE Advertising Started (mode={self.mode}).")
                
            except Exception as e:
                logger.error(f"Failed to start BLE: {e}")

        async def stop(self):
            logger.info("BLE Service Stopping...")
            if self.server:
                await self.server.stop()
                self.server = None # Clear server reference
            logger.info("BLE Service Stopped.")

        async def restart(self, new_mode):
            """Restarts the BLE service with a new mode."""
            if new_mode == self.mode:
                logger.info(f"BLE Service already in mode {new_mode}, ignoring restart.")
                return

            logger.info(f"Restarting BLE Service to change mode: {self.mode} -> {new_mode}")
            await self.stop()
            self.mode = new_mode
            # Short delay to ensure clean cleanup
            await asyncio.sleep(1)
            await self.start()

        def update_rower_data(self, metrics: dict):
            if not self.server:
                return

            # FTMS Rower (rowing apps)
            if self.mode in ('ftms', 'dual'):
                try:
                    r_data = self._build_rower_data(metrics)
                    char = self.server.get_characteristic(ROWER_DATA_UUID)
                    if char:
                        char.value = r_data
                        self.server.update_value(FTMS_SERVICE_UUID, ROWER_DATA_UUID)
                    else:
                        logger.warning(f"BLE Error: Rower Data Characteristic {ROWER_DATA_UUID} not found!")
                except Exception as e:
                    logger.warning(f"Failed to update Rower Data: {e}")

            # RSC Runner (Zwift)
            if self.mode in ('rsc', 'dual'):
                try:
                    run_data = self._build_runner_data(metrics)
                    char = self.server.get_characteristic(RSC_MEASUREMENT_UUID)
                    if char:
                        char.value = run_data
                        if not self.server.update_value(RSC_SERVICE_UUID, RSC_MEASUREMENT_UUID):
                            logger.warning(f"BLE notification failed for {RSC_MEASUREMENT_UUID}")
                    else:
                        logger.warning(f"BLE Error: RSC Characteristic {RSC_MEASUREMENT_UUID} not found!")
                except Exception as e:
                    logger.warning(f"Failed to update Runner Data: {e}")

else:
    class BLEService(BaseBLEService):
        def __init__(self, mode='rsc'):
            self.server = None
            self.mode = mode
            logger.warning("BLE Service initialized in DUMMY mode (no dependencies)")
            
        async def start(self):
            logger.info("BLE Service START (Dummy)")
            
        async def stop(self):
            logger.info("BLE Service STOP (Dummy)")

        async def restart(self, new_mode):
            logger.info(f"BLE Service RESTART (Dummy) -> {new_mode}")
            self.mode = new_mode

        def update_rower_data(self, metrics: dict):
            pass
