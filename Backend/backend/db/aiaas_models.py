"""SQLAlchemy models for the AIaaS (AI as a Service) feature."""
from sqlalchemy import Column, String, Integer, DateTime, Text, JSON, Boolean, func
from db.session import Base


class AIaaSRequest(Base):
    """Tracks AIaaS service requests from EKAM users for external portals."""
    __tablename__ = "aiaas_requests"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    requester_user_id = Column(String, nullable=False, index=True)
    website_name = Column(String, nullable=False)
    purpose = Column(Text, nullable=True)
    requested_features = Column(JSON, nullable=True)  # ["chatbot"], ["analysis"], or ["chatbot","analysis"]
    status = Column(String, nullable=False, default="pending", index=True)  # pending / approved / rejected / revoked
    approved_features = Column(JSON, nullable=True)  # ["chatbot"], ["analysis"], or ["chatbot","analysis"]
    admin_notes = Column(Text, nullable=True)
    widget_token = Column(String, nullable=True, unique=True, index=True)  # UUID for widget auth
    milbot_domain_name = Column(String, nullable=True)
    conversation = Column(JSON, nullable=True)  # list of {sender, message, timestamp} dicts
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AIaaSReport(Base):
    """Tracks analysis reports uploaded and generated for AIaaS users."""
    __tablename__ = "aiaas_reports"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String, nullable=False, index=True)
    original_filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # csv / json / parquet / excel
    status = Column(String, nullable=False, default="processing", index=True)  # processing / completed / failed
    report_path = Column(String, nullable=True)
    dataset_id = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
