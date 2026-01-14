#!/usr/bin/env python3
import time
import psutil
import subprocess
from datetime import datetime

def get_cpu_temperature():
    try:
        # Works on Raspberry Pi
        output = subprocess.check_output(['vcgencmd', 'measure_temp']).decode()
        return float(output.split('=')[1].split("'")[0])
    except:
        # Fallback for other Linux systems
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
                return int(f.read().strip()) / 1000.0
        except:
            return None

def log_system_stats(log_file="logs.txt", interval=1):
    print(f"📝 Logging system heat and CPU usage every {interval} sec to '{log_file}' (Ctrl+C to stop)\n")

    with open(log_file, "a") as f:  # 'a' to append logs instead of overwriting
        try:
            while True:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cpu_usage = psutil.cpu_percent(interval=0.5)
                cpu_temp = get_cpu_temperature()
                temp_display = f"{cpu_temp:.1f}°C" if cpu_temp is not None else "N/A"

                log_line = f"[{timestamp}] CPU Usage: {cpu_usage:.1f}% | Temp: {temp_display}\n"
                f.write(log_line)
                f.flush()

                print(log_line.strip())
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\n Logging stopped.")

if __name__ == "__main__":
    log_system_stats()
    
