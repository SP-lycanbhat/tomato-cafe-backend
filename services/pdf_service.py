from weasyprint import HTML
import jinja2
from datetime import datetime
import io
import os
from config import settings

# For Digital Signature
try:
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers
    from pyhanko.sign.fields import SigFieldSpec, SigSeedValueSpec
    from pyhanko_certvalidator import ValidationContext
except ImportError:
    print("pyhanko not found, digital signatures will be skipped")

INVOICE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <style>
        @page {
            size: A4;
            margin: 10mm;
        }
        body {
            font-family: 'Inter', -apple-system, sans-serif;
            font-size: 13px;
            color: #111;
            line-height: 1.4;
            margin: 0;
            padding: 0;
        }
        .header-table {
            width: 100%;
            border-bottom: 2px solid #111;
            margin-bottom: 20px;
            padding-bottom: 15px;
        }
        .logo-cell {
            width: 40%;
            vertical-align: top;
        }
        .company-details-cell {
            width: 60%;
            text-align: right;
            vertical-align: top;
        }
        .logo-img {
            max-height: 70px;
            max-width: 250px;
            object-fit: contain;
        }
        .invoice-title {
            font-size: 22px;
            font-weight: 800;
            text-transform: uppercase;
            margin-bottom: 5px;
            color: #111;
        }
        .company-info {
            font-size: 11px;
            color: #444;
        }
        .company-name {
            font-weight: bold;
            font-size: 14px;
            color: #111;
            margin-bottom: 2px;
        }

        .billing-meta-table {
            width: 100%;
            margin-bottom: 25px;
        }
        .bill-to-box {
            width: 55%;
            border: 1px solid #ddd;
            border-radius: 4px;
            padding: 15px;
            vertical-align: top;
            background-color: #fafafa;
        }
        .meta-details-cell {
            width: 45%;
            vertical-align: top;
            padding-left: 20px;
        }
        .label-bold {
            font-weight: 800;
            text-transform: uppercase;
            color: #111;
            font-size: 11px;
            display: block;
            margin-bottom: 8px;
        }
        .client-name {
            font-size: 13px;
            font-weight: 800;
            margin-bottom: 4px;
        }
        .meta-row {
            border-bottom: 1px solid #eee;
        }
        .meta-row td {
            padding: 6px 0;
            font-size: 11px;
        }
        .meta-label {
            color: #666;
            width: 45%;
        }
        .meta-value {
            font-weight: bold;
            text-align: right;
            color: #111;
        }

        .items-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 25px;
        }
        .items-header {
            background-color: #222;
            color: #fff;
        }
        .items-header th {
            padding: 10px 5px;
            text-transform: uppercase;
            font-size: 10px;
            font-weight: bold;
        }
        .items-row td {
            padding: 10px 5px;
            border-bottom: 1px solid #eee;
            font-size: 11px;
            vertical-align: top;
        }
        .text-right { text-align: right; }
        .text-left { text-align: left; }
        .text-center { text-align: center; }

        /* Fix overlap with a proper table layout for totals */
        .footer-totals-table {
            width: 100%;
            margin-top: 10px;
            border-collapse: collapse;
        }
        .amount-words-cell {
            vertical-align: middle;
            padding-right: 20px;
        }
        .totals-block-cell {
            width: 250px;
            vertical-align: top;
        }
        
        .totals-box {
            width: 100%;
            border-collapse: collapse;
        }
        .totals-box td {
            padding: 5px;
            font-size: 12px;
        }
        .total-row {
            border-top: 3px double #111;
            border-bottom: 3px double #111;
            font-weight: 800;
            background-color: #f9f9f9;
        }
        .grand-total-amount {
            font-size: 14px;
        }

        .words-section {
            background-color: #f5f5f5;
            padding: 10px 15px;
            font-size: 11px;
            border-left: 4px solid #111;
            min-height: 40px;
            display: flex;
            align-items: center;
        }

        .bottom-section {
            width: 100%;
            margin-top: 35px;
            page-break-inside: avoid;
        }
        .bank-details-cell {
            width: 60%;
            vertical-align: top;
        }
        .signatory-cell {
            width: 40%;
            text-align: right;
            vertical-align: top;
        }
        .footer {
            position: fixed;
            bottom: 0;
            width: 100%;
            text-align: center;
            font-size: 9px;
            color: #999;
            padding-top: 10px;
            border-top: 1px solid #eee;
        }
    </style>
</head>
<body>
    <table class="header-table">
        <tr>
            <td class="logo-cell">
                {% if company.logo_url %}
                <img src="{{ company.logo_url }}" class="logo-img" alt="Logo" />
                {% endif %}
            </td>
            <td class="company-details-cell">
                <div class="invoice-title">TAX INVOICE</div>
                <div class="company-name">{{ company.name }}</div>
                <div class="company-info">
                    {{ company.address | replace('\n', '<br>') | safe }}<br>
                    <strong>GSTIN:</strong> {{ company.gstin }}<br>
                    {% if company.udyam_number %}<strong>UDYAM NO:</strong> {{ company.udyam_number }}{% endif %}
                </div>
            </td>
        </tr>
    </table>

    <table class="billing-meta-table">
        <tr>
            <td class="bill-to-box">
                <span class="label-bold">BILL TO:</span>
                <div class="client-name">{{ client.name }}</div>
                <div class="company-info">
                    {{ client.address | replace('\n', '<br>') | safe }}<br>
                    {% if client.phone %}Phone: {{ client.phone }}<br>{% endif %}
                    {% if client.gstin %}GSTIN: {{ client.gstin }}{% endif %}
                </div>
            </td>
            <td class="meta-details-cell">
                <table style="width: 100%; border-collapse: collapse;">
                    <tr class="meta-row">
                        <td class="meta-label">Invoice No.</td>
                        <td class="meta-value">{{ invoice.invoice_number }}</td>
                    </tr>
                    <tr class="meta-row">
                        <td class="meta-label">Dated</td>
                        <td class="meta-value">{{ invoice.created_at.strftime('%d-%b-%y') }}</td>
                    </tr>
                    {% if invoice.due_date %}
                    <tr class="meta-row">
                        <td class="meta-label">Due Date</td>
                        <td class="meta-value">{{ invoice.due_date.strftime('%d-%b-%y') }}</td>
                    </tr>
                    {% endif %}
                    {% if invoice.payment_terms %}
                    <tr class="meta-row">
                        <td class="meta-label">Payment Terms</td>
                        <td class="meta-value">{{ invoice.payment_terms }}</td>
                    </tr>
                    {% endif %}
                </table>
            </td>
        </tr>
    </table>

    <table class="items-table">
        <thead>
            <tr class="items-header">
                <th class="text-left" style="width: 40px;">SR.</th>
                <th class="text-left" style="width: 100px;">HSN/SAC</th>
                <th class="text-left">DESCRIPTION</th>
                <th class="text-right" style="width: 90px;">RATE</th>
                <th class="text-right" style="width: 50px;">QTY</th>
                <th class="text-right" style="width: 60px;">TAX%</th>
                <th class="text-right" style="width: 90px;">TAX AMT</th>
                <th class="text-right" style="width: 110px;">TOTAL</th>
            </tr>
        </thead>
        <tbody>
            {% for item in invoice.line_items %}
            {% set tax_amt = (item.amount * item.tax_percent) / 100 %}
            <tr class="items-row">
                <td class="text-left">{{ loop.index }}</td>
                <td class="text-left">{{ item.hsn_code }}</td>
                <td class="text-left">{{ item.description }}</td>
                <td class="text-right">₹{{ format_indian(item.rate) }}</td>
                <td class="text-right">{{ item.quantity }}</td>
                <td class="text-right">{{ item.tax_percent }}%</td>
                <td class="text-right">₹{{ format_indian(tax_amt) }}</td>
                <td class="text-right">₹{{ format_indian(item.amount + tax_amt) }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>

    <table class="footer-totals-table">
        <tr>
            <td class="amount-words-cell">
                <div class="words-section">
                    <strong>Amount in Words:</strong><br>
                    {{ amount_to_words(invoice.grand_total) }}
                </div>
            </td>
            <td class="totals-block-cell">
                <table class="totals-box">
                    <tr>
                        <td>Subtotal:</td>
                        <td class="text-right">₹{{ format_indian(invoice.subtotal) }}</td>
                    </tr>
                    {% if invoice.igst > 0 or invoice.is_interstate %}
                    <tr>
                        <td>IGST:</td>
                        <td class="text-right">₹{{ format_indian(invoice.igst) }}</td>
                    </tr>
                    {% else %}
                    <tr>
                        <td>CGST:</td>
                        <td class="text-right">₹{{ format_indian(invoice.cgst) }}</td>
                    </tr>
                    <tr>
                        <td>SGST:</td>
                        <td class="text-right">₹{{ format_indian(invoice.sgst) }}</td>
                    </tr>
                    {% endif %}
                    <tr class="total-row">
                        <td><strong>Total:</strong></td>
                        <td class="text-right grand-total-amount"><strong>₹{{ format_indian(invoice.grand_total) }}</strong></td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>

    <div class="bottom-section">
        <table style="width: 100%;">
            <tr>
                <td class="bank-details-cell">
                    <span class="label-bold">Settlement Details (Bank):</span>
                    <div class="company-info" style="line-height: 1.8; font-size: 12px;">
                        {% if company.bank_name %}
                        Bank: <strong>{{ company.bank_name }}</strong><br>
                        Account Name: <strong>{{ company.account_name or company.name }}</strong><br>
                        Account Number: <strong>{{ company.account_number }}</strong><br>
                        IFSC Code: <strong>{{ company.ifsc_code }}</strong><br>
                        {% if company.branch %}Branch: <strong>{{ company.branch }}</strong>{% endif %}
                        {% else %}
                        No bank details provided.
                        {% endif %}
                    </div>
                </td>
                <td class="signatory-cell">
                    <span class="label-bold">Authorized Signatory:</span>
                    <div style="margin-top: 15px;">
                        <div style="font-size: 14px; font-weight: 800; border-bottom: 2px solid #111; display: inline-block; padding-bottom: 3px;">
                            {{ company.name }}
                        </div>
                        <div style="position: relative; margin: 10px 0;">
                            {% if company.pfx_active %}
                            <!-- Standard Digital Signature Box -->
                            <div style="border: 1px solid #ccc; padding: 8px 12px; width: 280px; display: inline-block; background-color: #fff; font-family: 'Segoe UI', Arial, sans-serif; position: relative;">
                                <table style="width: 100%; border-collapse: collapse;">
                                    <tr>
                                        <td style="width: 45%; vertical-align: middle; border-right: 1px solid #eee; padding-right: 10px;">
                                            <div style="font-size: 16px; font-weight: 900; color: #000; line-height: 1.1;">
                                                SANDESH<br>P S
                                            </div>
                                        </td>
                                        <td style="padding-left: 10px; vertical-align: middle; position: relative;">
                                            <div style="font-size: 10px; color: #444; line-height: 1.3;">
                                                Digitally signed by<br>
                                                <strong>SANDESH P S</strong><br>
                                                Date: {{ now.strftime('%Y.%m.%d %H:%M:%S') }} +05'30'
                                            </div>
                                            <!-- Green Checkmark SVG overlay -->
                                            <div style="position: absolute; right: 0; bottom: -5px; opacity: 0.8;">
                                                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                                    <path d="M20 6L9 17L4 12" stroke="#22c55e" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
                                                </svg>
                                            </div>
                                        </td>
                                    </tr>
                                </table>
                            </div>
                            {% else %}
                            <div style="height: 50px; border-bottom: 1px dashed #ccc; width: 154px; float: right;"></div>
                            {% endif %}
                        </div>
                        <div style="font-size: 10px; color: #666; margin-top: 5px;">Proprietor / Authorized Partner</div>
                    </div>
                </td>
            </tr>
        </table>
    </div>

    <div class="footer">
        {% if company.pfx_active %}
        This document is digitally signed by {{ company.name }} and is legally binding.
        {% else %}
        This is a computer generated invoice and does not require a physical signature.
        {% endif %}
    </div>
</body>
</html>
"""

QUOTATION_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <style>
        @page {
            size: A4;
            margin: 10mm;
        }
        body {
            font-family: 'Inter', -apple-system, sans-serif;
            font-size: 13px;
            color: #111;
            line-height: 1.4;
            margin: 0;
            padding: 0;
        }
        .header-table {
            width: 100%;
            border-bottom: 2px solid #111;
            margin-bottom: 20px;
            padding-bottom: 15px;
        }
        .logo-cell {
            width: 40%;
            vertical-align: top;
        }
        .company-details-cell {
            width: 60%;
            text-align: right;
            vertical-align: top;
        }
        .logo-img {
            max-height: 70px;
            max-width: 250px;
            object-fit: contain;
        }
        .invoice-title {
            font-size: 22px;
            font-weight: 800;
            text-transform: uppercase;
            margin-bottom: 5px;
            color: #111;
        }
        .company-info {
            font-size: 11px;
            color: #444;
        }
        .company-name {
            font-weight: bold;
            font-size: 14px;
            color: #111;
            margin-bottom: 2px;
        }

        .billing-meta-table {
            width: 100%;
            margin-bottom: 25px;
        }
        .bill-to-box {
            width: 55%;
            border: 1px solid #ddd;
            border-radius: 4px;
            padding: 15px;
            vertical-align: top;
            background-color: #fafafa;
        }
        .meta-details-cell {
            width: 45%;
            vertical-align: top;
            padding-left: 20px;
        }
        .label-bold {
            font-weight: 800;
            text-transform: uppercase;
            color: #111;
            font-size: 11px;
            display: block;
            margin-bottom: 8px;
        }
        .client-name {
            font-size: 13px;
            font-weight: 800;
            margin-bottom: 4px;
        }
        .meta-row {
            border-bottom: 1px solid #eee;
        }
        .meta-row td {
            padding: 6px 0;
            font-size: 11px;
        }
        .meta-label {
            color: #666;
            width: 45%;
        }
        .meta-value {
            font-weight: bold;
            text-align: right;
            color: #111;
        }

        .items-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 25px;
        }
        .items-header {
            background-color: #222;
            color: #fff;
        }
        .items-header th {
            padding: 10px 5px;
            text-transform: uppercase;
            font-size: 10px;
            font-weight: bold;
        }
        .items-row td {
            padding: 10px 5px;
            border-bottom: 1px solid #eee;
            font-size: 11px;
            vertical-align: top;
        }
        .text-right { text-align: right; }
        .text-left { text-align: left; }
        .text-center { text-align: center; }

        .footer-totals-table {
            width: 100%;
            margin-top: 10px;
            border-collapse: collapse;
        }
        .amount-words-cell {
            vertical-align: middle;
            padding-right: 20px;
        }
        .totals-block-cell {
            width: 250px;
            vertical-align: top;
        }
        
        .totals-box {
            width: 100%;
            border-collapse: collapse;
        }
        .totals-box td {
            padding: 5px;
            font-size: 12px;
        }
        .total-row {
            border-top: 3px double #111;
            border-bottom: 3px double #111;
            font-weight: 800;
            background-color: #f9f9f9;
        }
        .grand-total-amount {
            font-size: 14px;
        }

        .words-section {
            background-color: #f5f5f5;
            padding: 10px 15px;
            font-size: 11px;
            border-left: 4px solid #111;
            min-height: 40px;
            display: flex;
            align-items: center;
        }

        .bottom-section {
            width: 100%;
            margin-top: 35px;
            page-break-inside: avoid;
        }
        .bank-details-cell {
            width: 60%;
            vertical-align: top;
        }
        .signatory-cell {
            width: 40%;
            text-align: right;
            vertical-align: top;
        }
        .footer {
            position: fixed;
            bottom: 0;
            width: 100%;
            text-align: center;
            font-size: 9px;
            color: #999;
            padding-top: 10px;
            border-top: 1px solid #eee;
        }
    </style>
</head>
<body>
    <table class="header-table">
        <tr>
            <td class="logo-cell">
                {% if company.logo_url %}
                <img src="{{ company.logo_url }}" class="logo-img" alt="Logo" />
                {% endif %}
            </td>
            <td class="company-details-cell">
                <div class="invoice-title">QUOTATION</div>
                <div class="company-name">{{ company.name }}</div>
                <div class="company-info">
                    {{ company.address | replace('\n', '<br>') | safe }}<br>
                    <strong>GSTIN:</strong> {{ company.gstin }}<br>
                    {% if company.udyam_number %}<strong>UDYAM NO:</strong> {{ company.udyam_number }}{% endif %}
                </div>
            </td>
        </tr>
    </table>

    <table class="billing-meta-table">
        <tr>
            <td class="bill-to-box">
                <span class="label-bold">PREPARED FOR:</span>
                <div class="client-name">{{ client.name }}</div>
                <div class="company-info">
                    {{ client.address | replace('\n', '<br>') | safe }}<br>
                    {% if client.phone %}Phone: {{ client.phone }}<br>{% endif %}
                    {% if client.gstin %}GSTIN: {{ client.gstin }}{% endif %}
                </div>
            </td>
            <td class="meta-details-cell">
                <table style="width: 100%; border-collapse: collapse;">
                    <tr class="meta-row">
                        <td class="meta-label">Quotation No.</td>
                        <td class="meta-value">{{ quotation.quotation_number }}</td>
                    </tr>
                    <tr class="meta-row">
                        <td class="meta-label">Dated</td>
                        <td class="meta-value">{{ quotation.created_at.strftime('%d-%b-%y') }}</td>
                    </tr>
                    {% if quotation.valid_until %}
                    <tr class="meta-row">
                        <td class="meta-label">Valid Until</td>
                        <td class="meta-value">{{ quotation.valid_until.strftime('%d-%b-%y') }}</td>
                    </tr>
                    {% endif %}
                </table>
            </td>
        </tr>
    </table>

    <table class="items-table">
        <thead>
            <tr class="items-header">
                <th class="text-left" style="width: 40px;">SR.</th>
                <th class="text-left" style="width: 100px;">HSN/SAC</th>
                <th class="text-left">DESCRIPTION</th>
                <th class="text-right" style="width: 90px;">RATE</th>
                <th class="text-right" style="width: 50px;">QTY</th>
                <th class="text-right" style="width: 60px;">TAX%</th>
                <th class="text-right" style="width: 90px;">TAX AMT</th>
                <th class="text-right" style="width: 110px;">TOTAL</th>
            </tr>
        </thead>
        <tbody>
            {% for item in quotation.line_items %}
            {% set tax_amt = (item.amount * item.tax_percent) / 100 %}
            <tr class="items-row">
                <td class="text-left">{{ loop.index }}</td>
                <td class="text-left">{{ item.hsn_code }}</td>
                <td class="text-left">{{ item.description }}</td>
                <td class="text-right">₹{{ format_indian(item.rate) }}</td>
                <td class="text-right">{{ item.quantity }}</td>
                <td class="text-right">{{ item.tax_percent }}%</td>
                <td class="text-right">₹{{ format_indian(tax_amt) }}</td>
                <td class="text-right">₹{{ format_indian(item.amount + tax_amt) }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>

    <table class="footer-totals-table">
        <tr>
            <td class="amount-words-cell">
                <div class="words-section">
                    <strong>In Words:</strong> &nbsp; {{ amount_to_words(quotation.grand_total) }}
                </div>
            </td>
            <td class="totals-block-cell">
                <table class="totals-box">
                    <tr>
                        <td>Subtotal</td>
                        <td class="text-right">₹{{ format_indian(quotation.subtotal) }}</td>
                    </tr>
                    {% if quotation.igst > 0 %}
                    <tr>
                        <td>IGST</td>
                        <td class="text-right">₹{{ format_indian(quotation.igst) }}</td>
                    </tr>
                    {% else %}
                    <tr>
                        <td>CGST</td>
                        <td class="text-right">₹{{ format_indian(quotation.cgst) }}</td>
                    </tr>
                    <tr>
                        <td>SGST</td>
                        <td class="text-right">₹{{ format_indian(quotation.sgst) }}</td>
                    </tr>
                    {% endif %}
                    <tr class="total-row">
                        <td>Grand Total</td>
                        <td class="text-right grand-total-amount">₹{{ format_indian(quotation.grand_total) }}</td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>

    {% if quotation.notes %}
    <div style="margin-top: 25px;">
        <span class="label-bold">Terms & Conditions:</span>
        <div style="font-size: 11px; color: #444; border: 1px solid #eee; padding: 10px; border-radius: 4px; margin-top: 5px; white-space: pre-wrap;">{{ quotation.notes }}</div>
    </div>
    {% endif %}

    <div class="bottom-section">
        <table style="width: 100%;">
            <tr>
                <td class="bank-details-cell">
                    <span class="label-bold">Bank Transfer Protocol:</span>
                    <div style="font-size: 11px; color: #444; margin-top: 5px; line-height: 1.6;">
                        {% if company.bank_name %}
                        Bank: <strong>{{ company.bank_name }}</strong><br>
                        A/C Name: <strong>{{ company.account_name or company.name }}</strong><br>
                        A/C Number: <strong>{{ company.account_number }}</strong><br>
                        IFSC Code: <strong>{{ company.ifsc_code }}</strong><br>
                        {% if company.branch %}Branch: <strong>{{ company.branch }}</strong>{% endif %}
                        {% else %}
                        No bank details provided.
                        {% endif %}
                    </div>
                </td>
                <td class="signatory-cell">
                    <span class="label-bold">Authorized Signatory:</span>
                    <div style="margin-top: 15px;">
                        <div style="font-size: 14px; font-weight: 800; border-bottom: 2px solid #111; display: inline-block; padding-bottom: 3px;">
                            {{ company.name }}
                        </div>
                        <div style="position: relative; margin: 10px 0;">
                            {% if company.pfx_active %}
                            <div style="border: 1px solid #ccc; padding: 8px 12px; width: 280px; display: inline-block; background-color: #fff; font-family: 'Segoe UI', Arial, sans-serif; position: relative;">
                                <table style="width: 100%; border-collapse: collapse;">
                                    <tr>
                                        <td style="width: 45%; vertical-align: middle; border-right: 1px solid #eee; padding-right: 10px;">
                                            <div style="font-size: 16px; font-weight: 900; color: #000; line-height: 1.1;">
                                                SANDESH<br>P S
                                            </div>
                                        </td>
                                        <td style="padding-left: 10px; vertical-align: middle; position: relative;">
                                            <div style="font-size: 10px; color: #444; line-height: 1.3;">
                                                Digitally signed by<br>
                                                <strong>SANDESH P S</strong><br>
                                                Date: {{ now.strftime('%Y.%m.%d %H:%M:%S') }} +05'30'
                                            </div>
                                            <div style="position: absolute; right: 0; bottom: -5px; opacity: 0.8;">
                                                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                                    <path d="M20 6L9 17L4 12" stroke="#22c55e" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
                                                </svg>
                                            </div>
                                        </td>
                                    </tr>
                                </table>
                            </div>
                            {% else %}
                            <div style="height: 50px; border-bottom: 1px dashed #ccc; width: 154px; float: right;"></div>
                            {% endif %}
                        </div>
                        <div style="font-size: 10px; color: #666; margin-top: 5px;">Proprietor / Authorized Partner</div>
                    </div>
                </td>
            </tr>
        </table>
    </div>

    <div class="footer">
        {% if company.pfx_active %}
        This document is digitally signed by {{ company.name }} and is legally binding.
        {% else %}
        This is a computer generated quotation and does not require a physical signature.
        {% endif %}
    </div>
</body>
</html>
"""

def format_indian_currency(amount):
    parts = "{:.2f}".format(amount).split('.')
    main = parts[0]
    decimal = parts[1]
    
    if len(main) <= 3:
        return main + "." + decimal
    
    last_three = main[-3:]
    others = main[:-3]
    res = ""
    while len(others) > 2:
        res = "," + others[-2:] + res
        others = others[:-2]
    
    if others:
        res = others + res
        
    return res + "," + last_three + "." + decimal

def number_to_words_indian(number):
    d = {0: 'Zero', 1: 'One', 2: 'Two', 3: 'Three', 4: 'Four', 5: 'Five', 6: 'Six', 7: 'Seven', 8: 'Eight', 9: 'Nine', 10: 'Ten', 
         11: 'Eleven', 12: 'Twelve', 13: 'Thirteen', 14: 'Fourteen', 15: 'Fifteen', 16: 'Sixteen', 17: 'Seventeen', 18: 'Eighteen', 19: 'Nineteen', 
         20: 'Twenty', 30: 'Thirty', 40: 'Forty', 50: 'Fifty', 60: 'Sixty', 70: 'Seventy', 80: 'Eighty', 90: 'Ninety'}
    
    def n2w(n):
        n = int(n)
        if n in d:
            return d[n]
        if n < 100:
            return d[n // 10 * 10] + ' ' + d[n % 10]
        if n < 1000:
            return d[n // 100] + ' Hundred' + ((' and ' + n2w(n % 100)) if n % 100 else '')
        if n < 100000:
            return n2w(n // 1000) + ' Thousand' + ((' ' + n2w(n % 1000)) if n % 1000 else '')
        if n < 10000000:
            return n2w(n // 100000) + ' Lakh' + ((' ' + n2w(n % 100000)) if n % 100000 else '')
        return n2w(n // 10000000) + ' Crore' + ((' ' + n2w(n % 10000000)) if n % 10000000 else '')

    main = int(number)
    fraction = int(round((number - main) * 100))
    
    res = n2w(main) + " Rupees"
    if fraction > 0:
        res += " and " + n2w(fraction) + " Paise"
    
    return res + " Only"

def generate_invoice_pdf(invoice_data, company_data, client_data):
    from jinja2 import Template
    
    # Check if we should sign and set flag for template
    pfx_available = False
    pfx_config_path = settings.PFX_FILE_PATH.strip("'").strip('"')
    pfx_config_pass = settings.PFX_PASSWORD.strip("'").strip('"')
    
    if pfx_config_path and pfx_config_pass:
        # Resilient path resolution
        potential_paths = [
            pfx_config_path,
            os.path.join(os.getcwd(), pfx_config_path),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), pfx_config_path),
            # Direct absolute path based on user metadata
            "/Users/akshaybhat/Desktop/Code/TomatoCafe/backend/PSSandesh.p12"
        ]
        
        for p in potential_paths:
            if os.path.exists(p):
                pfx_available = True
                break
            
    company_data['pfx_active'] = pfx_available
    
    template = Template(INVOICE_TEMPLATE)
    html_out = template.render(
        invoice=invoice_data, 
        company=company_data, 
        client=client_data,
        format_indian=format_indian_currency,
        amount_to_words=number_to_words_indian,
        now=datetime.now()
    )
    pdf_bytes = HTML(string=html_out).write_pdf()
    
    # Check if we should sign
    if settings.PFX_FILE_PATH and settings.PFX_PASSWORD:
        try:
            pfx_path = settings.PFX_FILE_PATH
            if not os.path.isabs(pfx_path):
                # Try relative to backend dir
                base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                pfx_path = os.path.join(base_dir, pfx_path)
            
            if os.path.exists(pfx_path):
                # Using the requested name for signature identity
                signatory_name = "SANDESH P S"
                signed_pdf = sign_pdf(pdf_bytes, pfx_path, settings.PFX_PASSWORD, signatory_name)
                return signed_pdf
        except Exception as e:
            print(f"Failed to sign PDF: {str(e)}")
            
    return pdf_bytes

def generate_quotation_pdf(quotation_data, company_data, client_data):
    from jinja2 import Template
    
    # Check if we should sign and set flag for template
    pfx_available = False
    pfx_config_path = settings.PFX_FILE_PATH.strip("'").strip('"')
    pfx_config_pass = settings.PFX_PASSWORD.strip("'").strip('"')
    
    if pfx_config_path and pfx_config_pass:
        potential_paths = [
            pfx_config_path,
            os.path.join(os.getcwd(), pfx_config_path),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), pfx_config_path),
            "/Users/akshaybhat/Desktop/Code/TomatoCafe/backend/PSSandesh.p12"
        ]
        
        for p in potential_paths:
            if os.path.exists(p):
                pfx_available = True
                break
            
    company_data['pfx_active'] = pfx_available
    
    template = Template(QUOTATION_TEMPLATE)
    html_out = template.render(
        quotation=quotation_data, 
        company=company_data, 
        client=client_data,
        format_indian=format_indian_currency,
        amount_to_words=number_to_words_indian,
        now=datetime.now()
    )
    pdf_bytes = HTML(string=html_out).write_pdf()
    
    # Check if we should sign
    if settings.PFX_FILE_PATH and settings.PFX_PASSWORD:
        try:
            pfx_path = settings.PFX_FILE_PATH
            if not os.path.isabs(pfx_path):
                base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                pfx_path = os.path.join(base_dir, pfx_path)
            
            if os.path.exists(pfx_path):
                signatory_name = "SANDESH P S"
                signed_pdf = sign_pdf(pdf_bytes, pfx_path, settings.PFX_PASSWORD, signatory_name)
                return signed_pdf
        except Exception as e:
            print(f"Failed to sign PDF: {str(e)}")
            
    return pdf_bytes
    

def sign_pdf(pdf_bytes, pfx_path, passphrase, company_name):
    """Sign PDF using pyHanko with a classy visual signature."""
    try:
        from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
        from pyhanko.sign import signers
        from pyhanko.sign.fields import SigFieldSpec, SigSeedValueSpec
        from pyhanko.sign.visual_elements import TimestampStyle
        from pyhanko.pdf_utils.font import opentype
        
        # Load the signer
        signer = signers.P12Signer(
            pfx_file=pfx_path,
            passphrase=passphrase.encode()
        )
        
        out = io.BytesIO()
        w = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))
        
        # Create a classy visual signature
        # We place it roughly where the "Authorized Signatory" box is.
        # Coordinates in PDF are from bottom-left. A4 is ~595x842 pts.
        # signatory-cell is usually on the right, near the bottom but above footer.
        
        meta = signers.PdfSignatureMetadata(field_name='Signature1')
        
        # Visual signature parameters
        # We can use a simple text-based visual signature that looks professional
        from pyhanko.sign.visual_elements import TextLabelStyle
        
        # Define the box for the signature
        # x1, y1, x2, y2 (bottom-left start)
        # Right side: 350 to 550. Bottom slightly higher: 110 to 190.
        box = (380, 100, 560, 180)
        
        signer_name = company_name
        
        participant = signers.PdfSigner(
            signature_meta=meta,
            signer=signer,
        )
        
        # Classy appearance with a "Certified" stamp look
        from pyhanko.sign.visual_elements import TextLabelStyle
        
        out_pdf = participant.sign_pdf(
            w,
            output=out,
            appearance=signers.PdfSignatureAppearance(
                footer_text=f"VERIFIED DIGITAL SIGNATURE\n{signer_name}\n{datetime.now().strftime('%d %b %Y, %H:%M:%S')} IST",
                display_datetime=False, # We include it in footer_text for better control
                box=box,
                background=None, # Clean look
            )
        )
        
        return out.getvalue()
    except Exception as e:
        print(f"Digital signature internal error: {str(e)}")
        import traceback
        traceback.print_exc()
        return pdf_bytes
