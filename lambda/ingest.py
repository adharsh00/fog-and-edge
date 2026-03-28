"""
Lambda: ingest.py
=================
Triggered by: API Gateway  POST /sensor
Purpose     : Validates the sensor payload from the fog node
              and places it on the SQS queue for async processing.
"""

import json
import os
import boto3

sqs = boto3.client("sqs")
QUEUE_URL = os.environ["QUEUE_URL"]

REQUIRED_FIELDS = {"sensor_type", "value", "unit", "timestamp", "fog_node_id"}
VALID_SENSOR_TYPES = {"TEMPERATURE", "HUMIDITY", "AIR_QUALITY", "MOTION", "LIGHT"}


def _response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
    }


def handler(event, context):
    # ---- Parse body -------------------------------------------------------
    try:
        raw_body = event.get("body") or "{}"
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        return _response(400, {"error": "Request body must be valid JSON"})

    # ---- Validate required fields -----------------------------------------
    missing = REQUIRED_FIELDS - payload.keys()
    if missing:
        return _response(400, {"error": f"Missing required fields: {sorted(missing)}"})

    # ---- Validate sensor type ---------------------------------------------
    sensor_type = str(payload["sensor_type"]).upper()
    if sensor_type not in VALID_SENSOR_TYPES:
        return _response(400, {
            "error": f"Unknown sensor_type '{sensor_type}'. "
                     f"Valid types: {sorted(VALID_SENSOR_TYPES)}"
        })
    payload["sensor_type"] = sensor_type

    # ---- Validate value is numeric ----------------------------------------
    try:
        float(payload["value"])
    except (TypeError, ValueError):
        return _response(400, {"error": "Field 'value' must be numeric"})

    # ---- Enqueue message --------------------------------------------------
    try:
        sqs.send_message(
            QueueUrl=QUEUE_URL,
            MessageBody=json.dumps(payload),
            MessageGroupId=sensor_type,         # Only used if FIFO queue
        )
    except Exception as exc:
        print(f"[ERROR] SQS send_message failed: {exc}")
        return _response(502, {"error": "Failed to queue message. Please retry."})

    return _response(200, {
        "status":      "queued",
        "sensor_type": sensor_type,
        "timestamp":   payload["timestamp"],
    })
