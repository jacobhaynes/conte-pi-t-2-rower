import logging
import time
import csafe
from pyrow_hidapi import PyRow, find

logger = logging.getLogger(__name__)

class PM3Driver:
    def __init__(self):
        self.pyrow = None
        self.connected = False
        self.last_connect_attempt = 0

    def connect(self):
        if time.time() - self.last_connect_attempt < 5:
            return False
            
        self.last_connect_attempt = time.time()
        
        # Try finding the device
        new_pyrow = None
        try:
            new_pyrow = find()
        except Exception as e:
            logger.debug(f"PM3 Find failed: {e}")
            
        if new_pyrow:
            self.pyrow = new_pyrow
            self.connected = True
            try:
                # Add delay to let PM3 stabilize
                time.sleep(0.5)
                logger.info("PM3 Connected via HIDAPI (Verified by scan)")
                return True
            except Exception as e:
                logger.warning(f"PM3 Post-Connect Error: {e}")
                self.close()
                return False
                 
        return False

    def close(self):
        if self.pyrow:
            try:
                self.pyrow.close()
            except:
                pass
            self.pyrow = None
        self.connected = False

    def update(self):
        # Check if PyRow lost connection (hardware disconnect)
        if self.connected and (not self.pyrow or not self.pyrow.dev):
            logger.warning("PM3 disconnected! Resetting state...")
            self.close()
            self.last_connect_attempt = time.time() # Delay reconnection slightly
            return {}

        if not self.connected:
            if not self.connect():
                return {}

        # Build command to get all needed metrics
        metrics = {}
        
        # Batch all commands into one request to minimize USB transactions
        cmds = [
            csafe.CSAFE_GETPOWER_CMD,
            csafe.CSAFE_GETCADENCE_CMD,
            csafe.CSAFE_GETHORIZONTAL_CMD,
            csafe.CSAFE_GETHRCUR_CMD,
            csafe.CSAFE_GETPACE_CMD
        ]
        
        try:
            # Send all commands in one frame
            resp = self.pyrow.send(cmds)
            if not resp:
                return metrics
                
            # Parse responses sequentially
            # Response: [Status, Cmd1, Len1, Data1..., Cmd2, Len2, Data2...]
            
            idx = 0
            # Skip initial status byte if present (usually 0x?0)
            # Some HID responses tracked include Report ID at index 0
            # PyRow_hidapi returns chunk. If chunk[0] was 0x02 (ReportID), we should skip it.
            # But pyrow_hidapi currently returns invalid if it doesn't match? 
            # Actually pyrow_hidapi returns the raw list.
            # Based on debug logs: [0x2, 0xF1, ...] or [0xF1, ...]
            
            # Since we only return if we find start byte, we can search for it.
            
            # Simple scan for frame start
            start_found = False
            for i in range(len(resp)):
                if resp[i] == csafe.CSAFE_FRAME_START_BYTE:
                    idx = i + 1 # Point to first byte after start
                    start_found = True
                    # Skip Status Byte (0x80 bit set, usually 0x81 or similar)
                    if idx < len(resp) and (resp[idx] & 0x80):
                        idx += 1
                    break
            
            if not start_found:
                # logger.debug(f"Invalid Frame (No Start Byte): {resp}")
                return metrics
            
            # Log the raw response for debugging
            # logger.debug(f"Raw PM3 Response (parsed from idx {idx}): {[hex(x) for x in resp[idx:]]}")

            while idx < len(resp):
                # Check for Frame End
                if resp[idx] == csafe.CSAFE_FRAME_END_BYTE:
                    break
                    
                cmd_id = resp[idx]
                idx += 1
                
                if idx >= len(resp): break
                
                cnt = resp[idx]
                idx += 1
                
                if idx + cnt > len(resp): break
                
                data_bytes = resp[idx : idx+cnt]
                idx += cnt
                
                # Parse value (Little Endian, ignore units byte if present)
                val = 0
                if cnt == 1:
                    val = data_bytes[0]
                elif cnt >= 2:
                    val = data_bytes[0] + (data_bytes[1] << 8)
                
                # Map cmd_id to metric
                if cmd_id == csafe.CSAFE_GETPOWER_CMD:
                    metrics['power'] = val
                elif cmd_id == csafe.CSAFE_GETCADENCE_CMD:
                    metrics['spm'] = val
                elif cmd_id == csafe.CSAFE_GETHORIZONTAL_CMD:
                    metrics['distance'] = val
                elif cmd_id == csafe.CSAFE_GETHRCUR_CMD:
                    metrics['hr'] = val
                elif cmd_id == csafe.CSAFE_GETPACE_CMD:
                    metrics['pace'] = val
                    logger.debug(f"PM3 Raw Pace: {val}")

        except Exception as e:
            logger.error(f"Error fetching metrics: {e}")
            # If error is severe (e.g. read error), close connection
            # But let's let next update cycle handle it
            
        return metrics

    def _parse_value(self, response, cmd_id):
        # Deprecated: use inline parsing for batch response
        pass
