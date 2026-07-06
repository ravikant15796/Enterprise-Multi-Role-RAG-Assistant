"""Document export — structured Excel download.

GET /export/documents.xlsx
  Returns all documents the current user can access as a structured Excel file.
  Each document becomes one row; Gemini extracts key fields (PO number, vendor,
  item, rates, totals, payment terms, etc.) from the indexed chunks.

Respects RBAC — documents the user cannot access are excluded silently.
"""

import io
import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from google.cloud import firestore

from src.access.filter import filter_chunks
from src.auth.dependency import get_current_user
from src.auth.models import TokenData
from src.config.settings import get_settings
from src.contracts.chunk import Chunk

router = APIRouter(prefix="/export", tags=["export"])

# ── Field schema ─────────────────────────────────────────────────────────────

_COLUMNS = [
    # ── Identity
    ("doc_title",           "Document Title"),
    ("po_number",           "PO Number"),
    ("po_date",             "PO Date"),
    ("po_valid_date",       "PO Valid Until"),
    ("indent_no",           "Indent / Ref No."),
    ("quotation_no",        "Quotation No."),
    ("po_status",           "PO Status"),
    # ── Vendor
    ("vendor_name",         "Vendor Name"),
    ("vendor_gst",          "Vendor GST No."),
    ("vendor_pan",          "Vendor PAN"),
    ("vendor_state",        "Vendor State"),
    ("vendor_contact",      "Vendor Contact"),
    ("vendor_email",        "Vendor Email"),
    # ── Item
    ("item_description",    "Item / Equipment"),
    ("item_specs",          "Specifications"),
    ("hsn_code",            "HSN Code"),
    ("quantity",            "Quantity"),
    ("unit",                "Unit"),
    ("unit_rate",           "Unit Rate (₹)"),
    # ── Financials
    ("taxable_amount",      "Taxable Amount (₹)"),
    ("cgst_percent",        "CGST %"),
    ("cgst_amount",         "CGST Amount (₹)"),
    ("sgst_percent",        "SGST / UTGST %"),
    ("sgst_amount",         "SGST / UTGST Amount (₹)"),
    ("total_gst",           "Total GST (₹)"),
    ("grand_total",         "Grand Total (₹)"),
    ("amount_in_words",     "Amount in Words"),
    # ── Logistics & Terms
    ("source_material",     "Make / Brand"),
    ("delivery_address",    "Delivery Address"),
    ("billing_gst",         "Billing GST No."),
    ("billing_address",     "Billing Address"),
    ("payment_terms",       "Payment Terms"),
    ("delivery_schedule",   "Delivery Schedule"),
    ("transportation",      "Transportation"),
    ("warranty_period",     "Warranty"),
    ("jurisdiction",        "Jurisdiction"),
    ("contact_person",      "Site Contact Person"),
    ("prepared_by",         "Prepared By"),
]

_EXTRACT_PROMPT = """\
Extract ALL key fields from this purchase order. Reply with ONLY a JSON object — no markdown, no extra text.
Use null for any field not present in the document.

{content}

Return this exact JSON structure (include every key, use null if missing):
{{
  "po_number": "full PO reference number",
  "po_date": "date of the PO (DD/MM/YYYY)",
  "po_valid_date": "PO valid until date",
  "indent_no": "indent or reference number",
  "quotation_no": "quotation or repeat order reference",
  "po_status": "approved / un-approved / draft",
  "vendor_name": "supplier company name",
  "vendor_gst": "vendor GST number",
  "vendor_pan": "vendor PAN number",
  "vendor_state": "vendor state",
  "vendor_contact": "vendor contact number",
  "vendor_email": "vendor email address",
  "item_description": "item name (e.g. SCISSOR LIFT)",
  "item_specs": "full specifications — model, make, height, type, etc.",
  "hsn_code": "HSN / SAC code",
  "quantity": "quantity as a plain number",
  "unit": "unit of measurement (NOS, MT, KG, etc.)",
  "unit_rate": "rate per unit as a plain number in INR",
  "taxable_amount": "total taxable amount before GST as a plain number",
  "cgst_percent": "CGST percentage as a number (e.g. 9)",
  "cgst_amount": "CGST amount as a plain number",
  "sgst_percent": "SGST / UTGST percentage as a number",
  "sgst_amount": "SGST / UTGST amount as a plain number",
  "total_gst": "total GST (CGST + SGST) as a plain number",
  "grand_total": "final grand total including all taxes as a plain number",
  "amount_in_words": "grand total written in words",
  "source_material": "make / brand (e.g. JCB)",
  "delivery_address": "delivery site address",
  "billing_gst": "buyer billing GST number",
  "billing_address": "buyer billing address",
  "payment_terms": "payment terms (e.g. 100% after 30 days of delivery)",
  "delivery_schedule": "delivery timeline or deadline",
  "transportation": "who bears transportation cost",
  "warranty_period": "warranty period (e.g. 01 Year)",
  "jurisdiction": "legal jurisdiction",
  "contact_person": "site contact person name and number",
  "prepared_by": "name of person who prepared the PO"
}}"""


def _extract_fields(doc_title: str, chunk_text: str) -> dict:
    from src.contracts.model_provider import ModelRequest
    from src.generation.vertex_gemini import VertexGeminiProvider

    settings = get_settings()
    provider = VertexGeminiProvider(settings.generation_model_id)
    content = f"Document: {doc_title}\n\n{chunk_text[:16000]}"
    response = provider.generate(
        ModelRequest(
            system="You extract structured data from purchase orders. Reply only with valid JSON.",
            messages=[{"role": "user", "content": _EXTRACT_PROMPT.format(content=content)}],
            max_output_tokens=1024,
        )
    )
    try:
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception:
        return {}


def _build_excel(rows: list[dict]) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise RuntimeError("openpyxl is required for Excel export")

    wb = Workbook()
    ws = wb.active
    ws.title = "Purchase Orders"

    header_fill = PatternFill("solid", fgColor="1E3A5F")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    alt_fill    = PatternFill("solid", fgColor="EFF6FF")

    # Headers
    for col_idx, (_, label) in enumerate(_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[1].height = 32

    # Data rows
    for row_idx, row in enumerate(rows, start=2):
        fill = alt_fill if row_idx % 2 == 0 else None
        for col_idx, (key, _) in enumerate(_COLUMNS, start=1):
            val = row.get(key, "")
            cell = ws.cell(row=row_idx, column=col_idx, value=val if val is not None else "")
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if fill:
                cell.fill = fill

    # Column widths — one per entry in _COLUMNS
    widths = [
        28, 30, 14, 18, 22, 28, 16,   # Identity
        32, 22, 16, 16, 22, 28,        # Vendor
        24, 44, 14, 10, 8, 16,         # Item
        18, 10, 14, 10, 14, 14, 16, 32, # Financials
        20, 40, 22, 38, 32, 24, 20, 15, 22, 28, 20,  # Logistics & Terms
    ]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = min(w, 60)

    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _get_doc_chunks(db: firestore.Client, doc_id: str, limit: int = 20) -> list[Chunk]:
    """Fetch the first `limit` chunks for a doc from Firestore."""
    docs = (
        db.collection("chunks")
        .where("provenance.doc_id", "==", doc_id)
        .limit(limit)
        .stream()
    )
    chunks = []
    for d in docs:
        try:
            chunks.append(Chunk.model_validate(d.to_dict()))
        except Exception:
            pass
    return chunks


@router.get("/documents.xlsx")
def export_documents(
    doc_type: str = "purchase_order",
    user: TokenData = Depends(get_current_user),
) -> StreamingResponse:
    """Download documents of a given type as a structured Excel file.

    Uses a Firestore index on doc_type — scales to any number of documents
    without scanning the full collection. Gemini extracts structured fields
    from each document's chunks. Documents the user cannot access are skipped.

    ?doc_type=purchase_order  (default)
    ?doc_type=invoice | contract | financial_report | hr_document | spreadsheet | other
    """
    settings = get_settings()
    db = firestore.Client(project=settings.gcp_project_id, database="(default)")

    # Firestore query by doc_type — O(results), not O(total documents)
    doc_records = [
        d.to_dict()
        for d in db.collection("documents").where("doc_type", "==", doc_type).stream()
    ]
    doc_records.sort(key=lambda d: d.get("ingested_at", ""), reverse=True)

    rows: list[dict] = []
    for doc in doc_records:
        doc_id = doc.get("doc_id", "")
        title  = doc.get("title", doc_id)

        # Access check — fetch chunks and apply role filter
        chunks = _get_doc_chunks(db, doc_id, limit=40)
        if not chunks:
            continue
        allowed, _ = filter_chunks(chunks, user, db)
        if not allowed:
            continue

        chunk_text = "\n\n".join(c.text for c in allowed)
        fields = _extract_fields(title, chunk_text)
        fields["doc_title"] = title
        rows.append(fields)

    excel_bytes = _build_excel(rows)

    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=purchase_orders.xlsx"},
    )
