"""
Lambda: processor.py
====================
Triggered by: SQS queue (batch size 10, auto-scales with load)
Purpose     : Processes sensor reading messages and persists each
              reading to DynamoDB.  Uses partial batch failure
              reporting so failed records are retried individually.
"""

import json
import os
import time
from decimal import Decimal

import boto3

dynamodb  = boto3.resource("dynamodb")
TABLE_NAME = os.environ["TABLE_NAME"]
table     = dynamodb.Table(TABLE_NAME)

TTL_DAYS  = 7   # Keep readings for 7 days


def _to_decimal(value) -> Decimal:
    """Convert a numeric value to Decimal for DynamoDB storage."""
    return Decimal(str(value))


def _process_record(record: dict) -> None:
    """Parse one SQS record and write it to DynamoDB."""
    body        = json.loads(record["body"])
    sensor_type = body["sensor_type"]
    timestamp   = body["timestamp"]
    ttl_value   = int(time.time()) + TTL_DAYS * 86400

    table.put_item(Item={
        "sensor_type": sensor_type,
        "timestamp":   timestamp,
        "value":       _to_decimal(body["value"]),
        "unit":        body.get("unit", ""),
        "fog_node_id": body.get("fog_node_id", "unknown"),
        "location":    body.get("location", "unknown"),
        "description": body.get("description", ""),
        "ttl":         ttl_value,
    })


def handler(event, context):
    """
    Process SQS messages.  Returns batch item failures so that only
    failed records are retried (requires FunctionResponseTypes:
    ReportBatchItemFailures in the SAM template event source).
    """
    batch_item_failures = []

    for record in event.get("Records", []):
        message_id = record["messageId"]
        try:
            _process_record(record)
            print(f"[OK]  Stored message {message_id}")
        except Exception as exc:
            print(f"[ERR] Failed to store message {message_id}: {exc}")
            batch_item_failures.append({"itemIdentifier": message_id})

    return {"batchItemFailures": batch_item_failures}
