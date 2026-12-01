"""Conversation model for Website and WhatsApp chat sessions."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Conversation(db.Model):
    """Customer conversation thread across website or WhatsApp."""

    __tablename__ = "conversations"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel = db.Column(db.String(32), nullable=False, index=True)
    session_identifier = db.Column(
        db.String(150), unique=True, nullable=False, index=True
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    customer = db.relationship("Customer", back_populates="conversations")
    messages = db.relationship(
        "Message",
        back_populates="conversation",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Conversation {self.channel}:{self.session_identifier}>"
