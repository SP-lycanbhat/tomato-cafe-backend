from fastapi import APIRouter, Depends, HTTPException, Response
from typing import Optional, Dict, Any, List
from models.invoice import InvoiceCreate, InvoiceUpdate, InvoiceResponse, PaymentInfo, BulkStatusRequest, BulkDeleteRequest
from models.audit import AuditLogResponse
from database import invoices_collection, clients_collection, company_collection, users_collection, audit_logs_collection
from middleware.auth_middleware import staff_or_admin, super_admin_only
from services.audit_service import log_audit
from services.pdf_service import generate_invoice_pdf
from services.excel_service import generate_invoices_excel
from bson import ObjectId
from datetime import datetime, timezone
import zipfile
import io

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

router = APIRouter(prefix="/invoices", tags=["invoices"])

async def get_next_invoice_number():
    company = await company_collection.find_one_and_update(
        {},
        {"$inc": {"invoice_counter": 1}},
        upsert=True,
        return_document=True
    )
    prefix = company.get("invoice_prefix", "TC")
    year = datetime.now().year
    counter = company.get("invoice_counter", 1)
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

@router.get("", response_model=list[InvoiceResponse])
async def list_invoices(current_user: dict = Depends(staff_or_admin)):
    """List invoices (staff+)."""
    invoices = []
    async for inv in invoices_collection.find({"is_deleted": False}).sort("created_at", -1):
        inv = stringify_ids(inv)
        user = await users_collection.find_one({"_id": ObjectId(inv["created_by"])})
        inv["created_by_name"] = user["name"] if user else "Deleted User"
        invoices.append(inv)
    return invoices

@router.post("", response_model=InvoiceResponse)
async def create_invoice(invoice_in: InvoiceCreate, current_user: dict = Depends(staff_or_admin)):
    """Create invoice with snapshots of client and company."""
    client = await clients_collection.find_one({"_id": ObjectId(invoice_in.client_id)})
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
        
    company = await company_collection.find_one({})
    if not company:
        raise HTTPException(status_code=400, detail="Company profile not configured")
        
    line_items_data = [item.model_dump() for item in invoice_in.line_items]
    subtotal, cgst, sgst, igst, grand_total = calculate_totals(invoice_in.line_items, invoice_in.is_interstate)
    
    invoice_num = await get_next_invoice_number()
    
    invoice_dict = {
        "invoice_number": invoice_num,
        "status": "draft",
        "is_locked": False,
        "client_snapshot": {k: str(v) if isinstance(v, ObjectId) else v for k, v in client.items()},
        "company_snapshot": {k: str(v) if isinstance(v, ObjectId) else v for k, v in company.items()},
        "line_items": line_items_data,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "grand_total": grand_total,
        "is_interstate": invoice_in.is_interstate,
        "due_date": invoice_in.due_date,
        "payment_terms": invoice_in.payment_terms,
        "notes": invoice_in.notes,
        "created_by": str(current_user["_id"]),
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "is_deleted": False
    }
    
    result = await invoices_collection.insert_one(invoice_dict)
    invoice_dict["id"] = str(result.inserted_id)
    
    await log_audit("invoice", invoice_dict["id"], "created", str(current_user["_id"]), None, invoice_dict)
    
    return invoice_dict

@router.get("/bulk-pdf")
async def bulk_download_pdf(ids: str, current_user: dict = Depends(staff_or_admin)):
    """Generate a zip of multiple invoice PDFs."""
    invoice_ids = [id.strip() for id in ids.split(',') if id.strip()]
    
    zip_buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for inv_id in invoice_ids:
                try:
                    if not ObjectId.is_valid(inv_id):
                        continue
                    invoice = await invoices_collection.find_one({"_id": ObjectId(inv_id)})
                    if not invoice:
                        continue
                    
                    # Snapshot logic
                    current_company = await company_collection.find_one({})
                    company_data = invoice.get("company_snapshot") or {}
                    
                    if current_company:
                        company_data.update({
                            "bank_name": current_company.get("bank_name"),
                            "account_number": current_company.get("account_number"),
                            "ifsc_code": current_company.get("ifsc_code"),
                            "branch": current_company.get("branch"),
                            "udyam_number": current_company.get("udyam_number"),
                            "account_name": current_company.get("account_name"),
                            "logo_url": current_company.get("logo_url")
                        })
                    
                    if not invoice.get("payment_terms"):
                        invoice["payment_terms"] = "NET 15"
                    
                    pdf_content = generate_invoice_pdf(invoice, company_data, invoice.get("client_snapshot", {}))
                    invoice_num = str(invoice.get("invoice_number", "INV")).replace('/', '_')
                    filename = f"Invoice_{invoice_num}.pdf"
                    zip_file.writestr(filename, pdf_content)
                except Exception as e:
                    print(f"Error zipping individual invoice {inv_id}: {str(e)}")
                    continue

        zip_buffer.seek(0)
        content = zip_buffer.getvalue()
        
        # Explicit CORS for error-prone blob downloads
        return Response(
            content=content,
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename=Invoices_Consolidated_{datetime.now().strftime('%Y%m%d')}.zip",
                "Access-Control-Expose-Headers": "Content-Disposition",
                "Access-Control-Allow-Origin": "http://localhost:5173",
                "Access-Control-Allow-Credentials": "true"
            }
        )
    except Exception as e:
        print(f"Critical error in bulk-pdf: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=str(e),
            headers={"Access-Control-Allow-Origin": "http://localhost:5173"}
        )

@router.get("/export/excel")
async def export_excel(
    start_date: Optional[str] = None, 
    end_date: Optional[str] = None, 
    invoice_ids: Optional[str] = None,
    current_user: dict = Depends(staff_or_admin)
):
    """Export invoices to Excel within a date range or specific IDs."""
    query = {"is_deleted": False}
    
    if invoice_ids:
        # Accept comma separated IDs
        ids = [ObjectId(id.strip()) for id in invoice_ids.split(',')]
        query["_id"] = {"$in": ids}
    elif start_date and end_date:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        query["created_at"] = {"$gte": start, "$lte": end}
    
    invoices = []
    async for inv in invoices_collection.find(query).sort("created_at", -1):
        inv["id"] = str(inv["_id"])
        invoices.append(inv)
        
    excel_content = generate_invoices_excel(invoices)
    
    filename = f"Invoices_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        content=excel_content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Access-Control-Expose-Headers": "Content-Disposition",
            "Access-Control-Allow-Origin": "http://localhost:5173",
            "Access-Control-Allow-Credentials": "true"
        }
    )

@router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(invoice_id: str, current_user: dict = Depends(staff_or_admin)):
    invoice = await invoices_collection.find_one({"_id": ObjectId(invoice_id), "is_deleted": False})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    invoice = stringify_ids(invoice)
    user = await users_collection.find_one({"_id": ObjectId(invoice["created_by"])})
    invoice["created_by_name"] = user["name"] if user else "Deleted User"
    return invoice

@router.put("/{invoice_id}", response_model=InvoiceResponse)
async def update_invoice(invoice_id: str, invoice_in: InvoiceUpdate, current_user: dict = Depends(staff_or_admin)):
    before = await invoices_collection.find_one({"_id": ObjectId(invoice_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Invoice not found")
        
    if before.get("is_locked"):
        raise HTTPException(status_code=403, detail="Invoice is locked and cannot be edited")
        
    update_data = {k: v for k, v in invoice_in.model_dump().items() if v is not None}
    
    if "line_items" in update_data:
        is_interstate = update_data.get("is_interstate", before["is_interstate"])
        subtotal, cgst, sgst, igst, grand_total = calculate_totals(invoice_in.line_items, is_interstate)
        update_data.update({
            "subtotal": subtotal,
            "cgst": cgst,
            "sgst": sgst,
            "igst": igst,
            "grand_total": grand_total
        })
        
    update_data["updated_at"] = datetime.now(timezone.utc)
    
    await invoices_collection.update_one({"_id": ObjectId(invoice_id)}, {"$set": update_data})
    
    after = await invoices_collection.find_one({"_id": ObjectId(invoice_id)})
    after["id"] = str(after["_id"])
    
    await log_audit("invoice", invoice_id, "edited", str(current_user["_id"]), before, after)
    
    return after

@router.patch("/{invoice_id}/status")
async def update_status(invoice_id: str, status: str, payment_info: Optional[PaymentInfo] = None, current_user: dict = Depends(staff_or_admin)):
    valid_statuses = ["draft", "sent", "paid", "overdue", "cancelled"]
    if status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")
        
    before = await invoices_collection.find_one({"_id": ObjectId(invoice_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Invoice not found")

    update_dict = {"status": status, "updated_at": datetime.now(timezone.utc)}
    if status == "paid":
        update_dict["is_locked"] = True
        if payment_info:
            update_dict["payment_details"] = payment_info.model_dump()
        
    await invoices_collection.update_one({"_id": ObjectId(invoice_id)}, {"$set": update_dict})
    
    audit_after = {"status": status}
    if status == "paid":
        audit_after["is_locked"] = True
        if payment_info:
            audit_after["payment_details"] = update_dict["payment_details"]

    await log_audit("invoice", invoice_id, "status_changed", str(current_user["_id"]), {"status": before.get("status"), "is_locked": before.get("is_locked")}, audit_after)
    return {"id": invoice_id, "status": status}

@router.post("/{invoice_id}/lock")
async def lock_invoice(invoice_id: str, current_user: dict = Depends(super_admin_only)):
    await invoices_collection.update_one({"_id": ObjectId(invoice_id)}, {"$set": {"is_locked": True, "updated_at": datetime.now(timezone.utc)}})
    await log_audit("invoice", invoice_id, "locked", str(current_user["_id"]))
    return {"message": "Invoice locked"}

@router.delete("/{invoice_id}")
async def delete_invoice(invoice_id: str, current_user: dict = Depends(super_admin_only)):
    await invoices_collection.update_one({"_id": ObjectId(invoice_id)}, {"$set": {"is_deleted": True}})
    await log_audit("invoice", invoice_id, "deleted", str(current_user["_id"]))
    return {"message": "Invoice deleted"}

@router.post("/bulk-status")
async def bulk_update_status(req: BulkStatusRequest, current_user: dict = Depends(staff_or_admin)):
    status = req.status
    ids = req.ids
    valid_statuses = ["draft", "sent", "paid", "overdue", "cancelled"]
    if status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    update_dict = {"status": status, "updated_at": datetime.now(timezone.utc)}
    if status == "paid":
        update_dict["is_locked"] = True
        
    obj_ids = [ObjectId(id) for id in ids]
    
    # Audit trail for each
    async for inv in invoices_collection.find({"_id": {"$in": obj_ids}}):
        inv_id = str(inv["_id"])
        await log_audit(
            "invoice", 
            inv_id, 
            "status_changed", 
            str(current_user["_id"]), 
            {"status": inv.get("status"), "is_locked": inv.get("is_locked")}, 
            {"status": status, "is_locked": True if status == "paid" else inv.get("is_locked")}
        )
    
    await invoices_collection.update_many(
        {"_id": {"$in": obj_ids}},
        {"$set": update_dict}
    )
    
    return {"message": f"Updated {len(ids)} invoices to {status}"}

@router.post("/bulk-delete")
async def bulk_delete_invoices(req: BulkDeleteRequest, current_user: dict = Depends(super_admin_only)):
    ids = req.ids
    obj_ids = [ObjectId(id) for id in ids]
    
    # Audit trail
    for inv_id in ids:
        await log_audit("invoice", inv_id, "deleted", str(current_user["_id"]))
        
    await invoices_collection.update_many(
        {"_id": {"$in": obj_ids}},
        {"$set": {"is_deleted": True, "updated_at": datetime.now(timezone.utc)}}
    )
    
    return {"message": f"Deleted {len(ids)} invoices"}

@router.get("/{invoice_id}/pdf")
async def download_pdf(invoice_id: str, current_user: dict = Depends(staff_or_admin)):
    invoice = await invoices_collection.find_one({"_id": ObjectId(invoice_id)})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
        
    # Always use the current company logo and bank details if available, for retroactive branding
    current_company = await company_collection.find_one({})
    company_data = invoice.get("company_snapshot")
    if current_company:
        if current_company.get("logo_url"):
            company_data["logo_url"] = current_company["logo_url"]
        # Update bank details and compliance info
        company_data.update({
            "bank_name": current_company.get("bank_name"),
            "account_number": current_company.get("account_number"),
            "ifsc_code": current_company.get("ifsc_code"),
            "branch": current_company.get("branch"),
            "udyam_number": current_company.get("udyam_number"),
            "account_name": current_company.get("account_name"),
            "logo_url": current_company.get("logo_url")
        })
        
    # Ensure payment terms exist for retroactive display
    if not invoice.get("payment_terms"):
        invoice["payment_terms"] = "NET 15"
        
    pdf_content = generate_invoice_pdf(invoice, company_data, invoice["client_snapshot"])
    
    filename = f"Invoice_{invoice['invoice_number'].replace('/', '_')}.pdf"
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/{invoice_id}/history", response_model=list[AuditLogResponse])
async def get_invoice_history(invoice_id: str, current_user: dict = Depends(staff_or_admin)):
    """Fetch audit history for a specific invoice."""
    logs = []
    async for log in audit_logs_collection.find({"entity": "invoice", "entity_id": invoice_id}).sort("performed_at", -1):
        log = stringify_ids(log)
        user_id = log["performed_by"]
        user_name = "System Agent"
        try:
            # Handle potential string or ObjectId for performed_by
            user_obj_id = ObjectId(user_id) if isinstance(user_id, str) else user_id
            user_record = await users_collection.find_one({"_id": user_obj_id})
            if user_record:
                user_name = user_record["name"]
        except Exception:
            pass
            
        logs.append({
            "id": log["id"],
            "action": log["action"],
            "performed_at": log["performed_at"],
            "user_name": user_name,
            "user_id": str(user_id),
            "diff": log.get("diff")
        })
        
    return logs
