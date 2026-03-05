from fastapi import APIRouter, Depends
from typing import Optional
from database import invoices_collection, clients_collection
from middleware.auth_middleware import staff_or_admin
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from bson import ObjectId

router = APIRouter(prefix="/analytics", tags=["analytics"])

@router.get("/revenue")
async def get_revenue_analytics(location_id: Optional[str] = None, month: Optional[str] = None, current_user: dict = Depends(staff_or_admin)):
    """Calculate revenue growth, top clients, and leaks."""
    # Last 12 months for growth chart
    now = datetime.now(timezone.utc)
    twelve_months_ago = now - timedelta(days=365)
    
    # Import here to avoid circular dependencies if any
    from database import expenses_collection, revenue_collection
    
    monthly_data = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0, "count": 0})
    client_data = defaultdict(lambda: {"name": "Unknown", "total": 0.0, "invoices": 0})
    
    leaks = {
        "overdue_total": 0.0,
        "overdue_count": 0,
        "pending_total": 0.0,
        "pending_count": 0
    }

    total_revenue = 0.0
    total_expense = 0.0

    available_months = set()
    
    # 1. Fetch Revenue Data from revenue_collection
    # Use revenue_collection for chart and totals as it combines B2B and B2C correctly
    rev_query = {}
    if location_id:
        rev_query["location_id"] = location_id
    
    async for rev in revenue_collection.find(rev_query):
        m_key = rev.get("month_year")
        b2b = float(rev.get("b2b_amount") or 0.0)
        b2c = float(rev.get("b2c_amount") or 0.0)
        total = b2b + b2c
        
        if m_key:
            monthly_data[m_key]["revenue"] += total
            available_months.add(m_key)
        
        if not month or month == "all" or m_key == month:
            total_revenue += total
        
    # 2. Fetch B2B specific analytics (Clients & Leaks)
    # B2B is global, so we only fetch this if no location_id is specified (All locations view)
    if not location_id:
        async for inv in invoices_collection.find({"is_deleted": False}):
            grand_total = float(inv.get("grand_total") or 0.0)
            # Monthly Filtering
            inv_date = inv.get("date")
            inv_month = None
            if isinstance(inv_date, str):
                try:
                    dt = datetime.fromisoformat(inv_date.replace("Z", "+00:00"))
                    inv_month = dt.strftime("%Y-%m")
                except:
                    pass
            if month and month != "all" and inv_month != month:
                continue

            # Top Clients
            client = inv.get("client_snapshot", {})
            c_id = str(client.get("id") or inv.get("client_id") or "unknown")
            
            client_data[c_id]["name"] = client.get("name", "Unknown")
            if inv.get("status") == "paid":
                client_data[c_id]["total"] += grand_total
            client_data[c_id]["invoices"] += 1

            # Leaks
            status = inv.get("status")
            if status == "overdue":
                leaks["overdue_total"] += grand_total
                leaks["overdue_count"] += 1
            elif status in ["sent", "draft"]:
                leaks["pending_total"] += grand_total
                leaks["pending_count"] += 1

    # 3. Fetch Expenses
    exp_query = {}
    if location_id:
        exp_query["location_id"] = location_id
        
    async for exp in expenses_collection.find(exp_query):
        ext_date = exp.get("date")
        if ext_date and isinstance(ext_date, str):
            try:
                ext_date = datetime.fromisoformat(ext_date.replace("Z", "+00:00"))
            except:
                continue
        if ext_date and ext_date.tzinfo is None:
            ext_date = ext_date.replace(tzinfo=timezone.utc)
            
        amount = float(exp.get("amount") or 0.0)
        
        month_key = None
        if ext_date:
            month_key = ext_date.strftime("%Y-%m")
            monthly_data[month_key]["expense"] += amount
            available_months.add(month_key)
            
        if not month or month == "all" or month_key == month:
            total_expense += amount

    # Format monthly growth for Recharts
    growth_chart = []
    
    # Generate last 12 months starting from current month
    for i in range(11, -1, -1):
        year = now.year
        month = now.month - i
        while month <= 0:
            month += 12
            year -= 1
            
        m_date = datetime(year, month, 1, tzinfo=timezone.utc)
        m_key = m_date.strftime("%Y-%m")
        
        data_point = monthly_data.get(m_key, {"revenue": 0.0, "expense": 0.0})
        rev = float(data_point["revenue"])
        exp = float(data_point["expense"])
        
        growth_chart.append({
            "month": m_date.strftime("%b %y"),
            "revenue": rev,
            "expense": exp,
            "profit": rev - exp
        })

    # Format top clients
    top_clients = sorted(
        [{"id": k, **v} for k, v in client_data.items()],
        key=lambda x: float(x["total"]),
        reverse=True
    )[:5] if client_data else []

    return {
        "growth": growth_chart,
        "top_clients": top_clients,
        "leaks": leaks,
        "available_months": sorted(list(available_months), reverse=True),
        "summary": {
            "total_revenue": total_revenue,
            "total_expense": total_expense,
            "net_profit": total_revenue - total_expense,
            "total_invoices": sum(int(c["invoices"]) for c in client_data.values()) if client_data else 0
        }
    }

@router.get("/pnl")
async def get_pnl_analytics(location_id: Optional[str] = None, month: Optional[str] = None, current_user: dict = Depends(staff_or_admin)):
    """Comprehensive Profit and Loss report data."""
    # From database and collections
    from database import expenses_collection, revenue_collection
    
    # Range: Usually past 6-12 months
    now = datetime.now(timezone.utc)
    monthly_pnl = defaultdict(lambda: {"revenue": 0.0, "expense": 0.0, "b2b": 0.0, "b2c": 0.0})
    category_expenses = defaultdict(float)
    
    # 1. Fetch Revenue Data
    rev_query = {}
    if location_id:
        rev_query["location_id"] = location_id
    
    total_b2b = 0.0
    total_b2c = 0.0

    async for rev in revenue_collection.find(rev_query):
        m_key = rev.get("month_year")
        b2b = float(rev.get("b2b_amount") or 0.0)
        b2c = float(rev.get("b2c_amount") or 0.0)
        
        if m_key:
            monthly_pnl[m_key]["revenue"] += (b2b + b2c)
            monthly_pnl[m_key]["b2b"] += b2b
            monthly_pnl[m_key]["b2c"] += b2c
            
        if not month or month == "all" or m_key == month:
            total_b2b += b2b
            total_b2c += b2c

    # 2. Fetch Expenses Data
    exp_query = {}
    if location_id:
        exp_query["location_id"] = location_id
        
    total_expense = 0.0
    async for exp in expenses_collection.find(exp_query):
        ext_date = exp.get("date")
        if isinstance(ext_date, str):
            try:
                ext_date = datetime.fromisoformat(ext_date.replace("Z", "+00:00"))
            except:
                continue
        if ext_date and ext_date.tzinfo is None:
            ext_date = ext_date.replace(tzinfo=timezone.utc)
            
        amount = float(exp.get("amount") or 0.0)
        category = exp.get("category") or "Other"
        
        month_key = None
        if ext_date:
            month_key = ext_date.strftime("%Y-%m")
            monthly_pnl[month_key]["expense"] += amount
            
        if not month or month == "all" or month_key == month:
            total_expense += amount
            category_expenses[category] += amount

    # Format for Frontend (Monthly Chart)
    comparison = []
    # Generate last 6 months
    for i in range(5, -1, -1):
        year = now.year
        month = now.month - i
        while month <= 0:
            month += 12
            year -= 1
        m_date = datetime(year, month, 1, tzinfo=timezone.utc)
        m_key = m_date.strftime("%Y-%m")
        
        data = monthly_pnl.get(m_key, {"revenue": 0.0, "expense": 0.0, "b2b": 0.0, "b2c": 0.0})
        rev = float(data["revenue"])
        exp = float(data["expense"])
        
        comparison.append({
            "month": m_date.strftime("%b %y"),
            "revenue": rev,
            "expense": exp,
            "profit": rev - exp,
            "b2b": float(data["b2b"]),
            "b2c": float(data["b2c"])
        })

    # Format Expense Categories for Pie Chart
    expenses_by_category = [
        {"category": k, "amount": v} for k, v in category_expenses.items()
    ]
    expenses_by_category = sorted(expenses_by_category, key=lambda x: x["amount"], reverse=True)

    # Collect available months from monthly_pnl since it was populated from both collections
    available_months = sorted(list(monthly_pnl.keys()), reverse=True)

    return {
        "summary": {
            "total_revenue": total_b2b + total_b2c,
            "total_expense": total_expense,
            "net_profit": (total_b2b + total_b2c) - total_expense,
            "profit_margin": (((total_b2b + total_b2c) - total_expense) / (total_b2b + total_b2c) * 100) if (total_b2b + total_b2c) > 0 else 0
        },
        "revenue_breakdown": {
            "b2b": total_b2b,
            "b2c": total_b2c
        },
        "expense_breakdown": expenses_by_category,
        "monthly_performance": comparison,
        "available_months": available_months
    }

@router.get("/export/pnl")
async def export_pnl_excel(location_id: Optional[str] = None, current_user: dict = Depends(staff_or_admin)):
    """Export P&L report to Excel."""
    from services.excel_service import generate_pnl_excel
    
    # Reuse the logic from get_pnl_analytics
    pnl_data = await get_pnl_analytics(location_id, current_user)
    
    excel_content = generate_pnl_excel(pnl_data)
    
    filename = f"Profit_Loss_Statement_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    from fastapi import Response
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
