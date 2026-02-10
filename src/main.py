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

    # FORCE DEBUG for diagnosis
    logger.setLevel(logging.DEBUG)
    logging.getLogger('pm3_driver').setLevel(logging.DEBUG)
    logging.getLogger('pyrow_hidapi').setLevel(logging.DEBUG)
    
    if args.verbose:
        logger.debug("Verbose Mode Enabled")
    elif args.quiet:
        pass
        # logger.setLevel(logging.WARNING) # Only show warnings/errors
        # logging.getLogger('pm3_driver').setLevel(logging.WARNING)
        # logging.getLogger('pyrow_hidapi').setLevel(logging.WARNING)
    else:
        # Suppress noisy library logs if not verbose
        # logging.getLogger('pm3_driver').setLevel(logging.INFO)
        # logging.getLogger('pyrow_hidapi').setLevel(logging.INFO)
        pass

    logger.info("Starting Concept 2 Rower Bridge")

    # Configuration (Environment Variables)
    mqtt_broker = os.getenv("MQTT_BROKER", "localhost")
    mqtt_port = int(os.getenv("MQTT_PORT", 1883))
    mqtt_topic = os.getenv("MQTT_TOPIC", "rower/metrics")
    control_topic = os.getenv("MQTT_CONTROL_TOPIC", "rower/control")
    
    # Initialize Core Components
    pm3 = PM3Driver()
    mqtt = MQTTClient(broker=mqtt_broker, port=mqtt_port, topic=mqtt_topic, control_topic=control_topic)
    ble = BLEService(mode=args.mode)

    # Start Services
    # mqtt.start() 
    # await ble.start() 
    # TODO: Re-enable these once verified or if user needs them. 
    # For now, keeping them commented to focus on console output stability as requested.
    # Actually, better to enable them so it's a full fix.
    
    try:
        mqtt.start()
    except:
        logger.warning("MQTT Failed to start (is broker running?)")
        
    try:
        await ble.start()
    except:
        logger.warning("BLE Failed to start")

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
    
    try:
        while not stop_event.is_set():
            # 1. Update / Poll PM3 (or generate fake data)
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
                metrics = pm3.update()
            
            if metrics:
                # Format for display
                pace = metrics.get('pace', 0)
                watts = metrics.get('power', 0)
                spm = metrics.get('spm', 0)
                dist = metrics.get('distance', 0)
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
                except: pass
                
                # 3. BLE Update (Optional)
                try:
                    ble.update_rower_data(metrics)
                except:
                    # In verbose mode, log detailed BLE errors
                    if args.verbose:
                         logger.exception("BLE Update Failed")
                    pass
            else:
                 if not args.quiet:
                     if args.fake or not pm3.connected:
                         print(f"\r... Searching for PM3 ... ", end="", flush=True)
                     else:
                         # Connected but no metrics (read timeout or processing)
                         print(f"\r... Connected - Waiting for stroke data ...   ", end="", flush=True)

            # Poll interval
            await asyncio.sleep(0.5) 
            
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.exception(f"Unexpected error in main loop: {e}")
    finally:
        print("\n") # Newline after rewrite
        logger.info("Shutting down services...")
        if mqtt: mqtt.stop()
        if pm3: pm3.close()
        try:
             if ble: await ble.stop()
        except: pass
        logger.info("Shutdown complete.")

if __name__ == "__main__":
    asyncio.run(main())
