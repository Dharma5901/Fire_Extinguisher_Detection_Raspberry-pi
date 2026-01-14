import yaml
import json
import random
import logging
from paho.mqtt import client as mqtt_client

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

# Load config
with open("config/config.yaml", "r") as f:
    config = yaml.safe_load(f)

mqtt_config = config["MQTT"]
broker = mqtt_config["BROKER"]
port = mqtt_config["PORT"]
username = mqtt_config["USER_NAME"]
password = mqtt_config["PASSWORD"]

client_id = f'subscriber-{random.randint(0, 1000)}'

# Track last alert by device_id and status to avoid duplicates
last_alerts = {}

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logging.info("Connected to MQTT Broker!")
        client.subscribe([
            ("SBEML/ALERT/#", 0),
            ("SBEML/ERROR/#", 0),
            ("SBEML/DEVICE/#", 0)
        ])
        logging.info("Subscribed to SBEML/ALERT/#, SBEML/ERROR/#, SBEML/DEVICE/#")
    else:
        logging.error(f"Failed to connect, return code {rc}")

def on_message(client, userdata, msg):
    topic = msg.topic
    payload_str = msg.payload.decode().strip()
    logging.info(f"[MQTT] Topic: {topic} | Raw Payload: {payload_str}")

    if not payload_str:
        logging.warning(f"Empty payload received on topic {topic}")
        return

    try:
        # Only parse JSON for known structured topics
        if topic.startswith("SBEML/ALERT/") or topic.startswith("SBEML/ERROR/"):
            payload = json.loads(payload_str)

            if topic.startswith("SBEML/ALERT/"):
                device_id = payload.get("device_id")
                status = payload.get("message", {}).get("status")
                timestamp = payload.get("message", {}).get("timestamp")
                key = (device_id, status)

                if last_alerts.get(key) != timestamp:
                    last_alerts[key] = timestamp
                    logging.info(f"[ALERT] Device: {device_id}, Status: {status}, Time: {timestamp}")
                else:
                    logging.info(f"[ALERT] Duplicate alert ignored for Device: {device_id}, Status: {status}")

            elif topic.startswith("SBEML/ERROR/"):
                logging.info(f"[ERROR] Message: {json.dumps(payload, indent=2)}")

        elif topic.startswith("SBEML/DEVICE/"):
            # DEVICE topics may contain plain text like "online"
            try:
                payload = json.loads(payload_str)
                logging.info(f"[DEVICE] JSON Message: {json.dumps(payload, indent=2)}")
            except json.JSONDecodeError:
                logging.info(f"[DEVICE] Plain Text: {payload_str}")

        else:
            logging.info(f"[UNKNOWN] Topic: {topic} - Payload: {payload_str}")

    except Exception as e:
        logging.error(f"Error processing message on topic {topic}: {e}")

def connect_mqtt():
    client = mqtt_client.Client(client_id=client_id, protocol=mqtt_client.MQTTv311)
    client.username_pw_set(username, password)
    client.on_connect = on_connect
    client.on_message = on_message
    return client

def run():
    client = connect_mqtt()
    client.enable_logger()  # Enable internal MQTT logging
    client.connect(broker, port)
    client.loop_forever()

if __name__ == '__main__':
    run()
