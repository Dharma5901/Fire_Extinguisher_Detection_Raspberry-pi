import paho.mqtt.client as mqtt
import datetime

BROKER = "192.168.1.100" 
PORT = 1883
TOPIC = "fire/alert"
LOG_FILE = "mqtt_alerts.log"

def on_message(client, userdata, msg):
    message = msg.payload.decode()
    log_entry = f"[{datetime.now()}] [{msg.topic}] {message}"
    print(log_entry)

    with open(LOG_FILE, "a") as f:
        f.write(log_entry + "\n")

client = mqtt.Client()
client.on_message = on_message

client.connect(BROKER, PORT)
client.subscribe(TOPIC)

print(f" Subscribed to '{TOPIC}' on broker {BROKER}:{PORT} — printing & logging to '{LOG_FILE}'")

client.loop_forever()
