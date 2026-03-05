from fastapi import APIRouter, Depends, HTTPException
from models.company import CompanyUpdate, CompanyResponse
from database import company_collection
from middleware.auth_middleware import super_admin_only, staff_or_admin
from services.audit_service import log_audit

router = APIRouter(prefix="/company", tags=["company"])

@router.get("", response_model=CompanyResponse)
async def get_company(current_user: dict = Depends(staff_or_admin)):
    """Get company profile (staff+)."""
    company = await company_collection.find_one({})
    if not company:
        # Return default if not initialized
        return {
            "name": "Tomato Cafe",
            "address": "Not Set",
            "email": "info@tomatocafe.com",
            "phone": "0000000000",
            "gstin": "00AAAAA0000A1Z5",
            "invoice_prefix": "TC"
        }
    return company

@router.put("", response_model=CompanyResponse)
async def update_company(company_in: CompanyUpdate, current_user: dict = Depends(super_admin_only)):
    """Update company profile (super_admin only)."""
    before = await company_collection.find_one({})
    
    await company_collection.update_one(
        {},
        {"$set": company_in.model_dump()},
        upsert=True
    )
    
    after = company_in.model_dump()
    await log_audit("company", "singleton", "edited", str(current_user["_id"]), before, after)
    
    return after
