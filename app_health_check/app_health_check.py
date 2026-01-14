import subprocess
import json
import paho.mqtt.client as mqtt
import os
import time
import sys

# Load configuration
def load_config(path="config.json"):
    try:
        with open(path, "r") as f:
            config = json.load(f)
        if "settings" not in config or "service" not in config:
            raise KeyError("JSON must contain 'settings' and 'service' keys")
        return config
    except Exception as e:
        print(f"Error loading config: {e}")
        sys.exit(1)

# Check systemd service status
def check_service_status(service_name):
    try:
        result = subprocess.run(
            ["systemctl", "is-active", service_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        return result.stdout.strip()
    except Exception as e:
        return f"error: {e}"

# Publish message to MQTT
def publish_status(client, topic, payload):
    try:
        client.publish(topic, json.dumps(payload))
        print(f"[MQTT] Published: {payload}")
    except Exception as e:
        print(f"Error publishing MQTT message: {e}")

# Main health check logic
def main():
    config = load_config("config.json")
    settings = config["settings"]
    service_name = config["service"]["name"]

    # Read heartbeat interval from config (default: 1 hour)
    heartbeat_interval = settings.get("heartbeat_interval", 3600)
    check_interval = settings.get("check_interval", 10)

    # MQTT setup
    client = mqtt.Client()
    client.username_pw_set(settings.get("username", ""), settings.get("password", ""))
    client.connect(settings.get("host", "localhost"), settings.get("port", 1883), 60)
    client.loop_start()

    # Setup log file
    log_dir = settings.get("log_path", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file_path = os.path.join(log_dir, "fire_service_status.log")

    last_status = None
    last_heartbeat_time = 0

    print(f"🔥 Fire Extinguisher Service Health Check Started...")
    print(f"Checking '{service_name}' every {check_interval} sec, heartbeat every {heartbeat_interval} sec...")

    while True:
        current_time = time.time()
        status = check_service_status(service_name)

        # Detect if status changed
        status_changed = status != last_status
        # Check if heartbeat interval passed
        heartbeat_due = (current_time - last_heartbeat_time) >= heartbeat_interval

        if status_changed or heartbeat_due:
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

            # Log to file
            with open(log_file_path, "a") as log_file:
                log_file.write(f"{timestamp} - {service_name}: {status}\n")

            # Prepare payload (added condo_name)
            payload = {
                "device_id": settings.get("device_id", "DEVICE001"),
                "condo_name": settings.get("condo_name", "Unknown"),
                "service": service_name,
                "status": status,
                "timestamp": timestamp,
                "type": "status_change" if status_changed else "heartbeat"
            }

            # Publish to MQTT
            publish_status(client, settings.get("topic", "health/fire_extinguisher"), payload)

            # Update trackers
            if status_changed:
                last_status = status
            last_heartbeat_time = current_time

        time.sleep(check_interval)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("🛑 Exiting health check...")
        sys.exit(0)
