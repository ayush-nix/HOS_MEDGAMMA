from sqlalchemy import Column, String, Boolean, Integer, DateTime, func, Text, ForeignKey, JSON
from db.session import Base

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True)  # User-provided ID as string
    password = Column(Text, nullable=False)  # Store SHA256 hash (64 chars) from frontend
    role = Column(String, nullable=False, default="user")
    is_active = Column(Boolean, default=True)
    
    # Session management fields
    current_session_id = Column(String, unique=True, nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    last_logout_at = Column(DateTime(timezone=True), nullable=True)
    last_activity_at = Column(DateTime(timezone=True), nullable=True)
    
    # Login security fields
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    saml_response = Column(Text, nullable=True)  # Store SAML response for IAM
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def is_admin(self):
        return self.role == "admin"

class LoginEvent(Base):
    __tablename__ = "login_events"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)    


class UserSessionHistory(Base):
    __tablename__ = "user_session_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String, index=True, nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    login_time = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    logout_time = Column(DateTime(timezone=True), nullable=True)


class SystemSettings(Base):
    __tablename__ = "system_settings"

    key = Column(String, primary_key=True, index=True)
    value = Column(Text, nullable=False, default="false")
    message = Column(Text, nullable=True)
    updated_by = Column(String, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=True)


class Feedback(Base):
    __tablename__ = "feedback"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, index=True)
    service_name = Column(String, index=True)
    message = Column(Text)
    status = Column(String, default="Received", nullable=False)  # Received, In Progress, Resolved
    conversation = Column(JSON, nullable=True)  # Array of messages: [{"sender": "user"|"admin", "message": "...", "timestamp": "..."}]
    created_at = Column(DateTime(timezone=True), server_default=func.now())