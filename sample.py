import cv2
import time
import numpy as np
from datetime import datetime
from picamera2 import Picamera2

# ==== CONFIG ====
FRAME_WIDTH = 1280
FRAME_HEIGHT = 960
ROI_SAVE_PATH = "roi.txt"  # file to store ROI coordinates
MOTION_THRESHOLD = 25
MIN_AREA = 500

# ==== Camera Init ====
picam2 = Picamera2()
picam2.configure(picam2.create_video_configuration(main={"size": (FRAME_WIDTH, FRAME_HEIGHT)}))
picam2.start()

# Warm up camera and discard initial frames
time.sleep(2)
for _ in range(5):
    _ = picam2.capture_array()

# ==== Step 1: ROI Selection ====
print("Draw a bounding box for ROI (press ENTER to confirm, C to cancel)")

frame = picam2.capture_array()
frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
roi = cv2.selectROI("Select ROI", frame, fromCenter=False, showCrosshair=True)
cv2.destroyWindow("Select ROI")

roi_x, roi_y, roi_w, roi_h = map(int, roi)
with open(ROI_SAVE_PATH, "w") as f:
    f.write(f"{roi_x},{roi_y},{roi_w},{roi_h}")

print(f"ROI saved: x={roi_x}, y={roi_y}, w={roi_w}, h={roi_h}")

# ==== Step 2: Motion Detection ====
print("Starting motion detection... Press Ctrl+C to exit.")

prev_gray = None

try:
    while True:
        frame = picam2.capture_array()
        if frame is None or frame.size == 0:
            print("Empty frame captured, skipping...")
            continue

        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

        # Extract ROI
        x2, y2 = roi_x + roi_w, roi_y + roi_h
        x2 = min(x2, FRAME_WIDTH)
        y2 = min(y2, FRAME_HEIGHT)
        roi_frame = frame[roi_y:y2, roi_x:x2]

        if roi_frame.size == 0:
            print("Invalid ROI area. Skipping frame.")
            continue

        gray = cv2.cvtColor(roi_frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)

        if prev_gray is None:
            prev_gray = gray
            continue

        # Motion detection
        diff = cv2.absdiff(prev_gray, gray)
        thresh = cv2.threshold(diff, MOTION_THRESHOLD, 255, cv2.THRESH_BINARY)[1]
        thresh = cv2.dilate(thresh, None, iterations=2)

        contours, _ = cv2.findContours(thresh.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        motion_detected = False
        for contour in contours:
            if cv2.contourArea(contour) < MIN_AREA:
                continue
            motion_detected = True
            (x, y, w, h) = cv2.boundingRect(contour)
            cv2.rectangle(roi_frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

        # Draw the main ROI on the original frame
        cv2.rectangle(frame, (roi_x, roi_y), (x2, y2), (255, 0, 0), 2)

        if motion_detected:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(f"motion_{timestamp}.jpg", frame)
            print(f"[{timestamp}] Motion detected!")

        prev_gray = gray

        cv2.imshow("Motion Detection", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

except KeyboardInterrupt:
    print("Stopped by user.")

finally:
    picam2.close()
    cv2.destroyAllWindows()
    print("Camera released.")
