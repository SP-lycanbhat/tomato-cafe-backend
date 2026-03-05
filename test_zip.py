
import asyncio
import os
import sys
from bson import ObjectId
from datetime import datetime
import io
import zipfile

# Add parent dir to path
sys.path.append(os.getcwd())

from database import invoices_collection, company_collection
from services.pdf_service import generate_invoice_pdf

async def test_zip():
    # Attempt to find the IDs from the error message
    ids = ["69a79d2dabeba91ebbb16937", "69a6d94b31ef43766bfd7365"]
    
    print(f"Testing zip for IDs: {ids}")
    
    zip_buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for inv_id in ids:
                print(f"Processing {inv_id}...")
                invoice = await invoices_collection.find_one({"_id": ObjectId(inv_id)})
                if not invoice:
                    print(f"Invoice {inv_id} not found")
                    continue
                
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
                
                print(f"Generating PDF for {invoice.get('invoice_number')}...")
                pdf_content = generate_invoice_pdf(invoice, company_data, invoice.get("client_snapshot", {}))
                invoice_num = invoice.get("invoice_number", "INV").replace('/', '_')
                filename = f"Invoice_{invoice_num}.pdf"
                zip_file.writestr(filename, pdf_content)
                print(f"Added {filename} to zip")

        print("Zip creation successful")
        print(f"Zip size: {len(zip_buffer.getvalue())} bytes")
    except Exception as e:
        print(f"FAILED: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_zip())
