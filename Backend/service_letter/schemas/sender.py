"""Sender information schemas for service_letter service."""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
import pytz
import uuid

ist_tz = pytz.timezone('Asia/Kolkata')

def get_ist_now():
    """Get current time in IST as naive datetime"""
    return datetime.now(ist_tz).replace(tzinfo=None)


class SenderInfo(BaseModel):
    """Schema for sender information."""
    sender_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str  # User ID to associate sender info with a specific user
    name: str
    rank: str
    appointment: str
    phone_number: str
    fax_number: str
    email: str
    address: List[str]  # Address split into lines (typically 2 lines)
    created_at: datetime = Field(default_factory=get_ist_now)
    updated_at: datetime = Field(default_factory=get_ist_now)

