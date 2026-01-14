import os
import sys
import secrets
import shutil
from datetime import datetime, timedelta
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, flash, Response, jsonify, make_response, session, url_for
import yaml
import cv2
from picamera2 import Picamera2
import time
import json
import subprocess
from utils import get_logger, get_device_id, collect_frames, collecting_flag
from rpi_mqtt import PiZeroClient

load_dotenv()
app = Flask(__name__, static_url_path='/static')
app.config.update(SESSION_PERMANENT=True)
app.permanent_session_lifetime = timedelta(days=7)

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
STATE_FILE = "app_state.json"  # NEW: persistent state file
app_status = {"running": False, "process": None}
logger = get_logger(name='Flask App')


# ===== Persistent state functions =====
def load_app_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load app state: {e}")
    return {"application_running": False}


def save_app_state(running: bool):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({"application_running": running}, f)
    except Exception as e:
        logger.error(f"Failed to save app state: {e}")


# ===== Config load/save =====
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
    client = PiZeroClient(
        host=config['MQTT']['BROKER'], device_id=config['DEVICE_ID'])
    client.start()
    client.send_alert(
        alert_type='info', message=f'Device Connected, id: {config["DEVICE_ID"]}', topic=config['MQTT']['ALERT_TOPIC']['SBEML/ALERT/01'])
except Exception as e:
    logger.error(f'MQTT init failed: {e}')
    client = None


# ===== Decorators =====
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


# ===== Routes =====
@app.route('/', methods=['GET', 'POST'])
@nocache
def login():
    if session.get('logged_in'):
        state = load_app_state()
        if state.get("application_running"):
            return redirect(url_for('status_page'))
        if app_status["running"] and app_status["process"] and app_status["process"].poll() is None:
            return redirect(url_for('status_page'))
        else:
            return redirect(url_for('new_index'))

    if request.method == 'POST' and request.form['username'] == 'admin' and request.form['password'] == 'admin':
        session['logged_in'] = True
        session.permanent = True
        state = load_app_state()
        if state.get("application_running"):
            return redirect(url_for('status_page'))
        if app_status["running"] and app_status["process"] and app_status["process"].poll() is None:
            return redirect(url_for('status_page'))
        else:
            return redirect(url_for('new_index'))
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


@app.route('/get_config')
@login_required
def get_config():
    cfg = load_config()
    mqtt_cfg = cfg.get("MQTT", {})
    return jsonify({
        "mqtt_broker": mqtt_cfg.get("BROKER", ""),
        "mqtt_port": mqtt_cfg.get("PORT", ""),
        "mqtt_topic": mqtt_cfg.get("TOPIC", ""),
        "mqtt_error_topic": mqtt_cfg.get("ERROR_TOPIC", "")
    })


@app.route('/update_config', methods=['POST'])
@login_required
def update_config():
    config = load_config()
    admin_password = request.form.get("admin_password")

    if admin_password != config.get("APP_PASSWORD", "1234"):
        logger.warning("Incorrect admin password provided for config update.")
        return jsonify({"message": "Incorrect admin password. Configuration not saved."}), 401

    try:
        config["INTERVAL_SECONDS"] = int(request.form.get(
            "INTERVAL_SECONDS", config.get("INTERVAL_SECONDS", 1)))
        config["SOURCE"] = int(request.form.get(
            "SOURCE", config.get("SOURCE", 0)))
        config["DEVICE_ID"] = request.form.get(
            "DEVICE_ID", config.get("DEVICE_ID"))
        config["NO_FRAMES_COLLECT"] = int(request.form.get(
            "NO_FRAMES_COLLECT", config.get("NO_FRAMES_COLLECT", 30)))
        config["INFERENCE_FPS"] = int(request.form.get(
            "INFERENCE_FPS", config.get("INFERENCE_FPS", 5)))
        config["NO_DETECTION_TIMEOUT"] = int(request.form.get(
            "NO_DETECTION_TIMEOUT", config.get("NO_DETECTION_TIMEOUT", 30)))
        config["DETECTION_THRESHOLD"] = int(request.form.get(
            "DETECTION_THRESHOLD", config.get("DETECTION_THRESHOLD", 29)))
        config["STORED_DIR"] = request.form.get(
            "STORED_DIR", config.get("STORED_DIR", "collected_data"))
        config["MASTER_DEVICE_NAME"] = request.form.get(
            "MASTER_DEVICE_NAME", config.get("MASTER_DEVICE_NAME", ""))
        config["MASTER_IP_ADDRESS"] = request.form.get(
            "MASTER_IP_ADDRESS", config.get("MASTER_IP_ADDRESS", ""))
        config["MASTER_SCP_DIR"] = request.form.get(
            "MASTER_SCP_DIR", config.get("MASTER_SCP_DIR", "/home"))
        config["WAIT_TIME"] = int(request.form.get(
            "WAIT_TIME", config.get("WAIT_TIME", 30)))
        config["MOTION_THRESHOLD"] = int(request.form.get(
            "MOTION_THRESHOLD", config.get("MOTION_THRESHOLD", 10000)))
        config["MQTT"] = {
            "USER_NAME": request.form.get("MQTT_USER_NAME", config.get("MQTT", {}).get("USER_NAME", "")),
            "PASSWORD": request.form.get("MQTT_PASSWORD", config.get("MQTT", {}).get("PASSWORD", "")),
            "BROKER": request.form.get("MQTT_BROKER", config.get("MQTT", {}).get("BROKER", "localhost")),
            "PORT": int(request.form.get("MQTT_PORT", config.get("MQTT", {}).get("PORT", 1883))),
            "ALERT_TOPIC": request.form.get("MQTT_ALERT_TOPIC", config.get("MQTT", {}).get("ALERT_TOPIC", "SBEML/ALERT/01")),
            "DEVICE_TOPIC": request.form.get("MQTT_DEVICE_TOPIC", config.get("MQTT", {}).get("DEVICE_TOPIC", "SBEML/01")),
            "ERROR_TOPIC": request.form.get("MQTT_ERROR_TOPIC", config.get("MQTT", {}).get("ERROR_TOPIC", "SBEML/ERROR/01"))
        }

        save_config(config)
        return jsonify({"message": "Configuration saved successfully!"})

    except Exception as e:
        logger.error(f"Error updating config: {e}")
        return jsonify({"message": f"Failed to update configuration. Error: {e}"}), 500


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


@app.route('/start_application', methods=['POST'])
@login_required
def start_application():
    password = request.form.get("password")

    if password != config["APP_PASSWORD"]:
        return "Unauthorized", 401

    if app_status["running"] and app_status["process"] and app_status["process"].poll() is not None:
        logger.warning("[Start] Process is dead. Resetting status.")
        app_status["running"] = False
        app_status["process"] = None

    if not app_status["running"]:
        try:
            app_status["process"] = subprocess.Popen(
                [sys.executable, "inference.py"])
            app_status["running"] = True
            save_app_state(True)  # NEW: persistent state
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

    if password != config["APP_PASSWORD"]:
        logger.warning("[Stop] Incorrect password entered")
        return "Unauthorized", 401

    if app_status["running"] and app_status["process"]:
        logger.info("[Stop] Terminating running process...")
        try:
            app_status["process"].terminate()
            app_status["process"].wait()
            app_status["running"] = False
            app_status["process"] = None
            save_app_state(False)  # NEW: persistent state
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
    mqtt_client = client if client else None
    result = collect_frames(config, logger, mqtt_client=mqtt_client)
    message = "Frames have been collected and zipped." if result else "Problem occurred while collecting frames."
    if mqtt_client:
        try:
            mqtt_client.send_alert(
                alert_type='info',
                message=message,
                topic=config['MQTT']['ALERT_TOPIC']
            )
        except Exception as e:
            logger.error(f"MQTT alert failed: {e}")
    else:
        logger.warning("MQTT client is None. Skipping alert.")
    return message


def gen_frames():
    global picam2, camera_active
    max_retries = 5
    retry_delay = 2

    if not camera_active:
        for attempt in range(1, max_retries + 1):
            try:
                picam2 = Picamera2()
                picam2.configure(picam2.create_video_configuration(
                    main={"size": (1280, 960)}))
                picam2.start()
                time.sleep(0.5)
                camera_active = True
                logger.info(f"Camera initialized successfully on attempt {attempt}")
                break
            except Exception as e:
                logger.error(f"Camera initialization failed (attempt {attempt}/{max_retries}): {e}")
                if attempt < max_retries:
                    time.sleep(retry_delay)
                else:
                    logger.error("Camera initialization failed after max retries.")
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


@app.route('/stop_collect_frames', methods=['POST'])
@login_required
def stop_collect_frames():
    from utils import collecting_flag
    collecting_flag.clear()
    logger.info("Collecting flag cleared — frame collection will stop.")
    return "Stopped frame collection."


@app.route('/status')
def status_page_backup():
    status = "Application is Running" if app_status["running"] else "Application is Stopped"
    return render_template('status_page.html', status=status)


if __name__ == '__main__':
    # ===== Auto-restart logic =====
    state = load_app_state()
    if state.get("application_running"):
        logger.info("[Auto Restart] Previous state was running. Restarting inference...")
        try:
            app_status["process"] = subprocess.Popen(
                [sys.executable, "inference.py"])
            app_status["running"] = True
        except Exception as e:
            logger.error(f"[Auto Restart] Failed to restart inference: {e}")
            app_status["running"] = False
            app_status["process"] = None

    app.run(host='0.0.0.0', debug=True)
