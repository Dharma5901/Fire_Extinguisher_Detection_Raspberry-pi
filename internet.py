import os
import json
import time
import threading
import socket
from datetime import datetime, timedelta

class SmartInternetHandler:
    def __init__(self, buffer_dir, mqtt_client, flush_interval=30, max_days=7):
        self.buffer_dir = buffer_dir
        self.mqtt_client = mqtt_client
        self.flush_interval = flush_interval
        self.max_days = max_days
        self._stop_event = threading.Event()

        os.makedirs(self.buffer_dir, exist_ok=True)

    def is_internet_available(self):
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=2)
            return True
        except OSError:
            return False

    def send_or_buffer_event(self, alert_msg):
        if self.is_internet_available():
            try:
                self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
            except Exception as e:
                print(f"[SmartInternetHandler] MQTT send failed, buffering: {e}")
                self._buffer_event(alert_msg)
        else:
            print("[SmartInternetHandler] Internet unavailable, buffering alert")
            self._buffer_event(alert_msg)

    def _buffer_event(self, alert_msg):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{timestamp}.json"
        filepath = os.path.join(self.buffer_dir, filename)
        try:
            with open(filepath, "w") as f:
                json.dump(alert_msg, f)
            print(f"[SmartInternetHandler] Buffered to: {filepath}")
        except Exception as e:
            print(f"[SmartInternetHandler] Buffer failed: {e}")

    def _resend_buffered_events(self):
        for filename in os.listdir(self.buffer_dir):
            if not filename.endswith(".json"):
                continue
            filepath = os.path.join(self.buffer_dir, filename)
            try:
                with open(filepath, "r") as f:
                    alert_msg = json.load(f)
                self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
                os.remove(filepath)
                print(f"[SmartInternetHandler] Resent and deleted: {filename}")
            except Exception as e:
                print(f"[SmartInternetHandler] Failed to resend {filename}: {e}")

    def _cleanup_old_files(self):
        cutoff = datetime.now() - timedelta(days=self.max_days)
        for filename in os.listdir(self.buffer_dir):
            if not filename.endswith(".json"):
                continue
            try:
                timestamp = filename.split(".")[0]
                file_time = datetime.strptime(timestamp, "%Y%m%d_%H%M%S_%f")
                if file_time < cutoff:
                    os.remove(os.path.join(self.buffer_dir, filename))
                    print(f"[SmartInternetHandler] Deleted old file: {filename}")
            except Exception as e:
                print(f"[SmartInternetHandler] Cleanup error for {filename}: {e}")

    def _background_loop(self):
        while not self._stop_event.is_set():
            if self.is_internet_available():
                self._resend_buffered_events()
            self._cleanup_old_files()
            time.sleep(self.flush_interval)

    def start_background_worker(self):
        self._worker_thread = threading.Thread(target=self._background_loop, daemon=True)
        self._worker_thread.start()
        print("[SmartInternetHandler] Background worker started.")

    def stop_background_worker(self):
        self._stop_event.set()
        self._worker_thread.join()
        print("[SmartInternetHandler] Background worker stopped.")
