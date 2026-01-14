# import tflite_runtime.interpreter as tflite
# import numpy as np
# import yaml
# import cv2
# from picamera2 import Picamera2
# import time
# import os
# from datetime import datetime
# from utils import get_logger
# from rpi_mqtt import PiZeroClient
# from internet_handler import InternetHandler

# CONFIG_PATH = "config/config.yaml"


# def load_config():
#     with open(CONFIG_PATH, "r") as f:
#         return yaml.safe_load(f)


# def preprocess_image(frame, width, height, input_dtype):
#     image = cv2.resize(frame, (width, height))
#     image = np.expand_dims(image, axis=0)
#     if input_dtype == np.uint8:
#         return image.astype(np.uint8)
#     else:
#         return image.astype(np.float32) / 255.0


# def main():
#     config = load_config()
#     logger = get_logger(name='Fire Extinguisher Detection')

#     # Load model and config params
#     model_path = config.get("tflite_model_path", "model.tflite")
#     labels_path = config.get("tflite_labels_path", "labels.txt")
#     fps = config.get("INFERENCE_FPS", 10)
#     detection_threshold = config.get("DETECTION_THRESHOLD", 29)  # configurable threshold

#     # Setup MQTT and internet handler
#     mqtt_client = PiZeroClient(config)
#     mqtt_client.start()
#     internet_handler = InternetHandler(config, mqtt_client)
#     internet_handler.start_background_tasks()

#     # Load labels
#     try:
#         with open(labels_path) as f:
#             labels = [line.strip() for line in f.readlines()]
#         fire_index = labels.index("FireExtinguisher")
#         logger.info(f"Labels loaded: {labels}")
#     except Exception as e:
#         logger.error(f"Failed to load labels or find FireExtinguisher label: {e}")
#         return

#     # Load TFLite model
#     try:
#         interpreter = tflite.Interpreter(model_path=model_path)
#         interpreter.allocate_tensors()
#         input_details = interpreter.get_input_details()
#         output_details = interpreter.get_output_details()
#         h, w = input_details[0]['shape'][1:3]
#         input_dtype = input_details[0]['dtype']
#         logger.info(f"Model input shape: {input_details[0]['shape']}, dtype: {input_dtype}")
#     except Exception as e:
#         logger.error(f"Failed to load model: {e}")
#         return

#     # Camera init
#     try:
#         picam2 = Picamera2()
#         picam2.configure(
#             picam2.create_video_configuration(
#                 main={"size": (1280, 960)},
#             )
#         )
#         picam2.start()
#         time.sleep(2)
#     except Exception as e:
#         logger.error(f"Camera initialization failed: {e}")
#         return

#     # Variables
#     background_roi = None
#     frame_count = 0
#     frame_change_count = config.get("FRAME_CHANGE_COUNT", 5)

#     last_motion_time = 0
#     motion_cooldown = config.get("MOTION_COOLDOWN", 0)
#     motion_threshold = config.get("MOTION_THRESHOLD", 10000)
#     first_iteration_done = False  # <-- New flag
#     wait_time = config.get("WAIT_TIME", 30)

#     # ------------------------
#     # Helper function: Inference & Alert with Logging
#     # ------------------------
#     def run_inference_and_alert(ref_frame, send_alerts=True):
#         detected_count = 0
#         total_frames = 5
#         logger.info(f" Starting inference over {total_frames} frames...")

#         for i in range(total_frames):
#             batch_frame = picam2.capture_array()
#             batch_bgr = cv2.cvtColor(batch_frame, cv2.COLOR_RGB2BGR)
#             input_data = preprocess_image(batch_bgr, w, h, input_dtype)
#             interpreter.set_tensor(input_details[0]['index'], input_data)
#             interpreter.invoke()
#             output = interpreter.get_tensor(output_details[0]['index'])[0]
#             pred_index = np.argmax(output)

#             logger.info(f"Frame {i+1}/{total_frames} → Prediction: {labels[pred_index]} ({pred_index})")

#             if pred_index == fire_index:
#                 detected_count += 1

#             time.sleep(1 / max(fps, 1))

#         logger.info(f" Fire Extinguisher detected in {detected_count}/{total_frames} frames.")

#         not_detected_count = total_frames - detected_count

#         # Case: Fire extinguisher missing → send alert ONLY if send_alerts=True
#         if not_detected_count >= detection_threshold and send_alerts:
#             logger.warning(f" ALERT: Fire Extinguisher Missing in {not_detected_count}/{total_frames} frames!")
#             alert_msg = {
#                 "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
#                 "status": "fire_extinguisher_missing",
#                 "type": "fire_extinguisher",
#                 "device_id": config["DEVICE_ID"]
#             }
#             internet_handler.send_event_immediately_or_buffer(alert_msg)
#             os.makedirs("alerts", exist_ok=True)
#             cv2.imwrite(
#                 os.path.join("alerts", f"alert_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"),
#                 ref_frame
#             )

#         # Refresh background
#         post_frame = picam2.capture_array()
#         post_gray = cv2.cvtColor(post_frame, cv2.COLOR_RGB2GRAY)
#         post_gray_roi = cv2.blur(post_gray, (3, 3))
#         logger.debug("Background refreshed with post-inference frame")
#         return post_gray_roi

#     # ------------------------
#     # Main Loop
#     # ------------------------
#     try:
#         while True:
#             time.sleep(1)
#             frame = picam2.capture_array()
#             frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
#             frame_count += 1

#             gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

#             if frame_count % frame_change_count == 0:
#                 gray_roi = gray
#                 gray_roi = cv2.blur(gray_roi, (3, 3))

#                 if background_roi is None:
#                     background_roi = gray_roi
#                     logger.debug("Initialized background frame for motion detection")
#                     continue

#                 diff = cv2.absdiff(background_roi, gray_roi)
#                 _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
#                 thresh = cv2.dilate(thresh, None, iterations=1)

#                 contours, _ = cv2.findContours(
#                     thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

#                 motion_area = sum(cv2.contourArea(c) for c in contours)
#                 motion_detected = motion_area > motion_threshold
#                 logger.info(f"Motion value (sum of contour areas): {motion_area}")

#                 if motion_detected:
#                     current_time = time.time()
#                     if current_time - last_motion_time > motion_cooldown:
#                         last_motion_time = current_time
#                         logger.info(f"Motion detected in frame (Area={motion_area})")

#                         # First inference → do not send alerts
#                         background_roi = run_inference_and_alert(frame, send_alerts=False)
#                         first_iteration_done = True

#                         # ------------------------
#                         # Wait for 30 seconds
#                         # ------------------------
#                         logger.info(" Waiting 30 seconds before forced check...")
#                         start_wait = time.time()
#                         while time.time() - start_wait < wait_time:
#                             _ = picam2.capture_array()
#                             time.sleep(1)

#                         logger.info(" Running forced 30s check...")
#                         # Second inference → send alerts only for missing extinguisher
#                         background_roi = run_inference_and_alert(frame, send_alerts=True)

#     except KeyboardInterrupt:
#         logger.info("Program stopped by user")
#     except Exception as e:
#         logger.error(f"Unexpected error: {e}")
#     finally:
#         picam2.close()
#         logger.info("Camera released")


# if __name__ == '__main__':
#     main()

import tflite_runtime.interpreter as tflite
import numpy as np
import yaml
import cv2
from picamera2 import Picamera2
import time
import os
from datetime import datetime
from utils import get_logger
from rpi_mqtt import PiZeroClient
from internet_handler import InternetHandler

CONFIG_PATH = "config/config.yaml"


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


def preprocess_image(frame, width, height, input_dtype):
    image = cv2.resize(frame, (width, height))
    image = np.expand_dims(image, axis=0)
    if input_dtype == np.uint8:
        return image.astype(np.uint8)
    else:
        return image.astype(np.float32) / 255.0


def main():
    config = load_config()
    logger = get_logger(name='Fire Extinguisher Detection')

    # Load model and config params
    model_path = config.get("tflite_model_path", "model.tflite")
    labels_path = config.get("tflite_labels_path", "labels.txt")
    fps = config.get("INFERENCE_FPS", 10)

    # Setup MQTT and internet handler
    mqtt_client = PiZeroClient(config)
    mqtt_client.start()
    internet_handler = InternetHandler(config, mqtt_client)
    internet_handler.start_background_tasks()

    # Load labels
    try:
        with open(labels_path) as f:
            labels = [line.strip() for line in f.readlines()]
        fire_index = labels.index("FireExtinguisher")
        logger.info(f"Labels loaded: {labels}")
    except Exception as e:
        logger.error(f"Failed to load labels or find FireExtinguisher label: {e}")
        return

    # Load TFLite model
    try:
        interpreter = tflite.Interpreter(model_path=model_path)
        interpreter.allocate_tensors()
        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()
        h, w = input_details[0]['shape'][1:3]
        input_dtype = input_details[0]['dtype']
        logger.info(f"Model input shape: {input_details[0]['shape']}, dtype: {input_dtype}")
    except Exception as e:
        logger.error(f"Failed to load model: {e}")
        return

    # Camera init
    try:
        picam2 = Picamera2()
        picam2.configure(
            picam2.create_video_configuration(
                main={"size": (1280, 960)},
            )
        )
        picam2.start()
        time.sleep(2)
    except Exception as e:
        logger.error(f"Camera initialization failed: {e}")
        return

    # Variables
    background_roi = None
    frame_count = 0
    frame_change_count = config.get("FRAME_CHANGE_COUNT", 5)
    last_motion_time = 0
    motion_cooldown = config.get("MOTION_COOLDOWN", 0)
    motion_threshold = config.get("MOTION_THRESHOLD", 10000)
    wait_time = config.get("WAIT_TIME", 30)

    # -----------------------------------
    # Inference & Alert Function
    # -----------------------------------
    def run_inference_and_alert(ref_frame, send_alerts=True):
        detected_count = 0
        total_frames = 5

        logger.info(f" Starting inference over {total_frames} frames...")

        for i in range(total_frames):
            batch_frame = picam2.capture_array()
            batch_bgr = cv2.cvtColor(batch_frame, cv2.COLOR_RGB2BGR)

            input_data = preprocess_image(batch_bgr, w, h, input_dtype)
            interpreter.set_tensor(input_details[0]['index'], input_data)
            interpreter.invoke()

            output = interpreter.get_tensor(output_details[0]['index'])[0]
            pred_index = np.argmax(output)

            logger.info(f"Frame {i+1}/{total_frames} → Prediction: {labels[pred_index]} ({pred_index})")

            if pred_index == fire_index:
                detected_count += 1

            time.sleep(1 / max(fps, 1))

        logger.info(f" Fire Extinguisher detected in {detected_count}/{total_frames} frames.")

        # 🚨 ALERT: Extinguisher Missing in all frames
        if detected_count == 0 and send_alerts:
            logger.warning("ALERT: Fire Extinguisher Missing in ALL frames!")

            alert_msg = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "fire_extinguisher_missing",
                "type": "fire_extinguisher",
                "device_id": config["DEVICE_ID"]
            }

            internet_handler.send_event_immediately_or_buffer(alert_msg)

            os.makedirs("alerts", exist_ok=True)
            cv2.imwrite(
                os.path.join("alerts", f"alert_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"),
                ref_frame
            )

        # Refresh background after inference
        post_frame = picam2.capture_array()
        post_gray = cv2.cvtColor(post_frame, cv2.COLOR_RGB2GRAY)
        post_gray_roi = cv2.blur(post_gray, (3, 3))

        logger.debug("Background refreshed with post-inference frame")

        return post_gray_roi

    # -----------------------------------
    # Main Loop
    # -----------------------------------
    try:
        while True:
            time.sleep(1)
            frame = picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame_count += 1

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if frame_count % frame_change_count == 0:
                gray_roi = cv2.blur(gray, (3, 3))

                if background_roi is None:
                    background_roi = gray_roi
                    logger.debug("Initialized background frame for motion detection")
                    continue

                diff = cv2.absdiff(background_roi, gray_roi)
                _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
                thresh = cv2.dilate(thresh, None, iterations=1)

                contours, _ = cv2.findContours(
                    thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

                motion_area = sum(cv2.contourArea(c) for c in contours)
                motion_detected = motion_area > motion_threshold
                logger.info(f"Motion value (sum of contour areas): {motion_area}")

                if motion_detected:
                    current_time = time.time()
                    if current_time - last_motion_time > motion_cooldown:
                        last_motion_time = current_time
                        logger.info(f"Motion detected in frame (Area={motion_area})")

                        # First inference (baseline, no alert)
                        background_roi = run_inference_and_alert(frame, send_alerts=False)

                        logger.info(f" Waiting {wait_time} seconds before forced check...")
                        start_wait = time.time()
                        while time.time() - start_wait < wait_time:
                            _ = picam2.capture_array()
                            time.sleep(1)

                        logger.info(" Running forced 30s check...")
                        background_roi = run_inference_and_alert(frame, send_alerts=True)

    except KeyboardInterrupt:
        logger.info("Program stopped by user")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
    finally:
        picam2.close()
        logger.info("Camera released")


if __name__ == '__main__':
    main()
