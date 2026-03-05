from pydantic import BaseModel, EmailStr, Field
from typing import Optional

class CompanyBase(BaseModel):
    name: str
    logo_url: Optional[str] = None
    address: str
    email: EmailStr
    phone: str
    gstin: str
    invoice_prefix: str = "TC"
    bank_name: Optional[str] = None
    account_number: Optional[str] = None
    ifsc_code: Optional[str] = None
    branch: Optional[str] = None
    udyam_number: Optional[str] = None
    account_name: Optional[str] = None

class CompanyUpdate(CompanyBase):
    pass

class CompanyInDB(CompanyBase):
    invoice_counter: int = 0

class CompanyResponse(CompanyBase):
    pass
