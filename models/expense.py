from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class ExpenseBase(BaseModel):
    category: str # Rent | Salaries | Inventory | Utilities | Marketing | Other
    amount: float
    location_id: Optional[str] = None
    description: Optional[str] = None
    date: datetime = Field(default_factory=datetime.now)

class ExpenseCreate(ExpenseBase):
    pass

class ExpenseUpdate(BaseModel):
    category: Optional[str] = None
    amount: Optional[float] = None
    location_id: Optional[str] = None
    description: Optional[str] = None
    date: Optional[datetime] = None

class ExpenseResponse(ExpenseBase):
    id: str
    created_by: str

    class Config:
        from_attributes = True
