import paho.mqtt.client as mqtt
import json
from datetime import datetime
import logging
import time

logger = logging.getLogger(__name__)

class PiZeroClient:
    def __init__(self, config):
        self.config = config
        self.host = config['MQTT']['BROKER']
        self.device_id = config['DEVICE_ID']
        self.alert_topic = config['MQTT'].get('ALERT_TOPIC')
        self.error_topic = config['MQTT'].get('ERROR_TOPIC')
        self.device_topic = config['MQTT'].get('DEVICE_TOPIC', f"devices/{self.device_id}")
        self.username = config['MQTT'].get('USER_NAME')
        self.password = config['MQTT'].get('PASSWORD')
        self.port = config['MQTT'].get('PORT', 1883)

        self.client = mqtt.Client()
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        self.command_handler = None

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT broker")
            self.client.subscribe(f"commands/{self.device_id}")
            self.client.subscribe("commands/all")
            self.client.publish(f"{self.device_topic}/status", "online", retain=True)
            self.send_alert("mqtt", {"message": "MQTT Connected"})
        else:
            logger.error(f"MQTT connection failed with code {rc}")
            self.send_error("mqtt", f"MQTT connection failed with code {rc}", level="error")
            time.sleep(5)
            try:
                self.client.reconnect()
            except Exception as e:
                logger.error(f"Reconnection failed: {e}")
                self.send_error("mqtt", f"Reconnection failed: {str(e)}", level="critical")

    def _on_disconnect(self, client, userdata, rc):
        if rc != 0:
            logger.warning("Unexpected disconnection from MQTT broker")
            self.client.publish(f"{self.device_topic}/status", "offline", retain=True)
            self.send_alert("mqtt", {"message": "MQTT Disconnected"})
            self.send_error("mqtt", "Unexpected MQTT disconnection", level="warning")
            while True:
                try:
                    self.client.reconnect()
                    break
                except Exception as e:
                    logger.error(f"Reconnection failed: {e}")
                    self.send_error("mqtt", f"Reconnect retry failed: {str(e)}", level="critical")
                    time.sleep(5)
        else:
            logger.info("Disconnected from MQTT broker gracefully")
            self.client.publish(f"{self.device_topic}/status", "offline", retain=True)
            self.send_alert("mqtt", {"message": "MQTT Disconnected"})

    def _on_message(self, client, userdata, msg):
        topic = msg.topic
        try:
            payload = msg.payload.decode('utf-8').strip()
            logger.debug(f"Received payload on topic {topic}: '{payload}'")

            if not payload:
                error_msg = f"Empty payload received on topic {topic}"
                logger.warning(error_msg)
                self.send_error("command", error_msg, level="warning")
                return

            try:
                command = json.loads(payload)
            except json.JSONDecodeError as e:
                error_msg = f"Invalid JSON received on topic {topic}: {e}"
                logger.warning(error_msg)
                self.send_error("command", error_msg, level="error")
                return

            if self.command_handler:
                self.command_handler(command)
            else:
                logger.info(f"Received command: {command}")

        except Exception as e:
            logger.error(f"Error processing message on topic {topic}: {e}")
            self.send_error("command", f"Unhandled message error: {str(e)}", level="critical")

    def start(self):
        try:
            self.client.connect(self.host, port=self.port)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"Initial MQTT connection failed: {e}")
            self.send_error("mqtt", f"Initial connect failed: {str(e)}", level="critical")
            while True:
                try:
                    logger.info("Retrying MQTT connection...")
                    self.client.connect(self.host, port=self.port)
                    self.client.loop_start()
                    break
                except Exception as e:
                    logger.error(f"Retry failed: {e}")
                    self.send_error("mqtt", f"Retry failed: {str(e)}", level="critical")
                    time.sleep(5)

    def send_alert(self, alert_type, message, topic=None):
        payload = {
            "type": alert_type,
            "device_id": self.device_id,
            "timestamp": str(datetime.now()),
            "data": message
        }
        default_topic = f"{self.device_topic}/alert"
        self.client.publish(topic or self.alert_topic or default_topic, json.dumps(payload))

    def send_error(self, error_type, message, level="error"):
        """
        Report an error via MQTT with a severity level.
        Levels: info, warning, error, critical
        """
        full_message = f"{error_type.upper()} - {message}"
        self.publish_error(full_message, level=level)

    def publish_error(self, message, level="error"):
        error_payload = {
            "device_id": self.config['DEVICE_ID'],
            "timestamp": datetime.now().isoformat(),
            "error": message,
            "level": level.lower()
        }
        if self.error_topic:
            self.client.publish(self.error_topic, json.dumps(error_payload))

    def publish_alert(self, payload):
        topic = self.config['MQTT']['ALERT_TOPIC']
        self.client.publish(topic, json.dumps(payload))

    def register_command_handler(self, callback):
        self.command_handler = callback

    def is_connected(self):
        return self.client.is_connected()

    def publish(self, payload, topic=None):
        self.client.publish(topic or self.alert_topic, json.dumps(payload))
