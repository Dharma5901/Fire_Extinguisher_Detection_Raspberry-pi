# new_app.py
import os
import sys
import secrets
import shutil
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, flash, Response, jsonify, make_response, session, url_for
import yaml
import cv2
from picamera2 import Picamera2
import time
import json
import subprocess
from utils import get_logger, get_device_id, collect_frames
from rpi_mqtt import PiZeroClient

load_dotenv()
app = Flask(__name__, static_url_path='/static')
app.config.update(SESSION_PERMANENT=False)
camera_active = False
picam2 = None

if not os.environ.get('FLASK_SECRET_KEY'):
    key = secrets.token_hex(32)
    with open('.prod_env', 'a') as f:
        f.write(f"\nFLASK_SECRET_KEY={key}\n")
    app.secret_key = key
else:
    app.secret_key = os.environ['FLASK_SECRET_KEY']

CONFIG_PATH = "config/config.yaml"
app_status = {"running": False, "process": None}
logger = get_logger(name='Flask App')

def load_config():
    try:
        with open(CONFIG_PATH, "r") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        return {}

def save_config(config):
    config_dir = os.path.dirname(CONFIG_PATH)
    os.makedirs(config_dir, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f)

def init_config():
    config = load_config()
    config["DEVICE_ID"] = get_device_id()
    config.setdefault("app_password", "admin123")
    save_config(config)

init_config()
config = load_config()

# MQTT Setup
try:
    client = PiZeroClient(host=config['MQTT']['BROKER'], device_id=config['DEVICE_ID'])
    client.start()
    client.send_alert(alert_type='info', message=f'Device Connected, id: {config["DEVICE_ID"]}', topic=config['MQTT']['TOPIC'])
except Exception as e:
    logger.error(f'MQTT init failed: {e}')
    client = None

# Decorators
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def nocache(view):
    @wraps(view)
    def no_cache(*args, **kwargs):
        resp = make_response(view(*args, **kwargs))
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        resp.headers['Pragma'] = 'no-cache'
        resp.headers['Expires'] = '0'
        return resp
    return no_cache

@app.route('/', methods=['GET', 'POST'])
@nocache
def login():
    if request.method == 'POST' and request.form['username'] == 'admin' and request.form['password'] == 'admin':
        session['logged_in'] = True

        # Check if inference.py is actually still running
        if app_status["running"] and app_status["process"] and app_status["process"].poll() is None:
            return redirect(url_for('status_page'))  # Go to status page if app is running
        else:
            return redirect(url_for('new_index'))   # Else go to config page
    return render_template('login.html', error='Invalid Credentials' if request.method == 'POST' else None)


@app.route('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/index.html')
@login_required
@nocache
def new_index():
    config = load_config()
    return render_template('new_index.html', config=config)

@app.route('/update_config', methods=['POST'])
@login_required
def update_config():
    config = load_config()
    admin_password = request.form.get("admin_password")
    try:
        config["INTERVAL_SECONDS"] = int(request.form["INTERVAL_SECONDS"])
        config["SOURCE"] = int(request.form["SOURCE"])
        config["DEVICE_ID"] = request.form["DEVICE_ID"]
        config["NO_FRAMES_COLLECT"] = int(request.form["NO_FRAMES_COLLECT"])
        config["INFERENCE_FPS"] = int(request.form["INFERENCE_FPS"])
        config["NO_DETECTION_TIMEOUT"] = int(request.form["NO_DETECTION_TIMEOUT"])
        config["STORED_DIR"] = request.form["STORED_DIR"]
        config["MASTER_DEVICE_NAME"] = request.form["MASTER_DEVICE_NAME"]
        config["MASTER_IP_ADDRESS"] = request.form["MASTER_IP_ADDRESS"]
        if admin_password == "1234":
            config["MASTER_SCP_DIR"] = request.form["MASTER_SCP_DIR"]
            config["MQTT"] = {
                "BROKER": request.form["MQTT_BROKER"],
                "PORT": int(request.form["MQTT_PORT"]),
                "TOPIC": request.form["MQTT_TOPIC"]
            }
        save_config(config)
        return jsonify({"message": "Configuration saved successfully!"})
    except Exception as e:
        logger.error(f"Error updating config: {e}")
        return jsonify({"message": "Failed to update configuration."}), 500

@app.route('/save_bbox', methods=['POST'])
@login_required
def save_bbox():
    bbox = request.get_json()
    if not bbox:
        return jsonify({"message": "No bbox data received"}), 400
    config = load_config()
    config['BBOX'] = bbox
    save_config(config)
    return jsonify({"message": "Bounding box saved successfully!"})

# @app.route('/start_application', methods=['POST'])
# @login_required
# def start_application():
#     password = request.form.get("password")
#     if password != config.get("app_password", "admin123"):
#         return "Unauthorized", 401
#     if not app_status["running"]:
#         app_status["process"] = subprocess.Popen([sys.executable, "inference.py"])
#         app_status["running"] = True
#     return "Application started", 200

@app.route('/start_application', methods=['POST'])
@login_required
def start_application():
    password = request.form.get("password")
    if password != config.get("app_password", "admin123"):
        return "Unauthorized", 401

    # Check if the process was killed manually
    if app_status["running"] and app_status["process"] and app_status["process"].poll() is not None:
        logger.warning("[Start] Process is dead. Resetting status.")
        app_status["running"] = False
        app_status["process"] = None

    if not app_status["running"]:
        try:
            app_status["process"] = subprocess.Popen([sys.executable, "inference.py"])
            app_status["running"] = True
            logger.info("[Start] Application process started.")
        except Exception as e:
            logger.error(f"[Start] Failed to start process: {e}")
            return jsonify({"message": "Failed to start application."}), 500

    return "Application started", 200

@app.route('/stop_application', methods=['POST'])
@login_required
def stop_application():
    data = request.get_json()
    password = data.get("password") if data else None
    logger.info(f"[Stop] Password received: {password}")

    expected_password = config.get("app_password", "admin123")
    if password != expected_password:
        logger.warning("[Stop] Incorrect password entered")
        return "Unauthorized", 401

    if app_status["running"] and app_status["process"]:
        logger.info("[Stop] Terminating running process...")
        try:
            app_status["process"].terminate()
            app_status["process"].wait()
            app_status["running"] = False
            app_status["process"] = None
            logger.info("[Stop] Application successfully stopped.")
        except Exception as e:
            logger.error(f"[Stop] Error terminating process: {e}")
            return jsonify({"message": "Failed to stop application."}), 500
    else:
        logger.info("[Stop] No active process found or already stopped.")

    return jsonify({"message": "Application stopped successfully."})

@app.route('/status_page')
@login_required
def status_page():
    status = "Application is running" if app_status["running"] else "Application is stopped"
    logger.info(f"[Status Page] Current application status: {status}")
    return render_template('status_page.html', status=status)

@app.route('/video_feed')
@login_required
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/ref_video_feed')
@login_required
def ref_video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/set_reference', methods=['POST'])
@login_required
def set_reference():
    image = request.files.get('image')
    if not image:
        return "No image received", 400
    os.makedirs("reference", exist_ok=True)
    save_path = os.path.join("reference", "ref.png")
    image.save(save_path)
    config = load_config()
    config['REF_FRAME_PATH'] = save_path
    save_config(config)
    return "Reference frame saved successfully!"

@app.route('/collect_frames', methods=['POST'])
@login_required
def collect_frames_route():
    config = load_config()
    result = collect_frames(config, logger)
    message = "Frames have been collected and zipped." if result else "Problem occurred while collecting frames."
    try:
        client.send_alert(alert_type='info', message=message, topic=config['MQTT']['TOPIC'])
    except Exception as e:
        logger.error(f"MQTT alert failed: {e}")
    return message

def gen_frames():
    global picam2, camera_active
    if not camera_active:
        try:
            picam2 = Picamera2()
            picam2.configure(picam2.create_video_configuration(main={
        "size": (1280, 960),  # your desired output, keeps 4:3
        "format": "BGR888"
    },
    raw={"size": (2592, 1944)}
))
            picam2.start()
            time.sleep(0.5)
            camera_active = True
        except Exception as e:
            logger.error(f"Failed to start camera: {e}")
            return
    try:
        while camera_active:
            frame = picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            ret, buffer = cv2.imencode('.jpg', frame)
            if not ret:
                continue
            yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    finally:
        if camera_active and picam2:
            try:
                picam2.stop()
                picam2.close()
            except Exception as e:
                logger.error(f"Camera release error: {e}")
            camera_active = False
            picam2 = None

@app.route('/app_status')
@login_required
def get_app_status():
    status = "running" if app_status["running"] else "stopped"
    return jsonify({"status": status})

@app.route('/get_detection_status')
@login_required
def get_detection_status():
    try:
        with open("detection_status.json", "r") as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        logger.error(f"Could not read detection_status.json: {e}")
        return jsonify({
            "total_frames": 0,
            "detected_count": 0,
            "status": "No detection data available"
        }), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)


if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)

