"""User account (shared foundation model; workflows are owned by Luka)."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, String
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.enums import Gender, UserRole, string_enum
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.location import FishingLocation


def normalize_email(value: str) -> str:
    """Emails are stored trimmed and lowercase, so uniqueness is case-insensitive."""
    return value.strip().lower()


class User(TimestampMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    # Only a salted hash (Werkzeug scrypt) is stored, never the password itself.
    password_hash: Mapped[str] = mapped_column(String(255))
    date_of_birth: Mapped[date] = mapped_column(Date)
    gender: Mapped[Gender] = mapped_column(string_enum(Gender, "gender"))
    country: Mapped[str] = mapped_column(String(80))
    street: Mapped[str] = mapped_column(String(120))
    street_number: Mapped[str] = mapped_column(String(20))
    role: Mapped[UserRole] = mapped_column(
        string_enum(UserRole, "user_role"),
        default=UserRole.ANGLER,
        server_default=UserRole.ANGLER.value,
        index=True,
    )
    # Reference (URL or storage path) to the profile image; files are not stored in the DB.
    profile_image_url: Mapped[str | None] = mapped_column(String(500))

    locations: Mapped[list[FishingLocation]] = relationship(back_populates="author")

    @validates("email")
    def _normalize_email(self, _key: str, value: str) -> str:
        return normalize_email(value)

    def set_password(self, password: str) -> None:
        if not password:
            raise ValueError("Password must not be empty.")
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return bool(self.password_hash) and check_password_hash(self.password_hash, password)

    def has_role(self, *roles: UserRole) -> bool:
        return self.role in roles

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def __repr__(self) -> str:  # never include the password hash
        return f"<User id={self.id} email={self.email!r} role={self.role}>"
