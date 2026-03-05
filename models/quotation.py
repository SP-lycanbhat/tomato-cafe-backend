from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class QuotationLineItem(BaseModel):
    description: str
    hsn_code: str
    quantity: float
    rate: float
    tax_percent: float
    amount: float

class QuotationBase(BaseModel):
    client_id: str
    line_items: List[QuotationLineItem]
    is_interstate: bool = False
    valid_until: Optional[datetime] = None
    notes: Optional[str] = ""

class QuotationCreate(QuotationBase):
    pass

class QuotationUpdate(BaseModel):
    status: Optional[str] = None # open, approved, rejected
    notes: Optional[str] = None
    line_items: Optional[List[QuotationLineItem]] = None
    is_interstate: Optional[bool] = None
    valid_until: Optional[datetime] = None

class QuotationInDB(BaseModel):
    id: str = Field(alias="_id")
    quotation_number: str
    status: str # open, approved, rejected
    client_snapshot: dict
    company_snapshot: dict
    line_items: List[QuotationLineItem]
    subtotal: float
    cgst: float
    sgst: float
    igst: float
    grand_total: float
    is_interstate: bool
    valid_until: Optional[datetime] = None
    notes: Optional[str]
    created_by: str
    created_at: datetime
    updated_at: datetime
    is_deleted: bool = False

class QuotationResponse(BaseModel):
    id: str
    quotation_number: str
    status: str
    client_snapshot: dict
    company_snapshot: dict
    line_items: List[QuotationLineItem]
    subtotal: float
    cgst: float
    sgst: float
    igst: float
    grand_total: float
    is_interstate: bool
    valid_until: Optional[datetime] = None
    notes: Optional[str]
    created_by: str
    created_by_name: Optional[str] = "System Admin"
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
