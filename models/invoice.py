from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class LineItem(BaseModel):
    description: str
    hsn_code: str
    quantity: float
    rate: float
    tax_percent: float
    amount: float

class InvoiceBase(BaseModel):
    client_id: str
    line_items: List[LineItem]
    is_interstate: bool = False
    due_date: Optional[datetime] = None
    payment_terms: Optional[str] = "NET 15"
    notes: Optional[str] = ""

class InvoiceCreate(InvoiceBase):
    pass

class PaymentInfo(BaseModel):
    payment_mode: str # Cash, UPI, Bank Transfer, Card, etc.
    amount_paid: float
    paid_at: datetime
    transaction_id: Optional[str] = None
    notes: Optional[str] = None

class InvoiceUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    # Only allowed if not locked
    line_items: Optional[List[LineItem]] = None
    is_interstate: Optional[bool] = None

class InvoiceInDB(BaseModel):
    id: str = Field(alias="_id")
    invoice_number: str
    status: str # draft, sent, paid, overdue, cancelled
    is_locked: bool = False
    client_snapshot: dict
    company_snapshot: dict
    line_items: List[LineItem]
    subtotal: float
    cgst: float
    sgst: float
    igst: float
    grand_total: float
    is_interstate: bool
    due_date: Optional[datetime] = None
    payment_terms: Optional[str] = None
    notes: Optional[str]
    created_by: str
    created_at: datetime
    updated_at: datetime
    is_deleted: bool = False
    payment_details: Optional[PaymentInfo] = None

class InvoiceResponse(BaseModel):
    id: str
    invoice_number: str
    status: str
    is_locked: bool
    client_snapshot: dict
    company_snapshot: dict
    line_items: List[LineItem]
    subtotal: float
    cgst: float
    sgst: float
    igst: float
    grand_total: float
    is_interstate: bool
    due_date: Optional[datetime] = None
    payment_terms: Optional[str] = None
    notes: Optional[str]
    created_by: str
    created_by_name: Optional[str] = "System Admin"
    created_at: datetime
    updated_at: datetime
    payment_details: Optional[PaymentInfo] = None

    class Config:
        from_attributes = True

class BulkStatusRequest(BaseModel):
    ids: List[str]
    status: str

class BulkDeleteRequest(BaseModel):
    ids: List[str]
