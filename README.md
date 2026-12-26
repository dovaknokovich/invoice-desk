# invoice-desk
AI-assisted invoice processing: reads invoice PDFs, checks them against purchase orders and vendor records, and returns an explained Approve, Hold or Reject decision.

# Invoice Desk
Reads an invoice PDF, checks it against company records, and returns an explained decision: **Approve**, **Hold** or **Reject**.

## How it works
1. Gemini reads the invoice (text or scanned PDF).
2. Code checks required fields, arithmetic, vendor, bank details, duplicates, PO match and PO balance.
3. Code decides. The AI never does.
4. A reviewer can approve or reject held invoices, and every run is logged.

## Edge cases
- Several invoices that together exceed a PO
- Scanned or renumbered duplicates
- Missing PO number
- Changed bank details
- A total that is not printed, or does not add up

## Testing
36 synthetic invoices with an answer key. First run: 34/36 correct, with 2 bad invoices wrongly approved. Both were fixed and the set was rerun.

This is a small test set written alongside the rules, so it is not proof of real-world accuracy.

## Assumptions
- INR, including 18% GST
- Up to 2% over the PO amount is tolerated
- Only approved invoices reduce a PO balance

## Limits and next steps
- A total on a scanned invoice cannot be verified against PDF text
- No email intake, goods-receipt check or payment scheduling

## Run locally
    pip install -r requirements.txt
    python -m streamlit run app.py

Set `GEMINI_API_KEY` as an environment variable or in Streamlit secrets.
