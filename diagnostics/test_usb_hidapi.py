import hid
import time
import sys
import csafe

# Concept2 Vendor ID
VENDOR_ID = 0x17a4

def get_c2_devices():
    print("Enumerating ALL HID devices...")
    c2_list = []
    try:
        devices = hid.enumerate()
        for d in devices:
            vid = d.get('vendor_id', 0)
            if vid == VENDOR_ID:
                path = d['path']
                print(f"  *** FOUND CONCEPT2 *** Path: {path}, Interface: {d.get('interface_number', '?')}")
                c2_list.append(d)
        
        if not c2_list:
            print("\nConcept2 (0x17a4) not found in the list.")
            sys.exit(1)
            
        return c2_list
            
    except Exception as e:
        print(f"Enumeration error: {e}")
        sys.exit(1)

def build_csafe_command(cmd_bytes):
    # CSAFE Frame: [START, CMD..., CHECKSUM, END]
    cmd = [csafe.CSAFE_FRAME_START_BYTE]
    checksum = 0
    for b in cmd_bytes:
        cmd.append(b)
        checksum = checksum ^ b
    cmd.append(checksum)
    cmd.append(csafe.CSAFE_FRAME_END_BYTE)
    
    # Pad to 21 bytes (Standard PM3 size)
    while len(cmd) < 21:
        cmd.append(0x00)
        
    return cmd

def try_read(h, label):
    # print(f"  [{label}] Reading...")
    start = time.time()
    while time.time() - start < 0.5: # Fast poll
        d = h.read(64)
        if d:
            print(f"  [{label}] READ SUCCESS ({len(d)} bytes): {[hex(x) for x in d]}")
            return True
        time.sleep(0.01)
    return False

def test_device(device_info, index):
    path = device_info['path']
    print(f"\n[{index}] Testing device: {path}...")
    
    h = None
    try:
        h = hid.device()
        h.open_path(path)
        h.set_nonblocking(1)
        
        # Test Command: GETSTATUS
        cmd_status = build_csafe_command([csafe.CSAFE_GETSTATUS_CMD])
        
        # Strategy A: Prepended 0x00 (22 bytes)
        pl1 = [0x00] + cmd_status
        h.write(pl1)
        if try_read(h, f"Dev {index} - Strat A"):
             print(f"  *** BINGO! Device {index} responded to Strategy A ***")
             return True

        # Strategy B: Raw (21 bytes)
        h.write(cmd_status)
        if try_read(h, f"Dev {index} - Strat B"):
             print(f"  *** BINGO! Device {index} responded to Strategy B ***")
             return True
             
    except IOError as e:
        print(f"  Failed to open/write: {e}")
    except Exception as e:
        print(f"  Error: {e}")
    finally:
        if h:
            h.close()
    
    return False

def main():
    c2_devices = get_c2_devices()
    
    print(f"\nFound {len(c2_devices)} interfaces to test.")
    
    success = False
    for i, dev in enumerate(c2_devices):
        if test_device(dev, i):
            success = True
            break # Stop if we found it? Or keep scanning?
            
    if success:
        print("\nSUCCESS! Found a working interface.")
    else:
        print("\nFAILURE. No interfaces responded.")

if __name__ == "__main__":
    main()
