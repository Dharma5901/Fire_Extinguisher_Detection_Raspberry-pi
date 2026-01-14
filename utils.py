from PIL import Image
import numpy as np
from datetime import datetime, timedelta
import time
import logging
import subprocess
import cv2
import os
import yaml
import zipfile
from picamera2 import Picamera2
import threading
import json
from logging.handlers import RotatingFileHandler


collecting_flag = threading.Event()

class EventBuffer:
    def __init__(self, buffer_dir, mqtt_client, topic, max_days=7, keep_after_upload=True):
        self.buffer_dir = buffer_dir
        self.mqtt_client = mqtt_client
        self.topic = topic
        self.max_days = max_days
        self.keep_after_upload = keep_after_upload
        os.makedirs(self.buffer_dir, exist_ok=True)
        print(f"[EventBuffer] Buffer dir: {self.buffer_dir} | Keep after upload: {self.keep_after_upload} | Max days: {self.max_days}")

    def is_internet_up(self):
        try:
            subprocess.check_output(['ping', '-c', '1', '8.8.8.8'], stderr=subprocess.DEVNULL)
            return True
        except subprocess.CalledProcessError:
            return False

    def save_event(self, event):
        today = datetime.now().strftime("%Y-%m-%d")
        buffer_file = os.path.join(self.buffer_dir, f"{today}.json")

        if os.path.exists(buffer_file):
            with open(buffer_file, "r") as f:
                data = json.load(f)
        else:
            data = []

        data.append(event)

        with open(buffer_file, "w") as f:
            json.dump(data, f)

        print(f"[EventBuffer] Saved locally → {buffer_file}")

    def upload_event(self, event):
        try:
            self.mqtt_client.send_alert(
                alert_type="missing",
                message=json.dumps(event),
                topic=self.topic
            )
            print(f"[EventBuffer] Sent via MQTT: {event}")
            return True
        except Exception as e:
            print(f"[EventBuffer] MQTT send failed: {e}")
            return False

    def flush(self):
        if not self.is_internet_up():
            print("[EventBuffer] Internet down → skip flush.")
            return

        files = sorted(os.listdir(self.buffer_dir))
        for filename in files:
            filepath = os.path.join(self.buffer_dir, filename)

            try:
                with open(filepath, "r") as f:
                    events = json.load(f)

                for event in events:
                    if not self.upload_event(event):
                        print(f"[EventBuffer] Failed to upload: {event}")
                        break

                if self.keep_after_upload:
                    print(f"[EventBuffer] Uploaded but kept: {filepath}")
                else:
                    os.remove(filepath)
                    print(f"[EventBuffer] Uploaded & removed: {filepath}")

            except Exception as e:
                print(f"[EventBuffer] Failed to process {filepath}: {e}")

    def cleanup(self):
        files = os.listdir(self.buffer_dir)
        cutoff = datetime.now() - timedelta(days=self.max_days)

        for f in files:
            path = os.path.join(self.buffer_dir, f)
            try:
                file_date = datetime.strptime(f.split(".")[0], "%Y-%m-%d")
                if file_date < cutoff:
                    os.remove(path)
                    print(f"[EventBuffer] Deleted old file: {path}")
            except:
                pass

def get_logger(name: str):
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s',
                                  datefmt='%Y-%m-%d %H:%M:%S')

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # Log directory and file setup
    log_dir = 'logs'
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f'{name}.log')  # same name always, rotates internally

    # Rotating file handler: 1MB per file, keep 5 backups
    file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=5)
    file_handler.setFormatter(formatter)

    # Add handlers only once
    if not logger.hasHandlers():
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    logger.info("Logger with rotation has been initialized.")
    return logger


def crop_roi(image: Image.Image, x_center: float = 0.5, y_center: float = 0.39, width: float = 0.29, height: float = 0.37) -> Image.Image:
    try:
        img_width, img_height = image.size
        x_center_px = x_center * img_width
        y_center_px = y_center * img_height
        width_px = width * img_width
        height_px = height * img_height
        left = int(x_center_px - width_px / 2)
        top = int(y_center_px - height_px / 2)
        right = int(x_center_px + width_px / 2)
        bottom = int(y_center_px + height_px / 2)
        left = max(0, left)
        top = max(0, top)
        right = min(img_width, right)
        bottom = min(img_height, bottom)
        return image.crop((left, top, right, bottom))
    except Exception as e:
        return ''


def compare(img, ref_path, x_center: float = 0.5, y_center: float = 0.39, width: float = 0.29, height: float = 0.37):
    try:
        threshold_value = 50
        ref_img = Image.open(ref_path).convert("RGB")
        img1 = np.array(crop_roi(ref_img, x_center, y_center, width, height))
        img2 = np.array(crop_roi(Image.fromarray(img)))

        diff = cv2.absdiff(img1, img2)
        gray_diff = cv2.cvtColor(diff, cv2.COLOR_RGB2GRAY)
        _, thresholded_diff = cv2.threshold(gray_diff, threshold_value, 255, cv2.THRESH_BINARY)
        non_zero_pixels = np.count_nonzero(thresholded_diff)

        if non_zero_pixels > 1500:
            return True, non_zero_pixels
        else:
            return False, non_zero_pixels

    except Exception as e:
        print(f"compare() error: {e}")
        return '', ''


def read_config(path='config.yaml'):
    try:
        with open(path, 'r') as file:
            config = yaml.safe_load(file)
        return config
    except FileNotFoundError:
        raise FileNotFoundError(f"Configuration file '{path}' not found.")
    except yaml.YAMLError as e:
        raise ValueError(f"Error parsing YAML file: {e}")


def get_infer_data(x):
    try:
        img = Image.fromarray(x)
        img = crop_roi(img).convert('RGB')
        img = img.resize((128, 128))
        img = np.array(img, dtype=np.float32)
        img = np.expand_dims(img, axis=0)
        return img / 255.
    except Exception as e:
        return ''


def get_device_id():
    message = subprocess.run('cat /etc/machine-id', shell=True, capture_output=True, text=True)
    return str(message.stdout.strip())


def get_serial_number():
    try:
        output = subprocess.check_output(['cat', '/proc/cpuinfo'], text=True)
        for line in output.splitlines():
            if line.strip().startswith('Serial'):
                return line.strip().split(':')[1].strip()
        return "Serial not found"
    except subprocess.CalledProcessError as e:
        return f"Error running cat: {e}"
    except Exception as e:
        return f"Unexpected error: {e}"


def collect_frames(config, logger, mqtt_client=None):
    collecting_flag.set()  # Mark start

    try:
        dir_path = config.get('STORED_DIR', './collected_data')
        os.makedirs(dir_path, exist_ok=True)

        folder_name = datetime.now().strftime('%Y%m%d_%H%M%S')
        saved_path = os.path.join(dir_path, folder_name)
        os.makedirs(saved_path, exist_ok=True)

        logger.info(f"Collecting and storing frames in `{saved_path}` every {config['INTERVAL_SECONDS']} seconds.")

        picam2 = Picamera2()
        picam2.configure(picam2.create_video_configuration(
            main={"size": (1280, 960)}
        ))
        picam2.start()
        time.sleep(0.5)

        interval_seconds = config.get('INTERVAL_SECONDS', 1)
        no_frames = config.get('NO_FRAMES_COLLECT', 10)

        saved_frame_count = 0
        last_saved_time = time.time()

        while saved_frame_count < no_frames:
            if not collecting_flag.is_set():
                logger.info("Frame collection stopped by user request.")
                break

            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

            current_time = time.time()
            if current_time - last_saved_time >= interval_seconds:
                timestamp = str(datetime.now()).replace(":", "-").replace(" ", "_")
                filename = os.path.join(saved_path, f'{timestamp}.jpg')
                cv2.imwrite(filename, frame_bgr)
                saved_frame_count += 1
                logger.info(f'Frame {saved_frame_count} saved at {timestamp}')
                last_saved_time = current_time

            time.sleep(0.01)

        picam2.stop()
        picam2.close()

        zip_folder = 'collected_data_zipped'
        os.makedirs(zip_folder, exist_ok=True)
        zip_path = os.path.join(zip_folder, f'{folder_name}.zip')

        logger.info(f'Zipping folder `{saved_path}` to `{zip_path}`.')

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(saved_path):
                for file in files:
                    abs_path = os.path.join(root, file)
                    rel_path = os.path.relpath(abs_path, saved_path)
                    zipf.write(abs_path, arcname=rel_path)

        logger.info(f'Frames zipped successfully to {zip_path}.')
        if mqtt_client is not None:
            try:
                mqtt_client.send_alert(f"Frame collection complete. Zip: {zip_path}")
            except Exception as e:
                logger.error(f"MQTT alert failed: {e}")
        else:
            logger.warning("MQTT client is None. Skipping alert.")
        return True

    except Exception as e:
        logger.error(f'Problem occurred during frame collection: {e}')
        return False
    finally:
        collecting_flag.clear()
