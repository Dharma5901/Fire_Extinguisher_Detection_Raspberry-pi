import paho.mqtt.client as mqtt
import json
import sys
import time
import os


root_path = os.path.dirname(os.path.abspath(__file__)) + '/'
with open(root_path + "config.json") as file:
    config = json.load(file)


# Configuration (update as needed)
MQTT_BROKER = config["settings"]["host"]  # or the broker IP
MQTT_PORT = config["settings"]["port"]
MQTT_TOPIC = config["settings"]["topic"]  # update to match config["settings"]["topic"]
USERNAME = config["settings"]["username"]  # if needed
PASSWORD = config["settings"]["password"] # if needed


def publish_message(payload):
    client = mqtt.Client()
    if USERNAME:
        client.username_pw_set(USERNAME, PASSWORD)
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    client.loop_start()
    client.publish(MQTT_TOPIC, json.dumps(payload))
    print(f"Published: {payload}")
    time.sleep(1)
    client.loop_stop()
    client.disconnect()


def main():
    print("Select test message to send:")
    print("1. get_config view")
    print("2. ssh restart")
    print("3. update_config threshold=50")
    print("4. system_resources_status")
    print("5. dataset_collect")
    choice = str(input("Enter choice (1/2/3/4/5): "))
    if choice == '1':
        payload = {"action": "get_config", "subtask": "view"}
    elif choice == '2':
        payload = {"action": "ssh", "subtask": "restart"}
    elif choice == '3':
        payload = {"action": "update_config", "subtask": "threshold", "value": 50}
    elif choice == '4':
    	payload = {"action": "system", "subtask": "resource_status"}
    elif choice == '5':
        payload = {"action": "dataset", "subtask": "collect"}
    else:
        print("Invalid choice.")
        return
    publish_message(payload)

if __name__ == "__main__":
    main() 
