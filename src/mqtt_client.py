import logging
import json
import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)

class MQTTClient:
    def __init__(self, broker="localhost", port=1883, topic="rower/metrics"):
        self.broker = broker
        self.port = port
        self.topic = topic
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.connected = False

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT Broker")
            self.connected = True
        else:
            logger.error(f"Failed to connect to MQTT Broker, return code {rc}")

    def start(self):
        try:
            self.client.connect(self.broker, self.port, 60)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"Could not connect to MQTT broker: {e}")

    def publish(self, metrics):
        if not self.connected:
            return
        
        try:
            payload = json.dumps(metrics)
            self.client.publish(self.topic, payload)
        except Exception as e:
            logger.error(f"Failed to publish MQTT message: {e}")

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
