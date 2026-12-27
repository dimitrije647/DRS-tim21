"""Public location comments and author-only mutations."""

from contextlib import contextmanager

from flask import current_app
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.interactions import Comment
from app.models.location import FishingLocation
from app.schemas.comment import serialize_comment, validate_comment
from app.tasks.comments import publish_comment
from app.utils.auth import ensure_owner, get_or_404
from app.utils.errors import NotFoundError
from app.utils.pagination import paginate


def list_comments(location_id: int) -> tuple[list[Comment], dict[str, int]]:
    get_or_404(FishingLocation, location_id)
    return paginate(
        select(Comment)
        .options(joinedload(Comment.user))
        .where(Comment.location_id == location_id)
        .order_by(Comment.created_at.desc(), Comment.id.desc())
    )


@contextmanager
def _write_transaction():
    # Authentication may already have started the request's transaction.
    try:
        yield
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def _save(comment: Comment) -> dict:
    db.session.add(comment)
    db.session.flush()
    return serialize_comment(comment)


def create_comment(location_id: int, user_id: int, data: dict) -> dict:
    with _write_transaction():
        location = get_or_404(FishingLocation, location_id)
        comment = Comment(location_id=location_id, user_id=user_id, **validate_comment(data))
        saved = _save(comment)
        event = {
            "comment_id": comment.id,
            "location_id": location.id,
            "author_id": location.author_id,
            "location_name": location.name,
            "commenter_id": user_id,
            "commenter_name": comment.user.full_name,
            "title": comment.title,
            "content": comment.content,
        }

    # The comment is durable now. A broker failure must not invite a duplicate POST.
    try:
        publish_comment(event)
    except Exception as exc:
        current_app.logger.error(
            "Comment %s notification dispatch failed (%s)", saved["id"], type(exc).__name__,
        )
    return saved


def _locked_owned_comment(comment_id: int) -> Comment:
    # Refresh even a cached instance with the row PostgreSQL returns after waiting.
    comment = db.session.get(Comment, comment_id, with_for_update=True, populate_existing=True)
    if comment is None:
        raise NotFoundError()
    ensure_owner(comment.user_id)
    return comment


def update_comment(comment_id: int, data: dict) -> dict:
    with _write_transaction():
        comment = _locked_owned_comment(comment_id)
        for field, value in validate_comment(data, partial=True).items():
            setattr(comment, field, value)
        return _save(comment)


def delete_comment(comment_id: int) -> None:
    with _write_transaction():
        db.session.delete(_locked_owned_comment(comment_id))
