import socket
import paho.mqtt.client as mqtt
import os
import json
import time
import threading
import sys

import psutil
import subprocess
import logging

import logging.handlers as lh
import logging as log
import yaml

from datetime import datetime
from pytz import timezone, utc


#  ------------------------------------------
#   Custom time (Singapore Time) for logging
#  ------------------------------------------

def custom_time(*args):
    utc_dt = utc.localize(datetime.utcnow())
    my_tz = timezone("Singapore")
    converted = utc_dt.astimezone(my_tz)
    return converted.timetuple()


root_path = os.path.dirname(os.path.abspath(__file__)) + '/'
global thread_stop
thread_stop = False


with open(root_path + "config.json") as file:
    config = json.load(file)
if not os.path.exists(root_path + config["settings"]["log_path"]):
    os.system("mkdir {}".format(root_path + config["settings"]["log_path"]))



log_level = log.DEBUG
if "verbose" in config.keys():
    if config["verbose"] is True:
        log_level = log.DEBUG

log.basicConfig(level=log_level, datefmt='%d-%b-%y %H:%M:%S',
                format=f'%(asctime)s - sbeml - %(message)s')
log.getLogger('matplotlib.font_manager').disabled = True
logging = log.getLogger('Rotating Log')
formatter = log.Formatter(f'%(asctime)s - sbeml -  %(message)s')
log.Formatter.converter = custom_time
handler = lh.TimedRotatingFileHandler(config["settings"]["log_path"] + '/' + 'healthcheck', 'midnight', 1, False)
handler.suffix = "%Y-%m-%d %H:%M:%S"
handler.setFormatter(formatter)
logging.addHandler(handler)

client = mqtt.Client()


def is_connected(hostname="www.google.com"):
    try:
        # see if we can resolve the host name -- tells us if there is
        # a DNS listening
        host = socket.gethostbyname(hostname)
        # connect to the host -- tells us if the host is actually
        # reachable
        s = socket.create_connection((host, 80), 2)
        s.close()
        return True
    except:
        return False

device_serialId = config["settings"]["device_id"]


def mosquitto():
    try:
        client.on_connect = on_connect
        client.on_message = on_message
        client.on_publish = on_publish
        client.on_disconnect = on_disconnect
        client.username_pw_set(username=config["settings"]["username"],
                               password=config["settings"]["password"])
        client.connect(config["settings"]["host"], config["settings"]["port"])
        try:
            t1 = threading.Thread(target=ping)
            t1.start()
            client.loop_forever()
        except KeyboardInterrupt:
            global thread_stop
            thread_stop = not thread_stop
            #thread.stop()
            sys.exit(0)
    except KeyboardInterrupt:
        sys.exit(0)
        
    except Exception as e:
        logging.debug("Error - Mqtt mosquitto  : {}".format(e), 1)
        time.sleep(5)
        # mosquitto()
        

def on_connect(client, userdata, flags, rc):
    client.subscribe(config["settings"]["topic"])
    logging.debug(
        "MQTT is connected for the topic {} with the result code of {} ".format(config["settings"]["topic"], rc))


def on_disconnect(client, userdata, rc):
    if rc != 0:
        logging.info("Unexpected MQTT disconnection. Will auto-reconnect")

def on_publish(client, userdata, msg):
    logging.info("Message Published...")

def service_request(msg, service_file):
    os.system("sudo systemctl {} {}".format(msg, service_file))
    logging.info("Executed this message({}) in this service file ({})".format(msg, service_file))


def handle_get_config(subtask, client, msg):
    if subtask == 'view':
        try:
            with open(os.path.join(root_path, 'config/config.yaml'), 'r') as f:
                config_content = f.read()
            response = {'r_action': 'r_get_config', 'r_subtask': 'view', 'content': config_content}
            client.publish(msg.topic, json.dumps(response))
            logging.info('Sent config.yaml content')
        except Exception as e:
            logging.error(f'Error reading config.yaml: {e}')


def handle_ssh(subtask):
    if subtask == 'restart':
        service_request('restart', 'reverse_ssh.service')
        logging.info('SSH tunneling service restarted')


def handle_update_config(subtask, value, client, msg):
    try:
        config_path = os.path.join(root_path, 'config/config.yaml')
        with open(config_path, 'r') as f:
            config_data = yaml.safe_load(f)
        config_data[subtask] = value
        with open(config_path, 'w') as f:
            yaml.safe_dump(config_data, f)
        response = {'r_action': 'update_config', 'r_subtask': subtask, 'r_status': 'updated', 'r_value': value}
        client.publish(msg.topic, json.dumps(response))
        logging.info(f'Updated config.yaml: {subtask} set to {value}')
    except Exception as e:
        logging.error(f'Error updating config.yaml: {e}')


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload)
        data_keys = data.keys()
        # New action/subtask-based logic
        if 'action' in data and 'subtask' in data:
            action = data['action']
            subtask = data['subtask']
            if action == 'get_config':
                handle_get_config(subtask, client, msg)
            elif action == 'ssh':
                handle_ssh(subtask)
            elif action == 'update_config' and 'value' in data:
                handle_update_config(subtask, data['value'], client, msg)
            elif action == 'system' and subtask == 'resource_status':
            	handle_system_resource_status(client, msg)
            elif action == 'dataset' and subtask =='start_collection':
            	handle_dataset_start(client, msg)
            elif action == 'dataset' and subtask == 'stop_collection':
                handle_dataset_stop(client, msg)
            elif action == 'dataset' and subtask == 'status':
                handle_dataset_status(client, msg)
            return
        # ... existing code for backward compatibility ...
        if data.get('serial_id') == '*':
            client.publish(config["settings"]["topic"], json.dumps({'serial_id': device_serialId,'condo':config['settings']['condo_name']}))
            logging.debug("Topic Received  :  {}".format(msg.topic))
            logging.debug("Message Received  :  {}".format(msg.payload))
        if "device" in data_keys:
            if data['serial_id'] == device_serialId or data["device"] == 'health_checkup':
                logging.info('health checkup status')
                client.publish(config["settings"]["topic"], json.dumps({'serial_id': device_serialId,'status':"alive"}))
        if data.get('serial_id') == device_serialId:
            if 'ssh' in data_keys:
                service_request(data['ssh'], "reverse_ssh.service") 
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as e:
        logging.debug("Error - Mqtt on_message  : {}".format(e), 1)

def ping():
    global thread_stop
    while True:
        client.publish(config["settings"]["topic"], json.dumps({'serial_id': device_serialId,'condo':config['settings']['condo_name']}))
        time.sleep(60)
        if thread_stop is True:
            break
            
def handle_system_resource_status(client, msg):
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        response = {
            "r_action": "system",
            "r_subtask": "resource_status",
            "cpu_usage": f"{cpu_percent}%",
            "memory_usage": f"{memory_percent}%"
        }
        client.publish(msg.topic, json.dumps(response))
        logging.info(f"Sent system resource usage: {response}")
    except Exception as e:
        logging.error(f'Error sending system resource usage: {e}')
            

def handle_dataset_start(client, msg):
    try:
        subprocess.Popen(['python3', '/home/pi/fire/scripts/dataset_collection.py'])
        response = {
            "r_action": "dataset",
            "r_subtask": "start_collection",
            "status": "started"
        }
        client.publish(msg.topic, json.dumps(response))
        logging.info("Dataset collection script started.")
    except Exception as e:
        logging.error(f"Error starting dataset collection: {e}")

def handle_dataset_stop(client, msg):
    try:
        subprocess.call(["pkill", "-f", "dataset_collection.py"])
        response = {
            "r_action": "dataset",
            "r_subtask": "stop_collection",
            "status": "stopped"
        }
        client.publish(msg.topic, json.dumps(response))
        logging.info("Dataset collection script stopped.")
    except Exception as e:
        logging.error(f"Error stopping dataset collection: {e}")

def handle_dataset_status(client, msg):
    try:
        result = subprocess.run(["pgrep", "-f", "dataset_collection.py"], stdout=subprocess.PIPE)
        is_running = bool(result.stdout.strip())
        response = {
            "r_action": "dataset",
            "r_subtask": "status",
            "running": is_running
        }
        client.publish(msg.topic, json.dumps(response))
        logging.info(f"Dataset status sent: running = {is_running}")
    except Exception as e:
        logging.error(f"Error checking dataset status: {e}")       
def main():
    while True:
        if is_connected() is True:
            logging.debug("device id : {}".format(device_serialId))
            try:
                mosquitto()
            except KeyboardInterrupt:
                logging.info('Mqtt is Exiting')
                break
        else:
            logging.info('No internet')
            time.sleep(1)
            


# Main function
if __name__ == "__main__":
    main()
