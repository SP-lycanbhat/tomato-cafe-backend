from fastapi import APIRouter, Depends, HTTPException, Response
from typing import Optional, List
from models.quotation import QuotationCreate, QuotationUpdate, QuotationResponse, QuotationLineItem
from database import quotations_collection, clients_collection, company_collection, users_collection, audit_logs_collection
from middleware.auth_middleware import staff_or_admin
from services.audit_service import log_audit
from services.pdf_service import generate_quotation_pdf
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/quotations", tags=["quotations"])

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

async def get_next_quotation_number():
    company = await company_collection.find_one_and_update(
        {},
        {"$inc": {"quotation_counter": 1}},
        upsert=True,
        return_document=True
    )
    prefix = company.get("quotation_prefix", "QT")
    year = datetime.now().year
    counter = company.get("quotation_counter", 1)
    return f"{prefix}/{year}/{counter:03d}"

def calculate_totals(line_items, is_interstate):
    subtotal = sum(item.amount for item in line_items)
    cgst = 0.0
    sgst = 0.0
    igst = 0.0
    
    for item in line_items:
        tax_amount = (item.amount * item.tax_percent) / 100
        if is_interstate:
            igst += tax_amount
        else:
            cgst += tax_amount / 2
            sgst += tax_amount / 2
            
    grand_total = subtotal + cgst + sgst + igst
    return subtotal, cgst, sgst, igst, grand_total

@router.get("", response_model=List[QuotationResponse])
async def list_quotations(
    month: Optional[str] = None, # YYYY-MM
    status: Optional[str] = None,
    client_id: Optional[str] = None,
    current_user: dict = Depends(staff_or_admin)
):
    query = {"is_deleted": False}
    
    if status:
        query["status"] = status
    
    if client_id:
        query["client_snapshot._id"] = client_id
        
    if month:
        # Construct start and end dates for the month
        try:
            start_date = datetime.strptime(f"{month}-01", "%Y-%m-%d")
            if start_date.month == 12:
                end_date = datetime(start_date.year + 1, 1, 1)
            else:
                end_date = datetime(start_date.year, start_date.month + 1, 1)
            
            query["created_at"] = {"$gte": start_date, "$lt": end_date}
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid month format. Use YYYY-MM")

    quotations = []
    async for q in quotations_collection.find(query).sort("created_at", -1):
        q = stringify_ids(q)
        user = await users_collection.find_one({"_id": ObjectId(q["created_by"])})
        q["created_by_name"] = user["name"] if user else "Deleted User"
        quotations.append(q)
    return quotations

@router.post("", response_model=QuotationResponse)
async def create_quotation(quotation_in: QuotationCreate, current_user: dict = Depends(staff_or_admin)):
    client = await clients_collection.find_one({"_id": ObjectId(quotation_in.client_id)})
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
        
    company = await company_collection.find_one({})
    if not company:
        raise HTTPException(status_code=400, detail="Company profile not configured")
        
    line_items_data = [item.model_dump() for item in quotation_in.line_items]
    subtotal, cgst, sgst, igst, grand_total = calculate_totals(quotation_in.line_items, quotation_in.is_interstate)
    
    quotation_num = await get_next_quotation_number()
    
    quotation_dict = {
        "quotation_number": quotation_num,
        "status": "open",
        "client_snapshot": {k: str(v) if isinstance(v, ObjectId) else v for k, v in client.items()},
        "company_snapshot": {k: str(v) if isinstance(v, ObjectId) else v for k, v in company.items()},
        "line_items": line_items_data,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "grand_total": grand_total,
        "is_interstate": quotation_in.is_interstate,
        "valid_until": quotation_in.valid_until,
        "notes": quotation_in.notes,
        "created_by": str(current_user["_id"]),
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "is_deleted": False
    }
    
    result = await quotations_collection.insert_one(quotation_dict)
    quotation_dict["id"] = str(result.inserted_id)
    
    await log_audit("quotation", quotation_dict["id"], "created", str(current_user["_id"]), None, quotation_dict)
    
    return quotation_dict

@router.get("/{id}", response_model=QuotationResponse)
async def get_quotation(id: str, current_user: dict = Depends(staff_or_admin)):
    q = await quotations_collection.find_one({"_id": ObjectId(id), "is_deleted": False})
    if not q:
        raise HTTPException(status_code=404, detail="Quotation not found")
    
    q = stringify_ids(q)
    user = await users_collection.find_one({"_id": ObjectId(q["created_by"])})
    q["created_by_name"] = user["name"] if user else "Deleted User"
    return q

@router.put("/{id}", response_model=QuotationResponse)
async def update_quotation(id: str, quotation_in: QuotationUpdate, current_user: dict = Depends(staff_or_admin)):
    existing = await quotations_collection.find_one({"_id": ObjectId(id)})
    if not existing:
        raise HTTPException(status_code=404, detail="Quotation not found")
    
    update_data = quotation_in.model_dump(exclude_unset=True)
    
    if "line_items" in update_data:
        line_items = [QuotationLineItem(**item) for item in update_data["line_items"]]
        is_interstate = update_data.get("is_interstate", existing["is_interstate"])
        subtotal, cgst, sgst, igst, grand_total = calculate_totals(line_items, is_interstate)
        update_data["subtotal"] = subtotal
        update_data["cgst"] = cgst
        update_data["sgst"] = sgst
        update_data["igst"] = igst
        update_data["grand_total"] = grand_total
        update_data["line_items"] = [item.model_dump() for item in line_items]

    update_data["updated_at"] = datetime.now(timezone.utc)
    
    await quotations_collection.update_one({"_id": ObjectId(id)}, {"$set": update_data})
    
    updated = await quotations_collection.find_one({"_id": ObjectId(id)})
    updated = stringify_ids(updated)
    
    user = await users_collection.find_one({"_id": ObjectId(updated["created_by"])})
    updated["created_by_name"] = user["name"] if user else "Deleted User"
    
    await log_audit("quotation", id, "updated", str(current_user["_id"]), existing, updated)
    
    return updated

@router.get("/{id}/pdf")
async def download_quotation_pdf(id: str, current_user: dict = Depends(staff_or_admin)):
    quotation = await quotations_collection.find_one({"_id": ObjectId(id)})
    if not quotation:
        raise HTTPException(status_code=404, detail="Quotation not found")
    
    company_data = quotation.get("company_snapshot") or {}
    # Refresh company data with current bank details if available
    current_company = await company_collection.find_one({})
    if current_company:
        company_data.update({
            "bank_name": current_company.get("bank_name"),
            "account_number": current_company.get("account_number"),
            "ifsc_code": current_company.get("ifsc_code"),
            "branch": current_company.get("branch"),
            "account_name": current_company.get("account_name"),
            "logo_url": current_company.get("logo_url")
        })

    pdf_content = generate_quotation_pdf(quotation, company_data, quotation.get("client_snapshot", {}))
    
    quot_num = str(quotation.get("quotation_number", "QT")).replace('/', '_')
    
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=Quotation_{quot_num}.pdf",
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )

@router.delete("/{id}")
async def delete_quotation(id: str, current_user: dict = Depends(staff_or_admin)):
    result = await quotations_collection.update_one(
        {"_id": ObjectId(id)},
        {"$set": {"is_deleted": True, "updated_at": datetime.now(timezone.utc)}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Quotation not found")
    
    await log_audit("quotation", id, "deleted", str(current_user["_id"]))
    
    return {"message": "Quotation deleted"}

@router.get("/{id}/history")
async def get_quotation_history(id: str, current_user: dict = Depends(staff_or_admin)):
    history = []
    async for entry in audit_logs_collection.find({"entity": "quotation", "entity_id": id}).sort("performed_at", -1):
        entry = stringify_ids(entry)
        user = await users_collection.find_one({"_id": ObjectId(entry["performed_by"])})
        entry["performed_by_name"] = user["name"] if user else "Deleted User"
        history.append(entry)
    return history
