from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime

class ClientBase(BaseModel):
    name: str
    address: str
    gstin: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None

class ClientCreate(ClientBase):
    pass

class ClientUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None

class ClientInDB(ClientBase):
    id: str = Field(alias="_id")
    created_at: datetime
    is_deleted: bool = False

class ClientResponse(ClientBase):
    id: str
    created_at: datetime

    class Config:
        from_attributes = True
