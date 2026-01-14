from picamera2 import Picamera2
import cv2

picam2 = Picamera2()

# Use full field of view at lower output resolution
video_config = picam2.create_video_configuration(
    main={"size": (1280, 960)}
)

picam2.configure(video_config)
picam2.start()

frame = picam2.capture_array()
frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
print("Captured frame:", frame.shape)
cv2.imwrite("frame.jpg", frame)
cv2.imwrite("col_frame.jpg",frame_bgr)
