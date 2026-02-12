import asyncio
import logging
import signal
import sys
import os
import argparse
import time
import math
import random
import json
from concurrent.futures import ThreadPoolExecutor

from pm3_driver import PM3Driver
from mqtt_client import MQTTClient
from ble_service import BLEService

# Default Logging Config
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def format_pace(seconds_per_500m):
    """Converts seconds per 500m into MM:SS string."""
    if not seconds_per_500m:
        return "--:--"
    m = int(seconds_per_500m // 60)
    s = int(seconds_per_500m % 60)
    return f"{m}:{s:02d}"

async def main():
    # Parse Arguments
    parser = argparse.ArgumentParser(description="Conte Pi Rower Bridge")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose debug logging (shows hex dump)")
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress dashboard output (for service mode)")
    parser.add_argument("--fake", action="store_true", help="Use fake PM3 data for BLE testing (no rower needed)")
    parser.add_argument("--mode", choices=['rsc', 'ftms', 'dual'], default='rsc',
                        help="BLE mode: rsc (Zwift running), ftms (rowing apps), dual (both). Default: rsc")
    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logging.getLogger('pm3_driver').setLevel(logging.DEBUG)
        logging.getLogger('pyrow_hidapi').setLevel(logging.DEBUG)
        logger.debug("Verbose Mode Enabled")

    logger.info("Starting Concept 2 Rower Bridge")

    # Configuration (Environment Variables)
    mqtt_broker = os.getenv("MQTT_BROKER", "localhost")
    mqtt_port = int(os.getenv("MQTT_PORT", 1883))
    mqtt_topic = os.getenv("MQTT_TOPIC", "rower/metrics")
    control_topic = os.getenv("MQTT_CONTROL_TOPIC", "rower/control")

    # Check for USB Timeout Fix (Raspberry Pi Specific)
    if sys.platform.startswith('linux'):
        try:
            with open('/proc/cmdline', 'r') as f:
                cmdline = f.read()
                if 'dwc_otg.fiq_split_enable=0' not in cmdline:
                    # Only warn if likely on a Pi (look for other pi-specific existing flags or just warn generally on linux arm)
                    # For now, just warn. It's safe to warn if missing.
                    logger.warning("----------------------------------------------------------------")
                    logger.warning("USB TIMEOUT FIX NOT DETECTED!")
                    logger.warning("The kernel parameter 'dwc_otg.fiq_split_enable=0' is missing.")
                    logger.warning("This may cause USB disconnects with the Concept 2 PM3.")
                    logger.warning("Please run './scripts/fix_usb_timeout.sh' on the HOST Pi and reboot.")
                    logger.warning("----------------------------------------------------------------")
                else:
                    logger.debug("USB Timeout fix detected (dwc_otg.fiq_split_enable=0 is present).")
        except Exception as e:
            logger.debug(f"Could not check /proc/cmdline: {e}")
    
    # Initialize Core Components
    pm3 = PM3Driver()
    mqtt = MQTTClient(broker=mqtt_broker, port=mqtt_port, topic=mqtt_topic, control_topic=control_topic)
    ble = BLEService(mode=args.mode)

    # Start Services
    try:
        mqtt.start()
    except Exception as e:
        logger.warning(f"MQTT Failed to start (is broker running?): {e}")
        
    try:
        await ble.start()
    except Exception as e:
        logger.warning(f"BLE Failed to start: {e}")

    stop_event = asyncio.Event()

    def signal_handler():
        logger.info("Signal received, stopping...")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)

    # Mode Switch Callback
    def on_mode_switch(payload):
        try:
            data = json.loads(payload)
            raw_mode = data.get("mode", "").lower()
            
            # Map user-friendly names to internal modes
            mode_map = {
                'row': 'ftms',
                'run': 'rsc',
                'both': 'dual',
                'ftms': 'ftms',
                'rsc': 'rsc',
                'dual': 'dual'
            }
            
            new_mode = mode_map.get(raw_mode)
            
            if new_mode:
                logger.info(f"Received switch mode command: {raw_mode} -> {new_mode}")
                # Schedule the async restart on the main loop
                asyncio.run_coroutine_threadsafe(ble.restart(new_mode), loop)
            else:
                logger.warning(f"Invalid mode received: {raw_mode}")
        except json.JSONDecodeError:
            logger.error("Invalid JSON in control message")
        except Exception as e:
            logger.error(f"Error handling mode switch: {e}")

    mqtt.set_callback(on_mode_switch)

    if args.fake:
        logger.info("FAKE MODE: Generating simulated rowing data")
    else:
        logger.info("Connecting to PM3...")
    
    fake_dist = 0.0
    fake_tick = 0

    # Idle Detection & Cumulative Distance State
    last_dist = 0
    last_move_time = time.time()
    is_idle = False
    total_distance_m = 0
    last_raw_dist = -1
    
    # Create a thread pool for blocking PM3 calls
    executor = ThreadPoolExecutor(max_workers=1)

    try:
        while not stop_event.is_set():
            loop_start = time.time()
            
            # 1. Update / Poll PM3 (or generate fake data)
            metrics = {}
            if args.fake:
                fake_tick += 1
                # Simulate varying pace (100-140 sec/500m = ~1:40-2:20)
                base_pace = 120
                pace_variation = 20 * math.sin(fake_tick * 0.1)
                fake_pace = base_pace + pace_variation
                fake_spm = 28 + int(4 * math.sin(fake_tick * 0.15))
                fake_speed = 500.0 / fake_pace
                fake_dist += fake_speed * 0.5  # 0.5s poll interval
                fake_power = int(2.8 * (fake_speed ** 3) * 10)  # rough watts
                metrics = {
                    'pace': fake_pace,
                    'spm': fake_spm,
                    'power': fake_power,
                    'distance': int(fake_dist),
                    'hr': 0,
                }
            else:
                # Run blocking PM3 update in thread pool
                metrics = await loop.run_in_executor(executor, pm3.update)

            if metrics:
                # --- Cumulative Distance Tracking ---
                raw_dist = metrics.get('distance', 0)
                
                # Init last_raw_dist on first run
                if last_raw_dist == -1:
                    last_raw_dist = raw_dist
                    total_distance_m = raw_dist # Start with current value
                
                delta_dist = raw_dist - last_raw_dist
                if delta_dist < 0:
                    # PM3 Reset (e.g. 218 -> 15)
                    logger.info(f"PM3 Distance Reset detected ({last_raw_dist} -> {raw_dist}). Accumulating.")
                    delta_dist = raw_dist # Treat all new distance as gain
                
                total_distance_m += delta_dist
                last_raw_dist = raw_dist
                
                # Override metrics for consistent BLE reporting
                metrics['distance'] = total_distance_m

                # --- Idle Detection ---
                # Use DELTA for idle detection (robust against resets)
                curr_time = time.time()
                
                # If delta > 0, we are moving
                if delta_dist > 0:
                    last_move_time = curr_time
                    is_idle = False
                elif (curr_time - last_move_time) > 4.0:
                    is_idle = True
                
                # Force zero if idle
                if is_idle:
                    metrics['pace'] = 0
                    metrics['spm'] = 0
                    metrics['power'] = 0
                    # Keep HR and Distance as-is

                # Format for display
                pace = metrics.get('pace', 0)
                watts = metrics.get('power', 0)
                spm = metrics.get('spm', 0)
                dist = metrics.get('distance', 0) # This is now TOTAL distance
                hr = metrics.get('hr', 0)
                
                pace_str = format_pace(pace)
                
                # Highlight active rowing
                if not args.quiet:
                    # Calculate Running Speed for display
                    run_speed = 0.0
                    if pace > 0:
                        run_speed = 500.0 / float(pace)
                    run_kph = run_speed * 3.6

                    if watts > 0 or spm > 0:
                         print(f">> 🚣 {pace_str}/500m {spm}s/m | 🏃 {run_speed:.2f} m/s ({run_kph:.1f} kph) | Dist: {dist}m  ")
                    else:
                         # Idle / Paused
                         print(f"   💤 Idle | Dist: {dist}m  ")


                # 2. Publish (Optional)
                try:
                    mqtt.publish(metrics)
                except Exception as e:
                    logger.debug(f"MQTT Publish failed: {e}")
                
                # 3. BLE Update (Optional)
                try:
                    ble.update_rower_data(metrics)
                except Exception as e:
                     logger.warning(f"BLE Update Failed: {e}")
            else:
                 if not args.quiet:
                     if args.fake or (not args.fake and not pm3.connected):
                         print(f"\r... Searching for PM3 ... ", end="", flush=True)
                     else:
                         # Connected but no metrics (read timeout or processing)
                         print(f"\r... Connected - Waiting for stroke data ...   ", end="", flush=True)

            # Heartbeat Logging (every ~60s)
            if int(time.time()) % 60 == 0:
                logger.info(f"Heartbeat: MQTT={mqtt.connected}, PM3={pm3.connected}, BLE={ble.server is not None}")

            # Poll interval (target 4Hz, account for execution time to prevent drift)
            elapsed = time.time() - loop_start
            sleep_time = max(0.01, 0.25 - elapsed)
            await asyncio.sleep(sleep_time) 
            
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.exception(f"Unexpected error in main loop: {e}")
    finally:
        print("\n") # Newline after rewrite
        logger.info("Shutting down services...")
        if mqtt: mqtt.stop()
        if pm3: pm3.close()
        executor.shutdown(wait=False)
        
        try:
             if ble: await ble.stop()
        except Exception: pass
        logger.info("Shutdown complete.")

if __name__ == "__main__":
    asyncio.run(main())
