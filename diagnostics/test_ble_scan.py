import asyncio
import struct
from bleak import BleakScanner, BleakClient

# UUIDs from ble_service.py
ROWER_DATA_UUID = "00002AD1-0000-1000-8000-00805f9b34fb"

def notification_handler(sender, data):
    """Decodes the Rower Data characteristic (FTMS)"""
    # FTMS Rower Data (0x2AD1)
    # Flags (16-bit):
    # Bit 1 (0x02): SPM Present (UINT8)
    # Bit 2 (0x04): Total Distance Present (UINT24)
    # Bit 3 (0x08): Instantaneous Pace Present (UINT16)
    # Bit 5 (0x20): Instantaneous Power Present (SINT16)
    # Bit 9 (0x200): Heart Rate Present (UINT8)

    offset = 0
    flags = struct.unpack_from("<H", data, offset)[0]
    offset += 2
    
    msg_parts = []
    
    # 1. Stroke Rate (0.5 stroke resolution? No, usually unit is strokes/min)
    if flags & 0x02:
        spm = struct.unpack_from("<B", data, offset)[0]
        msg_parts.append(f"Rate: {spm} s/m")
        offset += 1
        
    # 2. Total Distance (UINT24)
    if flags & 0x04:
        # manual unpack 3 bytes
        d_bytes = data[offset : offset+3] + b'\x00' # padding for 4-byte unpack
        dist = struct.unpack("<I", d_bytes)[0]
        msg_parts.append(f"Dist: {dist} m")
        offset += 3

    # 3. Instantaneous Pace (UINT16) - Seconds per 500m
    if flags & 0x08:
        pace_secs = struct.unpack_from("<H", data, offset)[0]
        m = pace_secs // 60
        s = pace_secs % 60
        msg_parts.append(f"Pace: {m}:{s:02d}/500m")
        offset += 2

    # 4. Average Pace logic skipped (Bit 4)
    
    # 5. Instantaneous Power (SINT16)
    if flags & 0x20:
        watts = struct.unpack_from("<h", data, offset)[0]
        msg_parts.append(f"Power: {watts} W")
        offset += 2

    # ... skipped levels/exp energy ...

    # 9. Heart Rate (UINT8)
    if flags & 0x200:
        hr = struct.unpack_from("<B", data, offset)[0]
        msg_parts.append(f"HR: {hr} bpm")
        offset += 1
        
    print(f"Rx: {' | '.join(msg_parts)}")

async def run():
    print("Scanning for 'Concept2 Rower'...")
    device = await BleakScanner.find_device_by_filter(
        lambda d, ad: d.name == "Concept2 Rower"
    )

    if not device:
        print("Device not found! Is the Pi running?")
        return

    print(f"Found device: {device.name} ({device.address})")
    print("Connecting...")

    async with BleakClient(device) as client:
        print("Connected!")
        
        # List Services
        for service in client.services:
            print(f"[Service] {service.uuid} ({service.description})")
            for char in service.characteristics:
                 print(f"  - [Char] {char.uuid} ({char.description}) Properties: {char.properties}")

        # Subscribe to Data
        print("\nSubscribing to Rower Data for 60 seconds... (Go Row!)")
        try:
            await client.start_notify(ROWER_DATA_UUID, notification_handler)
            await asyncio.sleep(60)
            await client.stop_notify(ROWER_DATA_UUID)
        except Exception as e:
            print(f"Error subscribing: {e}")
            
    print("Done.")

if __name__ == "__main__":
    asyncio.run(run())
