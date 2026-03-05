from fastapi import APIRouter, Depends, HTTPException, Response
from typing import Optional
from models.expense import ExpenseCreate, ExpenseResponse, ExpenseUpdate
from database import db, users_collection
from middleware.auth_middleware import staff_or_admin, super_admin_only
from bson import ObjectId
from datetime import datetime, timezone, time
from services.audit_service import log_audit
from services.excel_service import generate_expenses_excel

router = APIRouter(prefix="/expenses", tags=["expenses"])
expenses_collection = db.expenses

@router.get("", response_model=list[ExpenseResponse])
async def list_expenses(location_id: Optional[str] = None, current_user: dict = Depends(staff_or_admin)):
    query = {}
    if location_id:
        query["location_id"] = location_id
        
    expenses = []
    async for exp in expenses_collection.find(query).sort("date", -1):
        exp["id"] = str(exp["_id"])
        expenses.append(exp)
    return expenses

@router.post("", response_model=ExpenseResponse)
async def create_expense(expense_in: ExpenseCreate, current_user: dict = Depends(staff_or_admin)):
    expense_dict = expense_in.model_dump()
    expense_dict["created_by"] = str(current_user["_id"])
    expense_dict["created_at"] = datetime.now(timezone.utc)
    
    # Ensure date is timezone aware if provided
    if expense_dict["date"].tzinfo is None:
        expense_dict["date"] = expense_dict["date"].replace(tzinfo=timezone.utc)
        
    result = await expenses_collection.insert_one(expense_dict)
    expense_dict["id"] = str(result.inserted_id)
    
    await log_audit("expense", expense_dict["id"], "created", str(current_user["_id"]), None, expense_dict)
    return expense_dict

@router.get("/export/excel")
async def export_expenses_excel(
    start_date: Optional[str] = None, 
    end_date: Optional[str] = None, 
    location_id: Optional[str] = None,
    current_user: dict = Depends(staff_or_admin)
):
    """Export expenses to Excel within a date range."""
    query = {}
    
    if start_date and end_date:
        start = datetime.combine(datetime.strptime(start_date, "%Y-%m-%d"), time.min).replace(tzinfo=timezone.utc)
        end = datetime.combine(datetime.strptime(end_date, "%Y-%m-%d"), time.max).replace(tzinfo=timezone.utc)
        query["date"] = {"$gte": start, "$lte": end}
    
    if location_id:
        query["location_id"] = location_id
    
    expenses = []
    async for exp in expenses_collection.find(query).sort("date", -1):
        exp["id"] = str(exp["_id"])
        expenses.append(exp)
        
    excel_content = generate_expenses_excel(expenses)
    
    filename = f"Expenses_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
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

@router.put("/{expense_id}", response_model=ExpenseResponse)
async def update_expense(expense_id: str, expense_in: ExpenseUpdate, current_user: dict = Depends(staff_or_admin)):
    before = await expenses_collection.find_one({"_id": ObjectId(expense_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Expense not found")
        
    update_data = {k: v for k, v in expense_in.model_dump().items() if v is not None}
    if not update_data:
        return before
        
    if "date" in update_data and update_data["date"].tzinfo is None:
        update_data["date"] = update_data["date"].replace(tzinfo=timezone.utc)
        
    await expenses_collection.update_one({"_id": ObjectId(expense_id)}, {"$set": update_data})
    
    after = await expenses_collection.find_one({"_id": ObjectId(expense_id)})
    after["id"] = str(after["_id"])
    
    await log_audit("expense", expense_id, "edited", str(current_user["_id"]), before, after)
    return after

@router.delete("/{expense_id}")
async def delete_expense(expense_id: str, current_user: dict = Depends(staff_or_admin)):
    result = await expenses_collection.delete_one({"_id": ObjectId(expense_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Expense not found")
        
    await log_audit("expense", expense_id, "deleted", str(current_user["_id"]))
    return {"message": "Expense deleted"}
