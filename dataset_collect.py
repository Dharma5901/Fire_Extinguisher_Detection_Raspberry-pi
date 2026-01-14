from picamera2 import Picamera2
from datetime import datetime, timedelta
import time
import os
import cv2
import numpy as np

def create_output_dir():
    folder_name = datetime.now().strftime("dataset_%Y%m%d_%H%M%S")
    os.makedirs(folder_name, exist_ok=True)
    return folder_name

def capture_image(picam2, output_dir):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = os.path.join(output_dir, f"img_{timestamp}.jpg")
    
    # Capture to array
    frame = picam2.capture_array()

    # Convert to OpenCV BGR
    frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

    # Draw timestamp text
    text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(frame_bgr, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                1, (0, 255, 0), 2, cv2.LINE_AA)

    # Save image
    cv2.imwrite(filename, frame_bgr)
    print(f"[INFO] Saved: {filename}")

def main():
    picam2 = Picamera2()
    picam2.configure(picam2.create_video_configuration(main={"size": (1280, 960)}))
    picam2.start()

    output_dir = create_output_dir()

    start_time = datetime.now()
    end_time = start_time + timedelta(hours=24)

    print(f"[INFO] Starting dataset collection for 24 hours...")
    print(f"[INFO] Images will be saved in: {output_dir}")

    try:
        while datetime.now() < end_time:
            capture_image(picam2, output_dir)
            time.sleep(60)
    except KeyboardInterrupt:
        print("[INFO] Stopped by user.")
    finally:
        picam2.stop()
        print("[INFO] Dataset collection completed.")

if __name__ == "__main__":
    main()
