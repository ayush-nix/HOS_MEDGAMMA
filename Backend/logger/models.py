from sqlalchemy import Column, Integer, String, JSON, TIMESTAMP, text, Float
from db import Base

class LogEntry(Base):
    __tablename__ = "logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, index=True)
    service_name = Column(String, index=True)
    request = Column(JSON)
    response = Column(JSON)
    execution_time = Column(Float, nullable=True) # Duration in seconds
    timestamp = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))
