"""
Database models - SQLAlchemy ORM
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, ForeignKey, Enum
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime
import enum


class Base(DeclarativeBase):
    pass


class UserPlan(str, enum.Enum):
    FREE = "free"
    PRO = "pro"
    UNLIMITED = "unlimited"


class QueueStatus(str, enum.Enum):
    PENDING = "pending"
    UPLOADING = "uploading"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class User(Base):
    """User Telegram yang pakai bot"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False)
    username = Column(String(100), nullable=True)
    full_name = Column(String(200), nullable=True)
    plan = Column(String(20), default=UserPlan.FREE)
    plan_expires_at = Column(DateTime, nullable=True)
    is_admin = Column(Boolean, default=False)
    is_banned = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)

    # Relasi
    ig_accounts = relationship("IGAccount", back_populates="user", cascade="all, delete-orphan")
    queue_items = relationship("QueueItem", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User {self.telegram_id} | {self.plan}>"


class IGAccount(Base):
    """Akun Instagram milik user"""
    __tablename__ = "ig_accounts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    username = Column(String(100), nullable=False)
    session_data = Column(Text, nullable=True)   # JSON session instagrapi
    proxy = Column(String(200), nullable=True)   # optional proxy
    is_active = Column(Boolean, default=True)
    last_upload_at = Column(DateTime, nullable=True)
    daily_upload_count = Column(Integer, default=0)
    daily_count_reset_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    # Relasi
    user = relationship("User", back_populates="ig_accounts")
    queue_items = relationship("QueueItem", back_populates="ig_account")

    def __repr__(self):
        return f"<IGAccount @{self.username}>"


class QueueItem(Base):
    """Antrian upload konten"""
    __tablename__ = "queue_items"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    ig_account_id = Column(Integer, ForeignKey("ig_accounts.id"), nullable=False)

    # Konten
    video_path = Column(String(500), nullable=False)
    caption = Column(Text, nullable=True)
    hashtags = Column(Text, nullable=True)      # simpan sebagai string dipisah spasi

    # Jadwal
    scheduled_at = Column(DateTime, nullable=False)
    status = Column(String(20), default=QueueStatus.PENDING)

    # Hasil
    ig_media_id = Column(String(200), nullable=True)   # ID post setelah upload
    error_message = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.now)
    retry_count = Column(Integer, default=0)

    # Relasi
    user = relationship("User", back_populates="queue_items")
    ig_account = relationship("IGAccount", back_populates="queue_items")

    @property
    def full_caption(self):
        """Gabungkan caption + hashtag"""
        parts = []
        if self.caption:
            parts.append(self.caption)
        if self.hashtags:
            parts.append(self.hashtags)
        return "\n\n".join(parts)

    def __repr__(self):
        return f"<QueueItem #{self.id} | {self.status} | {self.scheduled_at}>"


class UploadLog(Base):
    """Log semua aktivitas upload"""
    __tablename__ = "upload_logs"

    id = Column(Integer, primary_key=True)
    queue_item_id = Column(Integer, ForeignKey("queue_items.id"), nullable=False)
    ig_username = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False)
    message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)