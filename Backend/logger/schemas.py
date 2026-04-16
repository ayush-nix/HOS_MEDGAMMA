from pydantic import BaseModel
from typing import Any, Optional

class LogCreate(BaseModel):
    user_id: str
    service_name: str
    request: Any
    response: Any
    execution_time: Optional[float] = None
