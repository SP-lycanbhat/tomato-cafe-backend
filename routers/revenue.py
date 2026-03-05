from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form
import os
import shutil
from typing import List, Optional
from models.revenue import RevenueCreate, RevenueUpdate, RevenueResponse
from database import revenue_collection, invoices_collection, users_collection
from middleware.auth_middleware import staff_or_admin, super_admin_only
from services.audit_service import log_audit
from bson import ObjectId
from datetime import datetime, timezone
import calendar

router = APIRouter(prefix="/revenue", tags=["revenue"])

UPLOAD_DIR = "uploads/revenue"

def stringify_ids(obj):
    if isinstance(obj, list):
        return [stringify_ids(item) for item in obj]
    if isinstance(obj, dict):
        new_obj = {k: stringify_ids(v) for k, v in obj.items()}
        if "_id" in new_obj and "id" not in new_obj:
            new_obj["id"] = new_obj.pop("_id")
        return new_obj
    if isinstance(obj, ObjectId):
        return str(obj)
    return obj

@router.get("", response_model=List[RevenueResponse])
async def list_revenue(location_id: Optional[str] = None, current_user: dict = Depends(staff_or_admin)):
    """List revenue records. Can filter by location."""
    query = {}
    if location_id:
        query["location_id"] = location_id
    
    revenues = []
    async for rev in revenue_collection.find(query).sort("month_year", -1):
        rev = stringify_ids(rev)
        user = await users_collection.find_one({"_id": ObjectId(rev["created_by"])})
        rev["created_by_name"] = user["name"] if user else "System"
        revenues.append(rev)
    return revenues

@router.post("", response_model=RevenueResponse)
async def create_or_update_revenue(
    month_year: str = Form(...),
    b2c_amount: float = Form(...),
    location_id: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    report_file: Optional[UploadFile] = File(None),
    current_user: dict = Depends(staff_or_admin)
):
    """Add or update B2C revenue for a month with optional report."""
    query = {"month_year": month_year, "location_id": location_id}
    existing = await revenue_collection.find_one(query)
    
    report_url = existing.get("report_url") if existing else None
    
    if report_file:
        file_ext = os.path.splitext(report_file.filename)[1]
        filename = f"{month_year}_report{file_ext}"
        file_path = os.path.join(UPLOAD_DIR, filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(report_file.file, buffer)
        
        report_url = f"/uploads/revenue/{filename}"

    now = datetime.now(timezone.utc)
    
    if existing:
        before = stringify_ids(existing)
        update_data = {
            "b2c_amount": b2c_amount,
            "notes": notes or existing.get("notes"),
            "report_url": report_url,
            "total_amount": b2c_amount + existing.get("b2b_amount", 0.0),
            "updated_at": now
        }
        await revenue_collection.update_one({"_id": existing["_id"]}, {"$set": update_data})
        after = await revenue_collection.find_one({"_id": existing["_id"]})
        await log_audit("revenue", str(existing["_id"]), "updated", str(current_user["_id"]), before, stringify_ids(after))
        return stringify_ids(after)
    else:
        new_rev = {
            "month_year": month_year,
            "location_id": location_id,
            "b2b_amount": 0.0,
            "b2c_amount": b2c_amount,
            "total_amount": b2c_amount,
            "notes": notes,
            "report_url": report_url,
            "created_by": str(current_user["_id"]),
            "created_at": now,
            "updated_at": now
        }
        result = await revenue_collection.insert_one(new_rev)
        new_rev["id"] = str(result.inserted_id)
        await log_audit("revenue", new_rev["id"], "created", str(current_user["_id"]), None, stringify_ids(new_rev))
        return new_rev

@router.post("/sync-b2b/{month_year}", response_model=RevenueResponse)
async def sync_b2b_revenue(month_year: str, current_user: dict = Depends(staff_or_admin)):
    """Calculate and sync B2B revenue from invoices for a month."""
    try:
        year, month = map(int, month_year.split("-"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid month_year format. Use YYYY-MM")
    
    # Range for the month
    start_date = datetime(year, month, 1, tzinfo=timezone.utc)
    last_day = calendar.monthrange(year, month)[1]
    end_date = datetime(year, month, last_day, 23, 59, 59, tzinfo=timezone.utc)
    
    # Calculate B2B total from invoices
    b2b_total = 0.0
    query = {
        "is_deleted": False,
        "created_at": {"$gte": start_date, "$lte": end_date}
    }
    
    async for inv in invoices_collection.find(query):
        b2b_total += float(inv.get("grand_total", 0.0))
    
    # B2B sync is always for the \"Global\" record (location_id=None)
    rev_query = {"month_year": month_year, "location_id": None}
    existing = await revenue_collection.find_one(rev_query)
    now = datetime.now(timezone.utc)
    
    if existing:
        before = stringify_ids(existing)
        update_data = {
            "b2b_amount": b2b_total,
            "total_amount": b2b_total + existing.get("b2c_amount", 0.0),
            "updated_at": now
        }
        await revenue_collection.update_one({"_id": existing["_id"]}, {"$set": update_data})
        after = await revenue_collection.find_one({"_id": existing["_id"]})
        await log_audit("revenue", str(existing["_id"]), "b2b_synced", str(current_user["_id"]), before, stringify_ids(after))
        return stringify_ids(after)
    else:
        new_rev = {
            "month_year": month_year,
            "location_id": None,
            "b2b_amount": b2b_total,
            "b2c_amount": 0.0,
            "total_amount": b2b_total,
            "notes": f"Auto-generated Global B2B for {month_year}",
            "created_by": str(current_user["_id"]),
            "created_at": now,
            "updated_at": now
        }
        result = await revenue_collection.insert_one(new_rev)
        new_rev["id"] = str(result.inserted_id)
        await log_audit("revenue", new_rev["id"], "created", str(current_user["_id"]), None, stringify_ids(new_rev))
        return new_rev

@router.delete("/{revenue_id}")
async def delete_revenue(revenue_id: str, current_user: dict = Depends(super_admin_only)):
    """Delete a revenue record (super_admin only)."""
    before = await revenue_collection.find_one({"_id": ObjectId(revenue_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Revenue record not found")
        
    result = await revenue_collection.delete_one({"_id": ObjectId(revenue_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Revenue record not found")
        
    await log_audit("revenue", revenue_id, "deleted", str(current_user["_id"]), stringify_ids(before), None)
    return {"message": "Revenue record deleted"}
