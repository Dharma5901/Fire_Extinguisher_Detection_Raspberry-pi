import cv2

# Global variables
drawing = False
start_point = None
end_point = None
bbox = None

def draw_rectangle(event, x, y, flags, param):
    global drawing, start_point, end_point, bbox

    if event == cv2.EVENT_LBUTTONDOWN:
        drawing = True
        start_point = (x, y)
        end_point = (x, y)

    elif event == cv2.EVENT_MOUSEMOVE and drawing:
        end_point = (x, y)

    elif event == cv2.EVENT_LBUTTONUP:
        drawing = False
        end_point = (x, y)
        x1, y1 = start_point
        x2, y2 = end_point
        x_min = min(x1, x2)
        y_min = min(y1, y2)
        w = abs(x2 - x1)
        h = abs(y2 - y1)
        if w > 0 and h > 0:
            bbox = (x_min, y_min, w, h)

def capture_and_get_bbox():
    global bbox, start_point, end_point, drawing

    # Step 1: Capture frame
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Cannot open webcam.")
        return None

    print("Press SPACE to capture an image, or ESC to cancel.")
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        cv2.imshow("Camera - Press SPACE to capture", frame)
        key = cv2.waitKey(1) & 0xFF

        if key == 27:  # ESC
            cap.release()
            cv2.destroyAllWindows()
            return None
        elif key == 32:  # SPACE
            captured_image = frame.copy()
            break

    cap.release()
    cv2.destroyAllWindows()

    # Step 2: Draw on image
    bbox = None
    drawing = False
    start_point = None
    end_point = None

    height, width = captured_image.shape[:2]

    cv2.namedWindow("Draw Bounding Box")
    cv2.setMouseCallback("Draw Bounding Box", draw_rectangle)

    print("Draw a bounding box. Press ENTER to confirm, ESC to cancel.")
    while True:
        img_copy = captured_image.copy()

        if start_point and end_point:
            cv2.rectangle(img_copy, start_point, end_point, (0, 255, 0), 2)

        cv2.imshow("Draw Bounding Box", img_copy)
        key = cv2.waitKey(1) & 0xFF

        if key == 13 and bbox:  # ENTER
            break
        elif key == 27:  # ESC
            bbox = None
            break

    cv2.destroyAllWindows()

    # Step 3: Normalize bbox
    if bbox:
        x, y, w, h = bbox
        nx = x / width
        ny = y / height
        nw = w / width
        nh = h / height
        return (nx, ny, nw, nh)
    else:
        return None
