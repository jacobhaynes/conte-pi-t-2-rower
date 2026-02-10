import logging
import json
import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)

class MQTTClient:
    def __init__(self, broker="localhost", port=1883, topic="rower/metrics", control_topic="rower/control"):
        self.broker = broker
        self.port = port
        self.topic = topic
        self.control_topic = control_topic
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.connected = False
        self.on_message_callback = None

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT Broker")
            self.connected = True
            # Subscribe to control topic
            if self.control_topic:
                self.client.subscribe(self.control_topic)
                logger.info(f"Subscribed to control topic: {self.control_topic}")
        else:
            logger.error(f"Failed to connect to MQTT Broker, return code {rc}")

    def on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode()
            logger.debug(f"Received MQTT message on {msg.topic}: {payload}")
            
            if msg.topic == self.control_topic and self.on_message_callback:
                self.on_message_callback(payload)
                
        except Exception as e:
            logger.error(f"Error processing MQTT message: {e}")

    def set_callback(self, callback):
        """Set the callback function for received messages."""
        self.on_message_callback = callback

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
