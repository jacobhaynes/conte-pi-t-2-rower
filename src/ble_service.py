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
# Fitness Machine Control Point (Mandatory for some, optional for others, usually needed for Zwift to see it as controllable)
CONTROL_POINT_UUID = "00002AD9-0000-1000-8000-00805f9b34fb"

class BaseBLEService:
    def _build_rower_data(self, metrics):
        # Flags (16 bits)
        # Bit 0: More Data (0)
        # Bit 2: Total Distance Present (1)
        # Bit 3: Instantaneous Pace Present (1)
        # Bit 4: Average Pace Present (0)
        # Bit 5: Instantaneous Power Present (1)
        # Bit 6: Average Power Present (0)
        # Bit 7: Resistance Level Present (0)
        # Bit 8: Exp Energy Present (0)
        # Bit 9: Heart Rate Present (1)
        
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

if BLE_AVAILABLE:
    class BLEService(BaseBLEService):
        def __init__(self):
            self.server = None
            self.notification_queue = asyncio.Queue()

        async def start(self):
            logger.info("Starting BLE Service...")
            try:
                # Initialize Bless Server
                self.server = BlessServer(name="Concept2 Rower")
                
                # Create Service
                await self.server.add_new_service(FTMS_SERVICE_UUID)
                
                # Create Rower Data Characteristic (Notify)
                await self.server.add_new_characteristic(
                    FTMS_SERVICE_UUID,
                    ROWER_DATA_UUID,
                    GATTCharacteristicProperties.notify,
                    None, # Value
                    GATTAttributePermissions.readable # Permissions
                )
                
                # Create Control Point Characteristic (Write/Indicate)
                await self.server.add_new_characteristic(
                    FTMS_SERVICE_UUID,
                    CONTROL_POINT_UUID,
                    GATTCharacteristicProperties.write | GATTCharacteristicProperties.indicate,
                    None, # Value
                    GATTAttributePermissions.writeable # Permissions
                )
                
                # Start Advertising
                await self.server.start()
                logger.info("BLE Advertising Started.")
                
            except Exception as e:
                logger.error(f"Failed to start BLE: {e}")

        async def stop(self):
            if self.server:
                await self.server.stop()

        def update_rower_data(self, data: bytes):
            """
            Updates the value and notifies subscribers.
            """
            if self.server:
                # For Bless:
                self.server.get_characteristic(ROWER_DATA_UUID).value = data
                self.server.update_value(FTMS_SERVICE_UUID, ROWER_DATA_UUID)

else:
    class BLEService(BaseBLEService):
        def __init__(self):
            self.server = None # Compatible attribute
            logger.warning("BLE Service initialized in DUMMY mode (no dependencies)")
            
        async def start(self):
            logger.info("BLE Service START (Dummy)")
            
        async def stop(self):
            logger.info("BLE Service STOP (Dummy)")
            
        def update_rower_data(self, data: bytes):
            pass
