"""
Smart Irrigation Management - Fog Node Simulator
=================================================
Simulates a fog node that collects data from 5 irrigation sensors
and dispatches payloads to the AWS API Gateway backend.

Sensors:
  - TEMPERATURE  (Â°C)         - every 5s
  - HUMIDITY     (%)          - every 5s
  - AIR_QUALITY  (AQI)        - every 10s
  - MOTION       (0/1)        - every 3s
  - LIGHT        (Lux)        - every 5s

Usage:
  python fog_node_simulator.py --endpoint https://<api-id>.execute-api.eu-west-1.amazonaws.com/prod
  python fog_node_simulator.py --endpoint <url> --duration 300 --sensors TEMPERATURE HUMIDITY
"""

import time
import random
import json
import threading
import argparse
from datetime import datetime, timezone

import requests

# ---------------------------------------------------------------------------
# Fog node identity
# ---------------------------------------------------------------------------
FOG_NODE_ID = "fog-node-irrigation-1"
LOCATION    = "field-zone-1"

# ---------------------------------------------------------------------------
# Sensor configuration  (min, max, unit, dispatch frequency in seconds)
# ---------------------------------------------------------------------------
SENSOR_CONFIG = {
    "TEMPERATURE": {
        "min": 15.0, "max": 45.0, "unit": "Celsius",
        "frequency_seconds": 5,
        "description": "Soil/Air Temperature Sensor"
    },
    "HUMIDITY": {
        "min": 20.0, "max": 95.0, "unit": "Percent",
        "frequency_seconds": 5,
        "description": "Relative Humidity Sensor"
    },
    "AIR_QUALITY": {
        "min": 0.0, "max": 500.0, "unit": "AQI",
        "frequency_seconds": 10,
        "description": "Air Quality Index Sensor"
    },
    "MOTION": {
        "min": 0, "max": 1, "unit": "Boolean",
        "frequency_seconds": 3,
        "description": "Passive Infrared Motion Sensor"
    },
    "LIGHT": {
        "min": 0.0, "max": 100000.0, "unit": "Lux",
        "frequency_seconds": 5,
        "description": "Ambient Light Intensity Sensor"
    },
}

# ---------------------------------------------------------------------------
# Realistic mock value generation
# ---------------------------------------------------------------------------
def generate_value(sensor_type: str, config: dict):
    if sensor_type == "TEMPERATURE":
        raw = random.gauss(28.0, 4.0)
    elif sensor_type == "HUMIDITY":
        raw = random.gauss(60.0, 12.0)
    elif sensor_type == "AIR_QUALITY":
        raw = random.gauss(80.0, 40.0)
    elif sensor_type == "MOTION":
        return random.choice([0, 1])
    elif sensor_type == "LIGHT":
        hour = datetime.now().hour
        # Simulate day/night cycle
        if 6 <= hour <= 18:
            raw = random.gauss(55000.0, 15000.0)
        else:
            raw = random.gauss(50.0, 30.0)
    else:
        raw = random.uniform(config["min"], config["max"])

    return round(min(config["max"], max(config["min"], raw)), 2)


# ---------------------------------------------------------------------------
# Sensor thread: generates & dispatches readings at configured frequency
# ---------------------------------------------------------------------------
def run_sensor(sensor_type: str, config: dict, endpoint: str, stop_event: threading.Event):
    print(f"[FOG NODE] Sensor started : {sensor_type:12s}  (every {config['frequency_seconds']}s)")

    while not stop_event.is_set():
        value     = generate_value(sensor_type, config)
        timestamp = datetime.now(timezone.utc).isoformat()

        payload = {
            "sensor_type": sensor_type,
            "value":       value,
            "unit":        config["unit"],
            "timestamp":   timestamp,
            "fog_node_id": FOG_NODE_ID,
            "location":    LOCATION,
            "description": config["description"],
        }

        try:
            resp = requests.post(
                f"{endpoint.rstrip('/')}/sensor",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            status = "OK" if resp.status_code == 200 else f"ERR {resp.status_code}"
            print(f"  [{timestamp[:19]}] {sensor_type:12s}: {str(value):>10}  {config['unit']:8s}  -> {status}")
        except requests.exceptions.RequestException as exc:
            print(f"  [{timestamp[:19]}] {sensor_type:12s}: CONNECTION ERROR - {exc}")

        stop_event.wait(config["frequency_seconds"])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Smart Irrigation Fog Node Simulator")
    parser.add_argument(
        "--endpoint",
        default="https://2f4llkh7jf.execute-api.eu-west-1.amazonaws.com/prod",
        help="API Gateway base URL (e.g. https://<id>.execute-api.eu-west-1.amazonaws.com/prod)",
    )
    parser.add_argument(
        "--duration",
        type=int, default=0,
        help="Total run duration in seconds (0 = run until Ctrl+C)",
    )
    parser.add_argument(
        "--sensors",
        nargs="+",
        default=list(SENSOR_CONFIG.keys()),
        choices=list(SENSOR_CONFIG.keys()),
        help="Sensor types to simulate (default: all)",
    )
    args = parser.parse_args()

    if "REPLACE_WITH" in args.endpoint:
        print("[ERROR] Please provide --endpoint <API_GATEWAY_URL> or run deploy.ps1 first.")
        return

    print("=" * 65)
    print("   Smart Irrigation Management - Fog Node Simulator")
    print("=" * 65)
    print(f"   Fog Node ID  : {FOG_NODE_ID}")
    print(f"   Location     : {LOCATION}")
    print(f"   API Endpoint : {args.endpoint}")
    print(f"   Sensors      : {', '.join(args.sensors)}")
    print(f"   Duration     : {'forever' if args.duration == 0 else str(args.duration) + 's'}")
    print("=" * 65)

    stop_event = threading.Event()
    threads = []

    for sensor_type in args.sensors:
        t = threading.Thread(
            target=run_sensor,
            args=(sensor_type, SENSOR_CONFIG[sensor_type], args.endpoint, stop_event),
            daemon=True,
            name=f"sensor-{sensor_type}",
        )
        threads.append(t)
        t.start()

    try:
        if args.duration > 0:
            time.sleep(args.duration)
            stop_event.set()
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n[FOG NODE] Ctrl+C received â€” shutting down fog node simulator...")
        stop_event.set()

    for t in threads:
        t.join(timeout=5)

    print("[FOG NODE] Simulation stopped.")


if __name__ == "__main__":
    main()

