import asyncio
import logging
import signal
import sys
import os
import argparse
import time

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
    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logging.getLogger('pm3_driver').setLevel(logging.DEBUG)
        logging.getLogger('pyrow_hidapi').setLevel(logging.DEBUG)
        logger.debug("Verbose Mode Enabled")
    elif args.quiet:
        logger.setLevel(logging.WARNING) # Only show warnings/errors
        logging.getLogger('pm3_driver').setLevel(logging.WARNING)
        logging.getLogger('pyrow_hidapi').setLevel(logging.WARNING)
    else:
        # Suppress noisy library logs if not verbose
        logging.getLogger('pm3_driver').setLevel(logging.INFO)
        logging.getLogger('pyrow_hidapi').setLevel(logging.INFO)

    logger.info("Starting Concept 2 Rower Bridge")

    # Configuration (Environment Variables)
    mqtt_broker = os.getenv("MQTT_BROKER", "localhost")
    mqtt_port = int(os.getenv("MQTT_PORT", 1883))
    mqtt_topic = os.getenv("MQTT_TOPIC", "rower/metrics")
    
    # Initialize Core Components
    pm3 = PM3Driver()
    mqtt = MQTTClient(broker=mqtt_broker, port=mqtt_port, topic=mqtt_topic)
    ble = BLEService()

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

    logger.info("Connecting to PM3...")
    
    try:
        while not stop_event.is_set():
            # 1. Update / Poll PM3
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
                    if watts > 0 or spm > 0:
                         print(f"\r>> 🚣 Pace: {pace_str}/500m | Power: {watts}W | Rate: {spm} s/m | Dist: {dist}m | HR: {hr}  ", end="", flush=True)
                    else:
                         # Idle / Paused
                         print(f"\r   💤 Idle | Dist: {dist}m  ", end="", flush=True)


                # 2. Publish (Optional)
                try:
                    mqtt.publish(metrics)
                except: pass
                
                # 3. BLE Update (Optional)
                try:
                    payload = ble._build_rower_data(metrics)
                    await ble.update_rower_data(payload)
                except: pass
            else:
                 if not args.quiet:
                     if not pm3.connected:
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
        logger.info("Shutting down...")
        # mqtt.stop()
        pm3.close()
        # await ble.stop()

if __name__ == "__main__":
    asyncio.run(main())
