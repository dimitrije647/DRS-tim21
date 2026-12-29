"""Post-commit comment events and worker mail, using only test transports."""

import json
import os
import smtplib
import subprocess
import sys
import time
from unittest.mock import Mock
from uuid import uuid4

import pytest
from celery.exceptions import Retry
from sqlalchemy import event, select

from app.extensions import db, redis_client
from app.models.interactions import Comment
from app.services import email_service
from app.tasks import comments
from tests.conftest import UNREACHABLE_REDIS_URL, requires_postgres, requires_redis

pytestmark = requires_postgres
BODY = {"title": "  First\nBcc: ignored  ", "content": "  Fish 🐟\n  <b>today</b>  "}


@pytest.fixture
def url(location):
    return f"/api/locations/{location.id}/comments"


@pytest.fixture
def headers(angler_user, auth_headers):
    return auth_headers(angler_user)


@pytest.fixture
def task(app):
    return app.extensions["celery"].tasks["comments.notify_author"]


@pytest.fixture
def publish(task, monkeypatch):
    mock = Mock()
    monkeypatch.setattr(task, "apply_async", mock)
    return mock


@pytest.fixture
def snapshot(client, url, headers, publish):
    assert client.post(url, headers=headers, json=BODY).status_code == 201
    publish.assert_called_once()
    return publish.call_args.kwargs["kwargs"]["event"]


@pytest.mark.parametrize("role", ["angler_user", "author_user", "admin_user"])
def test_publish_once_after_commit(client, url, location, author_user, request, role,
                                   auth_headers, publish):
    user = request.getfixturevalue(role)
    visible = []

    def check_commit(**options):
        with db.engine.connect() as other:
            visible.append(other.scalar(select(Comment.id)))

    publish.side_effect = check_commit
    body = {**BODY, "author_id": 999, "email": "spoof@example.invalid", "user_id": 999}
    response = client.post(url, headers=auth_headers(user), json=body)
    assert response.status_code == 201
    saved = response.json["data"]
    assert visible == [saved["id"]]
    publish.assert_called_once()
    options = publish.call_args.kwargs
    assert options["retry"] is False and options["kwargsrepr"] == "<redacted>"
    assert options["kwargs"]["event"] == {
        "comment_id": saved["id"], "location_id": location.id, "location_name": location.name,
        "author_id": author_user.id, "commenter_id": user.id, "commenter_name": user.full_name,
        "title": BODY["title"].strip(), "content": BODY["content"].strip(),
    }
    for address in (user.email, author_user.email, body["email"]):
        assert address not in json.dumps(options["kwargs"])
        assert address not in response.text


def test_no_dispatch_on_rejection_or_failed_commit(client, url, headers, publish):
    assert client.post(url, headers=headers, json={}).status_code == 400
    assert client.post(url, json=BODY).status_code == 401
    assert client.post(url, headers={"Authorization": "Bearer bad"}, json=BODY).status_code == 401
    assert client.post("/api/locations/999/comments", headers=headers, json=BODY).status_code == 404

    def fail(session):
        raise RuntimeError("Commit failed")

    session = db.session()
    event.listen(session, "before_commit", fail)
    try:
        assert client.post(url, headers=headers, json=BODY).status_code == 500
    finally:
        event.remove(session, "before_commit", fail)
    publish.assert_not_called()
    assert client.get(url).json["data"] == []


def test_broker_error_after_commit(client, url, headers, publish, caplog):
    publish.side_effect = ConnectionError("secret-broker-details")
    response = client.post(url, headers=headers, json=BODY)
    assert response.status_code == 201
    db.session.remove()
    assert client.get(url).json["data"] == [response.json["data"]]
    assert "notification dispatch failed" in caplog.text
    assert "secret-broker-details" not in caplog.text


def test_unreachable_broker_is_bounded(app, client, url, headers, caplog):
    celery = app.extensions["celery"]
    celery.conf.update(task_always_eager=False, broker_url=UNREACHABLE_REDIS_URL)
    start = time.monotonic()
    response = client.post(url, headers=headers, json=BODY)
    assert time.monotonic() - start < 10
    assert response.status_code == 201
    assert "notification dispatch failed" in caplog.text
    assert client.get(url).json["data"] == [response.json["data"]]


@pytest.mark.parametrize("change", ["edit", "delete", "location", "recipient"])
def test_original_event_and_recipient(client, snapshot, headers, publish, task, location,
                                      author_user, angler_user, monkeypatch, change):
    path = f"/api/comments/{snapshot['comment_id']}"
    if change == "edit":
        assert client.patch(path, headers=headers, json={"content": "Edited"}).status_code == 200
        location.name = "Renamed"
        angler_user.first_name = "Changed"
    elif change == "delete":
        assert client.delete(path, headers=headers).status_code == 204
    else:
        db.session.delete(location)
        db.session.commit()
    if change == "recipient":
        db.session.delete(author_user)
    else:
        author_user.email = "updated@example.invalid"
    db.session.commit()
    publish.assert_called_once()

    sent = Mock()
    monkeypatch.setattr(comments, "send_text", sent)
    task.apply(kwargs={"event": snapshot}, throw=True)
    if change == "recipient":
        sent.assert_not_called()
    else:
        sent.assert_called_once_with(
            "updated@example.invalid", "New comment on your fishing location",
            f"{snapshot['commenter_name']} commented on {snapshot['location_name']}.\n\n"
            "First\nBcc: ignored\n\nFish 🐟\n  <b>today</b>",
        )


@pytest.fixture
def smtp(app, monkeypatch):
    app.config.update(MAIL_BACKEND="smtp", MAIL_SERVER="smtp.invalid", MAIL_PORT=587,
                      MAIL_USERNAME="", MAIL_PASSWORD="", MAIL_DEFAULT_SENDER="test@example.invalid")
    server = Mock(spec=smtplib.SMTP)
    server.send_message.return_value = {}
    server.docmd.return_value = (221, b"Bye")
    monkeypatch.setattr(smtplib, "SMTP", Mock(return_value=server))
    return server


def test_eager_delivery_and_session_cleanup(client, url, headers, smtp, author_user):
    address = author_user.email
    transactions = []

    def record(message, **kwargs):
        transactions.append(db.session().in_transaction())
        return {}

    smtp.send_message.side_effect = record
    response = client.post(url, headers=headers, json=BODY)
    assert response.status_code == 201
    smtplib.SMTP.assert_called_once_with("smtp.invalid", 587, timeout=5)
    smtp.starttls.assert_called_once()
    smtp.login.assert_not_called()
    smtp.send_message.assert_called_once()
    smtp.docmd.assert_called_once_with("QUIT")
    smtp.close.assert_called_once()
    assert transactions == [False]
    message = smtp.send_message.call_args.args[0]
    assert message["To"] == address
    assert smtp.send_message.call_args.kwargs["to_addrs"] == [address]
    assert message["Subject"] == "New comment on your fishing location"
    assert "Bcc" not in message and message.get_content_type() == "text/plain"
    assert BODY["title"].strip() in message.get_content()
    assert BODY["content"].strip() in message.get_content()


@pytest.mark.parametrize("shutdown", ["normal", "quit-reply", "disconnect", "close"])
def test_accepted_mail_is_not_retried(app, snapshot, task, smtp, shutdown, caplog, author_user):
    app.config.update(MAIL_USERNAME="private-user", MAIL_PASSWORD=" private-password ")
    address = author_user.email
    if shutdown == "quit-reply":
        smtp.docmd.return_value = (451, b"private-reply")
    elif shutdown == "disconnect":
        smtp.docmd.side_effect = smtplib.SMTPServerDisconnected("private-reply")
    elif shutdown == "close":
        smtp.close.side_effect = OSError("private-reply")

    assert task.apply(kwargs={"event": snapshot}, throw=True).successful()
    assert [call[0] for call in smtp.method_calls] == [
        "starttls", "login", "send_message", "docmd", "close",
    ]
    smtp.login.assert_called_once_with("private-user", " private-password ")
    smtp.docmd.assert_called_once_with("QUIT")
    for secret in (address, "private-user", "private-password", "private-reply", "<b>today</b>"):
        assert secret not in caplog.text


@pytest.mark.parametrize("field", ["MAIL_USERNAME", "MAIL_PASSWORD"])
def test_incomplete_credentials_fail_before_connect(app, snapshot, task, smtp, field, caplog):
    app.config[field] = "private-value"
    with pytest.raises(email_service.PermanentMailError) as error:
        task.apply(kwargs={"event": snapshot}, throw=True)
    smtplib.SMTP.assert_not_called()
    assert "private-value" not in str(error.value) + caplog.text


def test_console_ignores_smtp_credentials(app, smtp):
    app.config.update(MAIL_BACKEND="console", MAIL_USERNAME="unused")
    with app.app_context():
        email_service.send_text("test@example.invalid", "Subject", "Body")
    smtplib.SMTP.assert_not_called()


@pytest.mark.parametrize(("code", "outcome"), [
    (450, Retry), (550, email_service.PermanentMailError),
])
def test_refusal_map_survives_close_failure(snapshot, task, smtp, author_user, code, outcome):
    smtp.send_message.return_value = {author_user.email: (code, b"private")}
    smtp.close.side_effect = TimeoutError("private")
    with pytest.raises(outcome) as error:
        task.apply(kwargs={"event": snapshot}, throw=True)
    failure = error.value.exc if code == 450 else error.value
    assert str(failure) == f"SMTP status {code}"
    smtp.docmd.assert_not_called()
    smtp.close.assert_called_once()


@pytest.mark.parametrize("failure", [
    TimeoutError("private"), smtplib.SMTPServerDisconnected("private"),
    smtplib.SMTPDataError(451, b"private"),
    smtplib.SMTPRecipientsRefused({"private": (450, b"private")}),
])
def test_bounded_retries(snapshot, task, smtp, failure):
    smtp.send_message.side_effect = failure
    assert task.max_retries == 3
    with pytest.raises(Retry) as retry:
        task.apply(kwargs={"event": snapshot}, throw=True)
    assert 0 <= retry.value.when <= 1
    assert retry.value.sig.options["kwargsrepr"] == "<redacted>"
    with pytest.raises(email_service.TemporaryMailError) as exhausted:
        task.apply(kwargs={"event": snapshot}, retries=3, throw=True)
    assert "private" not in str(exhausted.value)
    assert smtp.close.call_count == 2


def test_constructor_timeout_requests_retry(snapshot, task, smtp, caplog):
    smtplib.SMTP.side_effect = TimeoutError("private-timeout")
    with pytest.raises(Retry) as retry:
        task.apply(kwargs={"event": snapshot}, throw=True)
    assert isinstance(retry.value.exc, email_service.TemporaryMailError)
    assert 0 <= retry.value.when <= 1
    assert retry.value.sig.options["kwargsrepr"] == "<redacted>"
    assert "private-timeout" not in str(retry.value) + str(retry.value.exc) + caplog.text
    smtplib.SMTP.assert_called_once_with("smtp.invalid", 587, timeout=5)
    assert smtp.method_calls == []


def test_authentication_failure_no_retry(app, snapshot, task, smtp, caplog):
    app.config.update(MAIL_USERNAME="mock-user", MAIL_PASSWORD="mock-password")
    smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private")
    smtp.close.side_effect = TimeoutError("private")
    with pytest.raises(email_service.PermanentMailError) as error:
        task.apply(kwargs={"event": snapshot}, throw=True)
    assert str(error.value) == "SMTP status 535"
    assert [call[0] for call in smtp.method_calls] == ["starttls", "login", "close"]
    smtp.login.assert_called_once_with("mock-user", "mock-password")
    for secret in ("mock-user", "mock-password", "private"):
        assert secret not in str(error.value) + caplog.text


def test_permanent_failure_no_retry(snapshot, task, smtp):
    smtp.send_message.side_effect = smtplib.SMTPRecipientsRefused({"private": (550, b"private")})
    smtp.close.side_effect = TimeoutError("private")
    with pytest.raises(email_service.PermanentMailError) as error:
        task.apply(kwargs={"event": snapshot}, throw=True)
    assert "private" not in str(error.value)
    smtp.send_message.assert_called_once()
    smtp.close.assert_called_once()


@requires_redis
def test_separate_worker(app, client, url, headers, tmp_path):
    """Use the real entry point with a private Redis namespace and no SMTP."""
    prefix = f"test-comments-{uuid4().hex}:"
    broker = os.environ["TEST_REDIS_URL"]
    celery = app.extensions["celery"]
    celery.conf.update(
        broker_url=broker, task_always_eager=False,
        broker_transport_options={"global_keyprefix": prefix},
    )
    env = dict(os.environ, APP_ENV="testing", MAIL_BACKEND="console", LOG_LEVEL="INFO",
               CELERY_BROKER_URL=broker, TEST_PREFIX=prefix)
    script = """
import os
from run import celery_app
celery_app.conf.update(task_always_eager=False,
                       broker_transport_options={"global_keyprefix": os.environ["TEST_PREFIX"]})
celery_app.worker_main(["worker", "--pool=solo", "--concurrency=1", "--loglevel=INFO",
                        "--without-gossip", "--without-mingle", "--without-heartbeat"])
"""
    log = tmp_path / "worker.log"
    try:
        with log.open("wb") as output:
            worker = subprocess.Popen([sys.executable, "-c", script], env=env,
                                      stdout=output, stderr=subprocess.STDOUT)
            try:
                response = client.post(url, headers=headers, json=BODY)
                assert response.status_code == 201
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and worker.poll() is None:
                    lines = log.read_text(errors="replace")
                    if "Console mail prepared" in lines and "succeeded" in lines:
                        assert "comments.notify_author[" in lines
                        assert "Bcc: ignored" not in lines and "<b>today</b>" not in lines
                        break
                    time.sleep(0.1)
                else:
                    pytest.fail("Isolated worker did not process the console notification")
            finally:
                if worker.poll() is None:
                    worker.terminate()
                    try:
                        worker.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        worker.kill()
                        worker.wait(timeout=5)
    finally:
        redis = redis_client.client
        for key in redis.scan_iter(match=prefix + "*"):
            redis.delete(key)
