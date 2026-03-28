"""
Lambda: dashboard.py
====================
Triggered by: API Gateway  GET /dashboard
              Optional query params:
                ?hours=N        (default 1, max 24)
                ?limit=N        (default 100, max 500 per sensor)
Purpose     : Queries DynamoDB for recent sensor readings and returns
              a JSON object with one array per sensor type, suitable
              for rendering charts on the front-end dashboard.
"""

import json
import os
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

dynamodb   = boto3.resource("dynamodb")
TABLE_NAME = os.environ["TABLE_NAME"]
table      = dynamodb.Table(TABLE_NAME)

SENSOR_TYPES = ["TEMPERATURE", "HUMIDITY", "AIR_QUALITY", "MOTION", "LIGHT"]


class _DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def _cors_headers() -> dict:
    return {
        "Content-Type":                "application/json",
        "Access-Control-Allow-Origin": "*",
    }


def handler(event, context):
    # ---- Query string parameters ------------------------------------------
    params  = event.get("queryStringParameters") or {}
    hours   = _clamp(int(params.get("hours",  1)),   1,  24)
    limit   = _clamp(int(params.get("limit",  100)), 1, 500)

    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "query_hours":  hours,
        "sensors":      {},
    }

    # ---- Query each sensor type -------------------------------------------
    for sensor_type in SENSOR_TYPES:
        try:
            resp  = table.query(
                KeyConditionExpression=(
                    Key("sensor_type").eq(sensor_type)
                    & Key("timestamp").gte(since)
                ),
                ScanIndexForward=True,   # Ascending chronological order
                Limit=limit,
            )
            items = resp.get("Items", [])

            readings = []
            for item in items:
                readings.append({
                    "timestamp":   item["timestamp"],
                    "value":       float(item["value"]),
                    "unit":        item.get("unit", ""),
                    "fog_node_id": item.get("fog_node_id", ""),
                    "location":    item.get("location", ""),
                })

            # Summary statistics
            values = [r["value"] for r in readings]
            result["sensors"][sensor_type] = {
                "readings":  readings,
                "count":     len(readings),
                "latest":    readings[-1]["value"] if readings else None,
                "min":       round(min(values), 2) if values else None,
                "max":       round(max(values), 2) if values else None,
                "avg":       round(sum(values) / len(values), 2) if values else None,
                "unit":      readings[0]["unit"] if readings else "",
            }

        except Exception as exc:
            print(f"[ERROR] Query failed for {sensor_type}: {exc}")
            result["sensors"][sensor_type] = {
                "readings": [], "count": 0,
                "latest": None, "min": None, "max": None, "avg": None,
                "unit": "", "error": str(exc),
            }

    return {
        "statusCode": 200,
        "headers":    _cors_headers(),
        "body":       json.dumps(result, cls=_DecimalEncoder),
    }
