from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime

class AuditLogResponse(BaseModel):
    id: str
    action: str
    performed_at: datetime
    user_name: str
    user_id: str
    diff: Optional[dict] = None

    class Config:
        from_attributes = True
