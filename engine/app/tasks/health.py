"""Test task used to verify that a Celery worker is consuming the queue."""

import socket
from datetime import datetime, timezone

from celery import shared_task


@shared_task(name="health.ping")
def ping() -> dict:
    return {
        "result": "pong",
        "worker": socket.gethostname(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
