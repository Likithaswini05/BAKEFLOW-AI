"""Message model storing chat turns inside a conversation."""

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class Message(db.Model):
    """Individual message in a customer or assistant conversation."""

    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender = db.Column(db.String(32), nullable=False, index=True)
    message_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    conversation = db.relationship("Conversation", back_populates="messages")

    def __repr__(self) -> str:
        return f"<Message {self.sender} conv={self.conversation_id}>"
