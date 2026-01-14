# import os
# import json
# import time
# import threading
# from datetime import datetime, timedelta
# from utils import get_logger
# import socket

# logger = get_logger(__name__)

# class InternetHandler:
#     def __init__(self, buffer_dir, mqtt_client, flush_interval=30, max_days=7):
#         self.buffer_dir = buffer_dir
#         self.mqtt_client = mqtt_client
#         self.flush_interval = flush_interval
#         self.max_days = max_days

#         if not os.path.exists(self.buffer_dir):
#             os.makedirs(self.buffer_dir)

#         self._stop_event = threading.Event()

#     def is_internet_available(self):
#         try:
#             socket.create_connection(("8.8.8.8", 53), timeout=2)
#             return True
#         except OSError:
#             return False

#     def send_event_immediately_or_buffer(self, alert_msg):
#         logger.debug(f"[InternetHandler] Incoming alert: {alert_msg}")
#         if self.is_internet_available():
#             try:
#                 self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
#                 logger.info("[InternetHandler] Sent alert over MQTT")
#             except Exception as e:
#                 logger.error(f"[InternetHandler] MQTT send failed, buffering. Error: {e}")
#                 self._buffer_event(alert_msg)
#         else:
#             logger.warning("[InternetHandler] Internet unavailable, buffering alert")
#             self._buffer_event(alert_msg)

#     def _buffer_event(self, alert_msg):
#         timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
#         filename = f"{timestamp}.json"
#         filepath = os.path.join(self.buffer_dir, filename)
#         try:
#             with open(filepath, "w") as f:
#                 json.dump(alert_msg, f)
#             logger.info(f"[InternetHandler] Buffered alert to {filepath}")
#         except Exception as e:
#             logger.error(f"[InternetHandler] Failed to buffer alert: {e}")

#     def _flush_buffered_events(self):
#         if not self.is_internet_available():
#             logger.warning("[InternetHandler] Internet still unavailable, skipping flush")
#             return
#         logger.info("[InternetHandler] Flushing buffered events")
#         for filename in os.listdir(self.buffer_dir):
#             if not filename.endswith(".json"):
#                 continue
#             filepath = os.path.join(self.buffer_dir, filename)
#             try:
#                 with open(filepath, "r") as f:
#                     alert_msg = json.load(f)
#                 self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
#                 os.remove(filepath)
#                 logger.info(f"[InternetHandler] Resent and deleted: {filename}")
#             except Exception as e:
#                 logger.error(f"[InternetHandler] Failed to resend {filename}: {e}")

#     def _cleanup_old_files(self):
#         cutoff = datetime.now() - timedelta(days=self.max_days)
#         for filename in os.listdir(self.buffer_dir):
#             if not filename.endswith(".json"):
#                 continue
#             try:
#                 ts_str = filename.split(".")[0]
#                 file_time = datetime.strptime(ts_str, "%Y%m%d_%H%M%S_%f")
#                 if file_time < cutoff:
#                     os.remove(os.path.join(self.buffer_dir, filename))
#                     logger.info(f"[InternetHandler] Deleted old file: {filename}")
#             except Exception as e:
#                 logger.error(f"[InternetHandler] Cleanup failed for {filename}: {e}")

#     def _background_loop(self):
#         while not self._stop_event.is_set():
#             try:
#                 self._flush_buffered_events()
#                 self._cleanup_old_files()
#             except Exception as e:
#                 logger.error(f"[InternetHandler] Background task error: {e}")
#             time.sleep(self.flush_interval)

#     def start_background_tasks(self):
#         self._bg_thread = threading.Thread(target=self._background_loop, daemon=True)
#         self._bg_thread.start()
#         logger.info("[InternetHandler] Background tasks started")

#     def stop_background_tasks(self):
#         self._stop_event.set()
#         self._bg_thread.join()
#         logger.info("[InternetHandler] Background tasks stopped")

import os
import json
import time
import threading
from datetime import datetime, timedelta
from utils import get_logger
import socket
logger = get_logger(__name__)

class InternetHandler:
    def __init__(self, buffer_dir, mqtt_client, flush_interval=30, max_days=7):
        self.config = mqtt_client.config
        self.buffer_dir = self.config["EVENT_BUFFER"]["BUFFER_DIR"]
        self.log_dir = self.config["EVENT_BUFFER"]["LOG_DIR"]
        self.mqtt_client = mqtt_client
        self.flush_interval = flush_interval
        self.max_days = max_days

        if not os.path.exists(self.buffer_dir):
            os.makedirs(self.buffer_dir)
            logger.info(f"[InternetHandler] Created buffer directory: {self.buffer_dir}")

        self._stop_event = threading.Event()

    def is_internet_available(self):
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=2)
            logger.debug("[InternetHandler] Internet check: Available")
            return True
        except OSError:
            logger.debug("[InternetHandler] Internet check: Unavailable")
            return False

    def send_event_immediately_or_buffer(self, alert_msg):
        logger.debug(f"[InternetHandler] Incoming alert: {alert_msg}")
        if self.is_internet_available():
            try:
                self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
                logger.info("[InternetHandler] Sent alert over MQTT")
            except Exception as e:
                logger.error(f"[InternetHandler] MQTT send failed, buffering. Error: {e}")
                self._buffer_event(alert_msg)
        else:
            logger.warning("[InternetHandler] Internet unavailable, buffering alert")
            self._buffer_event(alert_msg)

    def _buffer_event(self, alert_msg):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{timestamp}.json"
        filepath = os.path.join(self.buffer_dir, filename)
        try:
            with open(filepath, "w") as f:
                json.dump(alert_msg, f)
            logger.info(f"[InternetHandler] Buffered alert to {filepath}")
        except Exception as e:
            logger.error(f"[InternetHandler] Failed to buffer alert: {e}")

    def send_error_immediately_or_buffer(self, error_msg, level="error"):
        logger.debug(f"[InternetHandler] Incoming error: {error_msg}")
        if self.is_internet_available():
            try:
                self.mqtt_client.publish_error(error_msg, level=level)
                logger.info("[InternetHandler] Sent error over MQTT")
            except Exception as e:
                logger.error(f"[InternetHandler] MQTT error send failed, buffering. Error: {e}")
                self._buffer_error(error_msg, level)
        else:
            logger.warning("[InternetHandler] Internet unavailable, buffering error")
            self._buffer_error(error_msg, level)

    def _buffer_error(self, message, level):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"error_{timestamp}.json"
        filepath = os.path.join(self.buffer_dir, filename)
        try:
            with open(filepath, "w") as f:
                json.dump({
                    "device_id": self.mqtt_client.device_id,
                    "timestamp": datetime.now().isoformat(),
                    "error": message,
                    "level": level
                }, f)
            logger.info(f"[InternetHandler] Buffered error to {filepath}")
        except Exception as e:
            logger.error(f"[InternetHandler] Failed to buffer error: {e}")

    # def _flush_buffered_events(self):
    #     if not self.is_internet_available():
    #         logger.debug("[InternetHandler] Skipping flush — internet still unavailable")
    #         return

    #     logger.debug("[InternetHandler] Flushing buffered events")
    #     for filename in os.listdir(self.buffer_dir):
    #         if not filename.endswith(".json"):
    #             continue
    #         filepath = os.path.join(self.buffer_dir, filename)
    #         try:
    #             with open(filepath, "r") as f:
    #                 alert_msg = json.load(f)
    #             self.mqtt_client.send_alert(alert_type=alert_msg["type"], message=alert_msg)
    #             os.remove(filepath)
    #             logger.info(f"[InternetHandler] Resent and deleted: {filename}")
    #         except Exception as e:
    #             logger.error(f"[InternetHandler] Failed to resend {filename}: {e}")


    # def flush_buffered_events(self):
    #     if not self.is_internet_available():
    #         logger.info("[InternetHandler] Still offline. Skipping flush.")
    #         return

    #     for filename in os.listdir(self.buffer_dir):
    #         filepath = os.path.join(self.buffer_dir, filename)
    #         try:
    #             with open(filepath, "r") as f:
    #                 msg = json.load(f)

    #             if filename.startswith("error_"):
    #                 self.mqtt_client.publish_error(msg["error"], level=msg.get("level", "error"))
    #             else:
    #                 self.mqtt_client.send_alert(alert_type=msg["type"], message=msg)

    #             os.remove(filepath)
    #             logger.info(f"[InternetHandler] Resent and deleted: {filename}")
    #         except Exception as e:
    #             logger.error(f"[InternetHandler] Failed to process {filename}: {e}")

    def flush_buffered_events(self):
        if not self.is_internet_available():
            logger.info("[InternetHandler] Still offline. Skipping flush.")
            return

        for filename in os.listdir(self.buffer_dir):
            filepath = os.path.join(self.buffer_dir, filename)
            try:
                with open(filepath, "r") as f:
                    msg = json.load(f)

                if filename.startswith("error_"):
                    self.mqtt_client.send_alert(
                        alert_type="Internet_down",
                        message=msg,
                        topic=self.config["MQTT"]["ERROR_TOPIC"]
                    )
                else:
                    self.mqtt_client.send_alert(
                        alert_type="Internet_down",
                        message=msg,
                        topic=self.config["MQTT"]["ALERT_TOPIC"]
                    )

                os.remove(filepath)
                logger.info(f"[InternetHandler] Resent and deleted: {filename}")
            except Exception as e:
                logger.error(f"[InternetHandler] Failed to process {filename}: {e}")



    def _cleanup_old_files(self):
        cutoff = datetime.now() - timedelta(days=self.max_days)
        for filename in os.listdir(self.buffer_dir):
            if not filename.endswith(".json"):
                continue
            try:
                ts_str = filename.split(".")[0]
                file_time = datetime.strptime(ts_str, "%Y%m%d_%H%M%S_%f")
                if file_time < cutoff:
                    os.remove(os.path.join(self.buffer_dir, filename))
                    logger.info(f"[InternetHandler] Deleted old file: {filename}")
            except Exception as e:
                logger.error(f"[InternetHandler] Cleanup failed for {filename}: {e}")

    def _background_loop(self):
        while not self._stop_event.is_set():
            try:
                self.flush_buffered_events()
                self._cleanup_old_files()
            except Exception as e:
                logger.error(f"[InternetHandler] Background task error: {e}")
            time.sleep(self.flush_interval)

    def start_background_tasks(self):
        self._bg_thread = threading.Thread(target=self._background_loop, daemon=True)
        self._bg_thread.start()
        logger.info("[InternetHandler] Background tasks started")

    def stop_background_tasks(self):
        self._stop_event.set()
        self._bg_thread.join()
        logger.info("[InternetHandler] Background tasks stopped")

    def log_local_error(self, message):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            log_path = os.path.join(self.log_dir, "local_error_logs.txt")
            with open(log_path, "a") as f:
                f.write(f"[{datetime.now().isoformat()}] {message}\n")
            
            if hasattr(self.mqtt_client, "publish_error"):
                self.mqtt_client.publish_error(message)
            else:
                print("MQTT client missing publish_error method")
                
        except Exception as e:
            print(f"Failed to log and publish local error: {e}")

