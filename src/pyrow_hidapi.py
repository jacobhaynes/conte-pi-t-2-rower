import logging
import time
import csafe
import datetime

try:
    import hid
except ImportError:
    hid = None
    # We can't use logger yet as it's not set up, just print to stderr or rely on module level logger later
    # But we can import logging first.
    pass

logger = logging.getLogger(__name__)

# Minimum time between frames
MIN_FRAME_GAP = 0.050  # 50ms
VENDOR_ID = 0x17a4

class PyRow:
    def __init__(self, device_path, report_id=0x00):
        """
        Initializes the PyRow driver with a specific HID device path.
        """
        self.device_path = device_path
        self.report_id = report_id
        self.dev = None
        self.last_send = datetime.datetime.now()
        
        try:
            self.dev = hid.device()
            self.dev.open_path(device_path)
            self.dev.set_nonblocking(1)
            logger.debug(f"Opened HID device at {device_path} (Report ID: {hex(report_id)})")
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

        # Prepend Report ID
        payload = [self.report_id] + final_cmd

        try:
            # Write key
            # logger.debug(f"Sending HID Packet: {[hex(x) for x in payload]}")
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
                     # logger.debug(f"Read HID Data: {[hex(x) for x in chunk]}")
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
        # Allow passing custom commands for discovery
        return self.send([csafe.CSAFE_GETSTATUS_CMD])

def find():
    """
    Scans for Concept2 PM3 devices using HIDAPI.
    Returns the first connected PyRow instance found.
    """
    logger.info("Scanning for Concept2 devices via HIDAPI...")
    try:
        if not hid:
            logger.warning("hid module not available. Cannot scan for devices.")
            return None
        devices = hid.enumerate()
        c2_candidates = [d for d in devices if d.get('vendor_id') == VENDOR_ID]
        
        if not c2_candidates:
            logger.debug("No Concept2 devices found.")
            return None

        # Sort by interface number to try standard interfaces first if possible
        # Paths are often "X-Y:1.0", "X-Y:1.1". We want interface 0 usually?
        
        # Candidate Report IDs to try
        report_ids = [0x00, 0x02] 
        # 0x00 is standard prepended byte for "No Report ID" acts as ID 0
        # 0x02 is what we see in responses
        
        for d in c2_candidates:
            path = d['path']
            print(f"DEBUG: Testing candidate: {d.get('product_string')} (Interface {d.get('interface_number')}) at {path}")
            logger.debug(f"Testing candidate: {d.get('product_string')} (Interface {d.get('interface_number')}) at {path}")
            
            for rid in report_ids:
                try:
                    # Attempt to open and test with specific Report ID
                    test_row = PyRow(path, report_id=rid)
                    if test_row.dev:
                        # Try a simple command (GETSTATUS)
                        resp = test_row.get_monitor_status()
                        valid = False
                        
                        if resp and len(resp) >= 2:
                            # Check for CSAFE Start Byte (0xF1) at index 0 or 1
                            if resp[0] == csafe.CSAFE_FRAME_START_BYTE:
                                 valid = True
                            elif resp[1] == csafe.CSAFE_FRAME_START_BYTE:
                                 valid = True
                            
                        if valid:
                            logger.info(f"Found valid PM3 on interface {path} using Report ID {hex(rid)}")
                            return test_row
                            
                        # If failed, close and try next ID
                        test_row.close()
                except Exception as e:
                    logger.debug(f"Failed to test interface {path} with ID {rid}: {e}")
                    pass
        
        logger.warning("Concept2 devices found but none responded to CSAFE (Wrong interface or busy?)")
        return None

    except Exception as e:
        logger.error(f"HID Enumeration Error: {e}")
        return None
