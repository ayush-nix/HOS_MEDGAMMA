from pydantic import BaseModel, Field
from typing import List, Optional
from schemas.file import File


class Category(BaseModel):
    name: str = Field(min_length=1)


class Domain(BaseModel):
    name: str = Field(min_length=1)
    description: Optional[str] = None
    category: Category
    files: List[File] = []
    is_published: bool = False
    is_publishing: bool = False  # Lock flag - true while publish is in progress
    publish_job_id: Optional[str] = None
    publish_status: Optional[str] = None      # queued | running | succeeded | failed
    publish_error: Optional[str] = None
    summary: Optional[str] = None
    suggested_questions: List[str] = []
    custom_prompt: Optional[str] = None
    welcome_prompt: Optional[str] = None
    subadmins: List[str] = [] 
    is_private: bool = False
    whitelisted_users: List[str] = []


