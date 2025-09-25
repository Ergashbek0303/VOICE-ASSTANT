import cv2
import requests
import time

API_URL = "http://192.168.233.54:500/face"

# Load models
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
body_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_fullbody.xml")

# Open webcam
cap = cv2.VideoCapture(0)

while True:
    ret, frame = cap.read()
    if not ret:
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    detections = []  # store all centers

    # Detect faces
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
    for (x, y, w, h) in faces:
        center_x = x + w // 2
        center_y = y + h // 2
        cv2.circle(frame, (center_x, center_y), 5, (0, 0, 255), -1)
        detections.append({"type": "face", "x": int(center_x), "y": int(center_y)})

    # If no faces, detect bodies
    if not detections:
        bodies = body_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3)
        for (x, y, w, h) in bodies:
            center_x = x + w // 2
            center_y = y + h // 2
            cv2.circle(frame, (center_x, center_y), 5, (255, 0, 0), -1)
            detections.append({"type": "body", "x": int(center_x), "y": int(center_y)})

    # Send if we found something
    if detections:
        try:
            response = requests.post(API_URL, json=detections, timeout=1)
            print("Sent:", detections, "->", response.status_code)
        except Exception as e:
            print("⚠️ Error sending:", e)

    cv2.imshow("Face/Body Detection", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

    time.sleep(0.1)  # throttle sending

cap.release()
cv2.destroyAllWindows()