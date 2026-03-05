from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from datetime import datetime
import io

def generate_invoices_excel(invoices):
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"

    # Define headers
    headers = [
        "Invoice Number", "Date", "Client Name", 
        "Subtotal", "CGST", "SGST", "Grand Total", "Status"
    ]

    # Style for headers
    header_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    header_font = Font(bold=True)
    header_alignment = Alignment(horizontal="center")

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment

    # Add data
    for row_num, inv in enumerate(invoices, 2):
        client = inv.get("client_snapshot", {})
        
        ws.cell(row=row_num, column=1, value=inv.get("invoice_number"))
        
        # Format date for Excel
        created_at = inv.get("created_at")
        if isinstance(created_at, datetime):
            ws.cell(row=row_num, column=2, value=created_at.strftime("%Y-%m-%d"))
        else:
            ws.cell(row=row_num, column=2, value=str(created_at))
            
        ws.cell(row=row_num, column=3, value=client.get("name"))
        ws.cell(row=row_num, column=4, value=inv.get("subtotal"))
        ws.cell(row=row_num, column=5, value=inv.get("cgst"))
        ws.cell(row=row_num, column=6, value=inv.get("sgst"))
        ws.cell(row=row_num, column=7, value=inv.get("grand_total"))
        ws.cell(row=row_num, column=8, value=inv.get("status"))

    # Auto-adjust columns width
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter # Get the column name
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = (max_length + 2)
        ws.column_dimensions[column].width = adjusted_width

    # Save to buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

def generate_expenses_excel(expenses):
    wb = Workbook()
    ws = wb.active
    ws.title = "Expenses"

    # Define headers
    headers = [
        "Date", "Category", "Description", "Amount"
    ]

    # Style for headers
    header_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    header_font = Font(bold=True)
    header_alignment = Alignment(horizontal="center")

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment

    # Add data
    for row_num, exp in enumerate(expenses, 2):
        # Format date for Excel
        date = exp.get("date")
        if isinstance(date, datetime):
            ws.cell(row=row_num, column=1, value=date.strftime("%Y-%m-%d"))
        else:
            ws.cell(row=row_num, column=1, value=str(date))
            
        ws.cell(row=row_num, column=2, value=exp.get("category"))
        ws.cell(row=row_num, column=3, value=exp.get("description"))
        ws.cell(row=row_num, column=4, value=exp.get("amount"))

    # Auto-adjust columns width
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        ws.column_dimensions[column].width = max_length + 2

    # Save to buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

def generate_pnl_excel(pnl_data):
    wb = Workbook()
    
    # Summary Sheet
    ws = wb.active
    ws.title = "P&L Summary"
    
    summary = pnl_data.get("summary", {})
    headers = ["Metric", "Value"]
    
    # Styles
    header_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    header_font = Font(bold=True)
    
    # Write summary
    ws.cell(row=1, column=1, value="Metric").font = header_font
    ws.cell(row=1, column=1, value="Metric").fill = header_fill
    ws.cell(row=1, column=2, value="Value").font = header_font
    ws.cell(row=1, column=2, value="Value").fill = header_fill
    
    ws.cell(row=2, column=1, value="Total Revenue")
    ws.cell(row=2, column=2, value=summary.get("total_revenue", 0))
    
    ws.cell(row=3, column=1, value="Total Expense")
    ws.cell(row=3, column=2, value=summary.get("total_expense", 0))
    
    ws.cell(row=4, column=1, value="Net Profit")
    ws.cell(row=4, column=2, value=summary.get("net_profit", 0))
    
    ws.cell(row=5, column=1, value="Profit Margin (%)")
    ws.cell(row=5, column=2, value=f"{summary.get('profit_margin', 0):.2f}%")
    
    # Monthly Performance Sheet
    ws_monthly = wb.create_sheet(title="Monthly Performance")
    monthly_headers = ["Month", "Revenue", "Expense", "Profit", "B2B", "B2C"]
    
    for col_num, header in enumerate(monthly_headers, 1):
        cell = ws_monthly.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        
    for row_num, item in enumerate(pnl_data.get("monthly_performance", []), 2):
        ws_monthly.cell(row=row_num, column=1, value=item.get("month"))
        ws_monthly.cell(row=row_num, column=2, value=item.get("revenue"))
        ws_monthly.cell(row=row_num, column=3, value=item.get("expense"))
        ws_monthly.cell(row=row_num, column=4, value=item.get("profit"))
        ws_monthly.cell(row=row_num, column=5, value=item.get("b2b"))
        ws_monthly.cell(row=row_num, column=6, value=item.get("b2c"))
        
    # Expense Breakdown Sheet
    ws_exp = wb.create_sheet(title="Expense Breakdown")
    exp_headers = ["Category", "Amount"]
    
    for col_num, header in enumerate(exp_headers, 1):
        cell = ws_exp.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        
    for row_num, item in enumerate(pnl_data.get("expense_breakdown", []), 2):
        ws_exp.cell(row=row_num, column=1, value=item.get("category"))
        ws_exp.cell(row=row_num, column=2, value=item.get("amount"))

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
