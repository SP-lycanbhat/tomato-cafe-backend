from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class RevenueBase(BaseModel):
    month_year: str  # Format: "YYYY-MM"
    location_id: Optional[str] = None  # None for Global/B2B records
    b2b_amount: float = 0.0
    b2c_amount: float = 0.0
    total_amount: float = 0.0
    notes: Optional[str] = None
    report_url: Optional[str] = None

class RevenueCreate(BaseModel):
    month_year: str
    location_id: Optional[str] = None
    b2c_amount: float = 0.0
    notes: Optional[str] = None

class RevenueUpdate(BaseModel):
    b2c_amount: Optional[float] = None
    notes: Optional[str] = None

class RevenueResponse(RevenueBase):
    id: str
    created_at: datetime
    updated_at: datetime
    created_by: str
    created_by_name: Optional[str] = None

    class Config:
        from_attributes = True
