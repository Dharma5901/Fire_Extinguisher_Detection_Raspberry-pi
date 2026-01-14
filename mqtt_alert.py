import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

def send_missing_alert(mqtt_client, config, detection_percent):
    if not mqtt_client:
        logger.warning("MQTT client not available. Cannot send alert.")
        return

    payload = {
        "device_id": config.get("DEVICE_ID", ""),
        "timestamp": datetime.now().isoformat(),
        "status": "Fire Extinguisher Missing",
        "percent_detected": detection_percent
    }

    alert_topic = config.get("MQTT", {}).get("ALERT_TOPIC", "SBEML/ALERT/01")
    mqtt_client.publish(alert_topic, json.dumps(payload))
    logger.info(f"MQTT alert sent to {alert_topic}")
