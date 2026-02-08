import hid
import time
import logging
import csafe
import datetime

logger = logging.getLogger(__name__)

# Minimum time between frames
MIN_FRAME_GAP = 0.050  # 50ms
VENDOR_ID = 0x17a4

class PyRow:
    def __init__(self, device_path):
        """
        Initializes the PyRow driver with a specific HID device path.
        """
        self.device_path = device_path
        self.dev = None
        self.last_send = datetime.datetime.now()
        
        try:
            self.dev = hid.device()
            self.dev.open_path(device_path)
            self.dev.set_nonblocking(1)
            logger.info(f"Connected to PM3 via HIDAPI at {device_path}")
        except Exception as e:
            logger.error(f"Failed to open HID device: {e}")
            self.dev = None

    def close(self):
        if self.dev:
            self.dev.close()
            self.dev = None

    def send(self, command):
        """
        Sends a CSAFE command to the PM3 and returns the raw response bytes.
        
        Args:
            command: List of CSAFE command bytes (e.g. [0x80])
        """
        if not self.dev:
            return []

        # Enforce minimum frame gap
        now = datetime.datetime.now()
        delta = now - self.last_send
        delta_secs = delta.seconds + delta.microseconds / 1000000.0
        if delta_secs < MIN_FRAME_GAP:
            time.sleep(MIN_FRAME_GAP - delta_secs)

        # Build CSAFE frame
        final_cmd = [csafe.CSAFE_FRAME_START_BYTE]
        checksum = 0
        for b in command:
            final_cmd.append(b)
            checksum = checksum ^ b
        final_cmd.append(checksum)
        final_cmd.append(csafe.CSAFE_FRAME_END_BYTE)

        # Pad to 21 bytes (Standard PM3 requirement)
        while len(final_cmd) < 21:
            final_cmd.append(0x00)

        # Strategy A: Prepend 0x00 (Report ID)
        payload = [0x00] + final_cmd

        try:
            # Write key
            logger.debug(f"Sending HID Packet: {[hex(x) for x in payload]}")
            res = self.dev.write(payload)
            if res < 0:
                 error = self.dev.error()
                 logger.error(f"HID Write failed: {error}")
                 try:
                     self.close() 
                 except: pass
                 self.dev = None # Force reconnect
                 return []
            
            self.last_send = datetime.datetime.now()

            # Read Loop
            # We try for a short duration to get a response
            start_read = time.time()
            recv_data = []
            
            # 500ms timeout for read
            while time.time() - start_read < 0.5:
                # Read 64 bytes
                chunk = self.dev.read(64)
                if chunk:
                     logger.debug(f"Read HID Data: {[hex(x) for x in chunk]}")
                     # Check if this is a valid frame (starts with Report ID + Start Byte or just Start Byte)
                     # Based on debug output: [0x02, 0xF1, ...]
                     # Index 0=ReportID, Index 1=Start Byte
                     if len(chunk) > 1 and chunk[1] == csafe.CSAFE_FRAME_START_BYTE:
                         return chunk
                     # Should we handle split frames? 
                     # For now, return the first chunk that looks like data
                     return chunk
                     
                time.sleep(0.01)

            return []

        except Exception as e:
            logger.error(f"HID Error during send/read: {e}")
            self.dev = None # Assume disconnected
            return []

    def get_monitor_status(self):
        return self.send([csafe.CSAFE_GETSTATUS_CMD])

def find():
    """
    Scans for Concept2 PM3 devices using HIDAPI.
    Returns the first connected PyRow instance found.
    """
    logger.info("Scanning for Concept2 devices via HIDAPI...")
    try:
        devices = hid.enumerate()
        c2_candidates = [d for d in devices if d.get('vendor_id') == VENDOR_ID]
        
        if not c2_candidates:
            logger.debug("No Concept2 devices found.")
            return None

        # We need to find the *correct* interface.
        # As seen in debugging, there are multiple interfaces (e.g. 0, 1, 2)
        # We will try to open each and send a status command to verify.
        
        for d in c2_candidates:
            path = d['path']
            logger.debug(f"Testing candidate interface: {path}")
            
            try:
                # Attempt to open and test
                test_row = PyRow(path)
                if test_row.dev:
                    # Try a simple command (GETSTATUS)
                    # We send a raw status command wrapped in CSAFE
                    resp = test_row.get_monitor_status()
                    if resp and len(resp) > 2:
                        # Check for CSAFE Start Byte (0xF1) at index 1 (since index 0 is Report ID 0x02)
                        if resp[1] == csafe.CSAFE_FRAME_START_BYTE:
                             logger.info(f"Found valid PM3 on interface {path}")
                             return test_row
                    
                    test_row.close()
            except Exception as e:
                logger.debug(f"Failed to test interface {path}: {e}")
                pass
        
        logger.warning("Concept2 devices found but none responded to CSAFE (Wrong interface or busy?)")
        return None

    except Exception as e:
        logger.error(f"HID Enumeration Error: {e}")
        return None
