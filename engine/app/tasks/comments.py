"""Notify the original location author about a committed comment."""

from celery import shared_task
from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.extensions import db
from app.models.user import User
from app.services.email_service import TemporaryMailError, send_text

TASK_NAME = "comments.notify_author"


def publish_comment(event: dict) -> None:
    celery = current_app.extensions["celery"]
    # Bound this publication only. Do not wait for Redis results or retry in HTTP.
    options = {
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
        "max_retries": 0,
    }
    with celery.connection_for_write(transport_options=options) as connection:
        connection.ensure_connection(max_retries=0, timeout=2)
        celery.tasks[TASK_NAME].apply_async(
            kwargs={"event": event}, kwargsrepr="<redacted>", connection=connection, retry=False,
        )


@shared_task(
    name=TASK_NAME, ignore_result=True, soft_time_limit=25, time_limit=30,
    autoretry_for=(TemporaryMailError,), retry_backoff=True, retry_jitter=True, max_retries=3,
    retry_kwargs={"kwargsrepr": "<redacted>"},
)
def notify_author(event: dict) -> None:
    try:
        recipient = db.session.scalar(select(User.email).where(User.id == event["author_id"]))
    except OperationalError:
        raise TemporaryMailError("Recipient lookup unavailable") from None
    finally:
        # Release the database connection before waiting on the mail server.
        db.session.remove()
    if recipient is None:
        current_app.logger.info("Comment %s notification skipped: author removed", event["comment_id"])
        return

    body = (
        f"{event['commenter_name']} commented on {event['location_name']}.\n\n"
        f"{event['title']}\n\n{event['content']}"
    )
    send_text(recipient, "New comment on your fishing location", body)
