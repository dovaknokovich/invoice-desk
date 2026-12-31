import json, os, pathlib, re, sqlite3, datetime, html, threading
import pypdfium2 as pdfium
import streamlit as st
import extract as ex
from rules import decide, load, is_rupees, norm
from currency import code
import pandas as pd
import database
import base64
import mail
import hmac
import altair as alt
import io, textwrap, time, docx
from PIL import Image, ImageOps
from reportlab.pdfgen import canvas

st.set_page_config(page_title="Invoice Desk", layout="wide")
try:
    for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "DATABASE_URL", "RESET_PASSWORD", "EMAIL_ADDRESS", "EMAIL_APP_PASSWORD",
              "CLERK_PASSWORD", "REVIEWER_PASSWORD", "ADMIN_PASSWORD"):
        if k in st.secrets:
            os.environ[k] = st.secrets[k]
except Exception:
    pass

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700&display=swap');
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label{font-family:'Poppins',sans-serif}
.block-container{max-width:1150px;padding-top:3rem}
.hero{background:#027f7b;color:#fff;padding:22px 28px;border-radius:14px;margin-bottom:14px}
.hero h1{color:#fff;margin:0;padding:0;font-size:2rem}.hero p{margin:6px 0 0;opacity:.85}
.card{border-radius:12px;padding:16px 20px;margin:8px 0;border-left:8px solid;color:#1c1c1c}
.card h3{margin:0 0 4px;padding:0;color:#1c1c1c}
.APPROVE{background:#e7f6e7;border-color:#2e9e44}.HOLD{background:#fff4d6;border-color:#e0a100}.REJECT{background:#fde8e8;border-color:#d13b3b}
[data-testid="stMetric"]{border:1px solid #8884;border-radius:12px;padding:12px 16px}
.stApp{background:linear-gradient(180deg,#eef7f6 0%,#fff 60%);color:#1c1c1c}
[data-testid="stHeader"]{background:transparent}
.stApp p,.stApp label,.stApp li,.stApp h2,.stApp h3{color:#1c1c1c}
.hero{background:linear-gradient(120deg,#0b3b39,#027f7b 60%,#3aa7a3);box-shadow:0 10px 28px #027f7b33}
.hero p{color:#fff!important}
.stTabs [role="tab"]{background:#fff;border-radius:999px;padding:6px 18px;margin-right:6px;border:1px solid #a7d8d5}
.stTabs [role="tab"][aria-selected="true"]{background:#027f7b}
.stTabs [role="tab"][aria-selected="true"] p{color:#fff}
.stButton button,.stDownloadButton button{background:#027f7b;border:0;border-radius:10px;font-weight:600}
.stApp .stButton button p,.stApp .stDownloadButton button p{color:#fff}
[data-testid="stFileUploader"] section{background:#fff;border:2px dashed #3aa7a3;border-radius:14px}
[data-testid="stSidebar"]{background:#0b3b39}
[data-testid="stSidebar"] small{color:#9fd3d0}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] li,[data-testid="stSidebar"] h3{color:#eef2ff}
.tile{border-radius:14px;padding:14px 16px;color:#fff;box-shadow:0 6px 16px #0002}
.tile b{display:block;font-size:1.6rem}
[data-testid="stMetricValue"]{font-size:1.5rem}
[data-testid="stMetricValue"] div{overflow:visible;text-overflow:clip;white-space:normal}
.stButton button p{white-space:normal;overflow:visible;text-overflow:clip;line-height:1.25}
.stButton button{min-height:3.2rem}
[data-testid="stMetricLabel"] *{white-space:normal!important;overflow:visible!important;text-overflow:clip!important}
.hero{background:#b7dedd!important;box-shadow:none!important;border-radius:18px}
.hero h1,.hero p{color:#0b3b39!important;opacity:1}
.stButton button,.stDownloadButton button{border-radius:999px!important}
.pill{display:inline-block;background:#bfe4e3;border-radius:999px;padding:10px 34px 10px 12px;font-size:2rem;font-weight:700;color:#027f7b}
.pill i{display:inline-block;background:#027f7b;color:#fff;border-radius:999px;padding:0 18px;margin-right:16px;font-style:normal}
[data-testid="stSidebar"][aria-expanded="true"]{width:270px!important;min-width:270px!important;max-width:270px!important}
.st-key-card_risks .kpi,.st-key-card_workload .kpi{min-height:170px!important}
.block-container{max-width:1300px!important}
[class*="st-key-card"]{background:#fff;border-radius:16px!important;box-shadow:0 4px 16px #064e3b14}
.stApp .st-key-prev button:disabled,.stApp .st-key-next button:disabled{background:#027f7b!important;opacity:.35}
.stApp .st-key-prev button:disabled p,.stApp .st-key-next button:disabled p{color:#fff!important}
.st-key-prev button p,.st-key-next button p{font-size:1.8rem!important;line-height:1!important;font-weight:700}
[data-testid="stHeaderActionElements"]{display:none}
[data-testid="stCheckbox"] label > span:first-of-type,[data-testid="stCheckbox"] label > div:first-of-type:empty,
[data-baseweb="checkbox"] > span:first-of-type{border:2px solid #027f7b!important;border-radius:5px!important;box-shadow:0 0 0 3px #027f7b22!important}
[class*="st-key-mailrow_"]{background:#eef8f7;border:1.5px solid #7cc4c0!important;border-radius:14px!important}
.stApp .stButton button:disabled{background:#027f7b!important;opacity:.4}
.stApp .stButton button:disabled p{color:#fff!important}
</style>""", unsafe_allow_html=True)

LOGO = ('<svg width="{0}" height="{0}" viewBox="0 0 48 48" style="vertical-align:middle;margin-right:10px">'
        '<rect width="48" height="48" rx="12" fill="#3aa7a3"/><path d="M14 9h15l7 7v23l-4-2-4 2-4-2-4 2-4-2-2 1z" fill="#fff"/>'
        '<path d="M18 25l5 5 9-10" stroke="#027f7b" stroke-width="4" fill="none" stroke-linecap="round"/></svg>')

HEAD = {"APPROVE": "✅ Approved for payment", "HOLD": "⏸️ Held for review", "REJECT": "⛔ Rejected"}
LABELS = {"vendor": "Vendor", "invoice_no": "Invoice number", "date": "Invoice date", "po_number": "PO on invoice",
          "po_used": "PO matched", "category": "Expense category", "subtotal": "Amount before tax", "tax": "Tax", "total": "Total", "currency": "Currency", "fx_rate": "Exchange rate to INR", "fx_date": "Rate date", "inr_total": "Rupee equivalent", "fx_source": "Rate source", "fx_retrieved": "Rate retrieved on",
          "bank_account": "Bank account", "ifsc": "IFSC"}
NEXT = {"Goods received": "Ask the receiving team to confirm delivery before payment.",
        "Currency": "Check the agreed currency and exchange rate with finance.",
        "Required fields": "Ask the vendor for a corrected invoice with all details.",
        "Approved vendor": "Ask procurement to onboard the vendor before any payment.",
        "Not a duplicate": "Tell the vendor this invoice was already received. Do not pay it again.",
        "Bank details": "Confirm the account by phone using a number already on file, not one from this invoice.",
        "Arithmetic": "Ask the vendor to correct the totals.",
        "PO match": "Ask the buyer which purchase order this belongs to.",
        "Within PO balance": "Ask the budget owner to raise the PO, or the vendor to revise the amount.",
        "Reading": "Open the PDF and enter it manually, or try again later."}

def card(decision, checks):
    failed = [c for c in checks if not c["passed"]]
    body = "<br>".join(html.escape(f"{c['check']}: {c['detail']}") for c in failed) or "All checks passed."
    st.markdown(f'<div class="card {decision}"><h3>{HEAD[decision]}</h3>{body}</div>', unsafe_allow_html=True)
    if failed:
        st.markdown("**Suggested next step**")
        for c in failed:
            if c["severity"] == decision:
                st.write("- " + NEXT.get(c["check"], "Review manually."))

@st.cache_resource
def pdf_lock():
    return threading.Lock()   # the PDF library must not be used by two actions at once

@st.cache_data(show_spinner=False)
def pdf_text(path):
    with pdf_lock():
        doc = pdfium.PdfDocument(path)
        try:
            return " ".join(p.get_textpage().get_text_range() for p in doc)
        finally:
            doc.close()

@st.cache_data(show_spinner=False)
def preview(path):
    with pdf_lock():
        doc = pdfium.PdfDocument(path)
        try:
            return doc[0].render(scale=1.5).to_pil().copy()
        finally:
            doc.close()

def status(key, value, path):
    """Is the AI's value really printed in the PDF? Scans have no text to compare with."""
    if key in ("po_used", "category", "fx_rate", "fx_date", "inr_total", "fx_source", "fx_retrieved"):
        return "Worked out by rules"
    try:
        text = pdf_text(path)
    except Exception:
        text = ""
    if not text.strip():
        return "🟡 Scan: AI reading only"
    clean = lambda x: "".join(c for c in str(x).upper() if c.isalnum())
    if isinstance(value, (int, float)):
        found = float(value) in {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
    else:
        found = clean(value) in clean(text)
    return "🟢 Found in PDF text" if found else "🟡 Not found as written"

def details(fields, path):
    rows = [{"Field": v, "Value": (f"{'INR' if k == 'inr_total' else code(fields.get('currency'))} {fields[k]:,.2f}" if k in ("subtotal", "tax", "total", "inr_total")
                       else f"{fields[k]:.4f}" if k == "fx_rate" else str(fields[k])),
             "Reliability": status(k, fields[k], path)}
            for k, v in LABELS.items() if fields.get(k) is not None]
    missing = [LABELS[k] for k in ("vendor", "invoice_no", "date", "total", "bank_account", "ifsc") if not fields.get(k)]
    rows += [{"Field": m, "Value": "", "Reliability": "🔴 Missing"} for m in missing]
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)

@st.cache_resource(show_spinner=False)
def open_database(url):
    return database.connect()

db = open_database(os.getenv("DATABASE_URL"))
db.execute("create table if not exists reviews(run int, at text, who text, action text, comment text)")
db.execute("""create table if not exists runs(id integer primary key, at text, file text,
    decision text, fields text, checks text, reviewer text, review text, comment text)""")

STEPS = ["Required fields", "Approved vendor", "Not a duplicate", "Bank details",
         "Arithmetic", "PO match", "Currency", "Goods received", "Within PO balance"]

def flow(checks, decision):
    done = {c["check"]: c for c in checks}
    def box(title, note, color):
        return (f'<div style="background:{color};color:#1c1c1c;border:1px solid #555;border-radius:10px;'
                f'padding:6px 12px;text-align:center;font-size:0.85rem"><b>{title}</b><br>{note}</div>')
    boxes = [box("Invoice PDF", "uploaded", "#e8eefc"), box("AI reading", "extracts fields", "#e8eefc")]
    for name in (["Reading"] if "Reading" in done else STEPS):
        c = done.get(name)
        if c is None:
            boxes.append(box(name, "not run", "#eeeeee"))
        elif c["passed"]:
            boxes.append(box(name, "passed", "#d5f0d5"))
        else:
            color = "#f8d0d0" if c["severity"] == "REJECT" else "#fdebb5"
            boxes.append(box(name, "failed: " + c["severity"], color))
    end = {"APPROVE": "#7fd07f", "HOLD": "#ffd45c", "REJECT": "#f08080"}[decision]
    boxes.append(box("Decision", decision, end))
    if decision == "HOLD":
        boxes.append(box("Reviewer", "approves or rejects", "#e8eefc"))
    return ('<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:8px 0">'
            + "<span>➜</span>".join(boxes) + "</div>")

CATEGORIES = {"IT equipment": ["monitor", "laptop"], "Furniture": ["chair", "desk"],
              "Facilities": ["housekeeping"], "Packaging": ["carton"], "Electrical": ["led"],
              "Printing": ["brochure"]}

def category(fields):
    """Fixed keyword rules on the matched PO, else the invoice lines. Never affects the decision."""
    po = next((p["items"] for p in load("purchase_orders") if p["po_number"] == fields.get("po_used")), "")
    text = (po or " ".join(str(i.get("description", "")) for i in fields.get("items") or [])).lower()
    return next((c for c, words in CATEGORIES.items() if any(w in text for w in words)), "Other")

def draft(fields, checks):
    failed = {c["check"]: c["detail"] for c in checks if not c["passed"]}
    ref = f"invoice {fields.get('invoice_no') or '(no number)'} from {fields.get('vendor') or 'unknown vendor'}"
    if "Bank details" in failed:
        return (f"Internal note to Finance\n\nThe bank details on {ref} could not be matched to our records. "
                "Please call the vendor on a number already on file before any payment. "
                "Do not use contact details from this invoice.")
    if "Approved vendor" in failed:
        return f"Internal note to Procurement\n\nWe received {ref}, but the vendor is not approved. Please advise."
    asks = {"Goods received": "we have not yet confirmed receipt of everything billed",
            "Currency": "its currency cannot be matched to the purchase order",
            "Not a duplicate": "our records show this invoice was already received",
            "Required fields": "some required details are missing",
            "Arithmetic": "the total does not match the amount plus tax",
            "PO match": "we could not identify the purchase order",
            "Within PO balance": "the amount is higher than what remains on the purchase order"}
    reasons = "\n".join("- " + asks[k] for k in failed if k in asks) or "- we could not process it"
    return (f"Subject: Query on {ref}\n\nHello,\n\nWe cannot process {ref} yet because:\n{reasons}\n\n"
            "Please reply with a correction or clarification.\n\nRegards,\nAccounts Payable")

def report(run):
    """One printable HTML page recording what was checked and who decided."""
    rid, file, decision, fields, checks, who, review, note, at = run
    e = lambda x: html.escape(str(x))
    table = lambda rows: "<table border=1 cellpadding=6 style='border-collapse:collapse'>" + "".join(
        "<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    f = json.loads(fields)
    return ("<meta charset='utf-8'><body style='font-family:sans-serif;max-width:800px;margin:30px auto'>"
            f"<h1>Invoice audit report: run {rid}</h1><p>File: {e(pathlib.Path(file).name)}<br>Processed: {e(at)}</p>"
            f"<h2>System decision: {e(decision)}</h2><h3>Checks</h3>"
            + table([(c["check"], "Passed" if c["passed"] else "Failed", c["detail"]) for c in json.loads(checks)])
            + "<h3>Invoice details</h3>" + table([(k, v) for k, v in f.items() if k != "items" and v is not None])
            + "<h3>Human review</h3><p>" + (e(f"{who}: {review}. {note}") if review else "No reviewer decision recorded.")
            + "</p></body>")

def to_pdf(name, data):
    """Save any accepted upload as a PDF so every file goes through the same steps."""
    stem, ext = pathlib.Path(name).stem, pathlib.Path(name).suffix.lower()
    path = pathlib.Path("uploads") / (f"{stem}.pdf" if ext == ".pdf" else f"{stem}_{ext[1:]}.pdf")
    if ext == ".pdf":
        path.write_bytes(data)
    elif ext == ".docx":
        doc = docx.Document(io.BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        lines += ["   ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows]
        lines += [p.text for sec in doc.sections for p in sec.header.paragraphs + sec.footer.paragraphs]
        if not any(x.strip() for x in lines):
            raise ValueError("No text found. If the invoice is a picture inside Word, upload the picture.")
        page = canvas.Canvas(str(path))
        y = 800
        for line in lines:
            for part in textwrap.wrap(line.replace("₹", "INR "), 90) or [""]:
                if y < 50:
                    page.showPage()
                    y = 800
                page.drawString(40, y, part)
                y -= 16
        page.save()
    else:
        ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB").save(path, "PDF")
    return path

def rupees(f):
    """Foreign amounts are never added to rupee totals."""
    return f.get("inr_total") or ((f.get("total") or 0) if is_rupees(f.get("currency")) else 0)

def money(f):
    cur = code(f.get("currency"))
    return "" if f.get("total") is None else f"{cur} {f['total']:,.2f}"

def to_pdf_temp(name, data):
    pathlib.Path("uploads").mkdir(exist_ok=True)
    return to_pdf(name, data)

def history(skip=None):
    rows = db.execute("select decision, review, fields from runs where id != ?", (skip or 0,)).fetchall()
    out = []
    for decision, review, fields in rows:
        f = json.loads(fields)
        if (review or decision) == "APPROVE":
            out.append({"vendor": f.get("vendor"), "invoice_no": f.get("invoice_no"),
                        "po_number": f.get("po_used"), "status": "approved",
                        "total": f.get("inr_total") if f.get("po_currency") == "INR" and f.get("inr_total") else f.get("total")})
    return out

try:
    db.execute("alter table runs add column seconds real")
except sqlite3.OperationalError:   # column already exists (SQLite)
    pass

for column in ("deleted_at", "deleted_by", "delete_reason"):
    try:
        db.execute(f"alter table runs add column {column} text")
    except sqlite3.OperationalError:   # column already exists (SQLite)
        pass
db.execute("create view if not exists active as select * from runs where deleted_at is null")
db.secure()

def now():
    return datetime.datetime.now().isoformat(" ", "seconds")

def process(path):
    with st.status("Processing invoice", expanded=True) as box:
        st.write("**1. Reading the invoice**")
        try:
            fields = ex.extract(path, log=st.caption)
        except Exception as e:
            st.caption(str(e))
            box.update(label="Could not read. Sent for manual review", state="error")
            return {}, {"decision": "HOLD", "checks": [{"check": "Reading", "passed": False,
                    "severity": "HOLD", "detail": "AI unavailable or file unreadable"}]}
        details(fields, path)
        st.write("**2. Checking against company records**")
        past = history()
        out = decide(fields, past)
        if any(c["check"] == "Bank details" and not c["passed"] for c in out["checks"]) and status("bank_account", fields.get("bank_account"), path) != "🟢 Found in PDF text":
            st.write("**Bank details differ. Reading again with a second model**")
            try:
                again = ex.extract(path, model=ex.BACKUP, log=st.caption)
                first = (fields.get("bank_account"), fields.get("ifsc"))
                second = (again.get("bank_account"), again.get("ifsc"))
                st.caption(f"First read: {first}. Second read: {second}")
                retry = dict(fields, bank_account=second[0], ifsc=second[1])
                result = decide(retry, past)
                if any(c["check"] == "Bank details" and c["passed"] for c in result["checks"]):
                    fields, out = retry, result
                    for c in out["checks"]:
                        if c["check"] == "Bank details":
                            c["detail"] = f"Match on second read (first read: {first[0]})"
            except Exception:
                st.caption("Second read unavailable, keeping the first result")
        for c in out["checks"]:
            st.write(("✅ " if c["passed"] else "❌ ") + f"{c['check']}: {c['detail']}")
            if c["check"] == "PO match" and c["passed"]:
                fields["po_used"] = c["detail"]
        fields["category"] = category(fields)
        st.write(f"Expense category: **{fields['category']}**")
        st.write(f"**3. Decision: {out['decision']}**")
        st.markdown(flow(out["checks"], out["decision"]), unsafe_allow_html=True)
        box.update(label="Done", state="complete", expanded=True)
    return fields, out

st.markdown('<div class="hero"><h1>' + LOGO.format(44) + 'Invoice Desk</h1><p>AI reads the invoice. Fixed rules decide. '
            'People handle the exceptions.</p></div>', unsafe_allow_html=True)
if st.query_params.get("page") == "analytics" and "nav" not in st.session_state:
    st.session_state["nav"] = "📊 Analytics"
LEVELS = {"Clerk": 1, "Reviewer": 2, "Admin": 3}
passwords = {r: os.getenv(f"{r.upper()}_PASSWORD") for r in LEVELS}
AUTH = any(passwords.values())   # sign-in switches on once a password is set in Secrets
def token(name, role, expires):
    """Signed with the role's password, so it cannot be altered; changing the password cancels it."""
    body = f"{name}|{role}|{expires}"
    mark = hmac.new(passwords[role].encode(), body.encode(), "sha256").hexdigest()
    return base64.urlsafe_b64encode(f"{body}|{mark}".encode()).decode()

if AUTH and "user" not in st.session_state and st.query_params.get("s"):
    try:   # stay signed in after a refresh
        saved = st.query_params["s"]
        name, role, expires, _ = base64.urlsafe_b64decode(saved).decode().rsplit("|", 3)
        if int(expires) > time.time() and passwords.get(role) and hmac.compare_digest(saved, token(name, role, expires)):
            st.session_state["user"] = (name, role)
    except Exception:
        pass
if AUTH and "user" not in st.session_state:
    st.subheader("Sign in")
    who = st.text_input("Your name")
    role = st.selectbox("Role", [r for r in LEVELS if passwords[r]])
    typed = st.text_input("Password", type="password")
    if st.button("Sign in"):
        if who.strip() and passwords[role] and hmac.compare_digest(typed.encode(), passwords[role].encode()):
            st.session_state["user"] = (who.strip(), role)
            st.query_params["s"] = token(who.strip(), role, int(time.time()) + 8 * 3600)
            st.rerun()
        st.error("Enter your name and the correct password for that role.")
    st.stop()
USER, ROLE = st.session_state.get("user", ("", "Admin"))

def sign_out():
    st.session_state.pop("user", None)
    st.query_params.clear()
LEVEL = LEVELS[ROLE]

def already_approved(f, skip):
    key = (norm(f.get("vendor")), norm(f.get("invoice_no")))
    return bool(key[1]) and any((norm(p["vendor"]), norm(p["invoice_no"])) == key
                                for p in load("past_invoices") + history(skip=skip))

with st.sidebar:
    if AUTH:
        st.markdown(f"<small>Signed in as <b>{html.escape(USER)}</b> · {ROLE}</small>", unsafe_allow_html=True)
        st.button("Sign out", on_click=sign_out)
    st.markdown('<h3 style="color:#fff;margin:0">' + LOGO.format(34) + 'Invoice Desk</h3><small>Accounts Payable Operations</small>', unsafe_allow_html=True)
    st.divider()
    st.markdown("<small>WORKSPACE</small>", unsafe_allow_html=True)
    page = st.radio("Workspace", key="nav", options= ["🏠 Overview", "📤 Upload invoice", "📥 Exception queue", "🕘 Invoice history",
                                  "📋 PO reconciliation", "📊 Analytics"], label_visibility="collapsed")
    st.divider()
    st.markdown("<small>LIVE OPERATIONS</small>", unsafe_allow_html=True)
    live = st.empty()
    st.divider()
    if st.checkbox("⚙️ Decision policy"):
        st.markdown("""**Approve:** every check passes

**Hold:** missing details, wrong totals, bank mismatch, unclear PO or over PO balance

**Reject:** unapproved vendor or duplicate

Tolerance: 2% of PO value""")

def cards(items):
    for col, (icon, title, text) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="cap" style="background:#fff;color:#1c1c1c;border-radius:14px;padding:18px;min-height:185px;margin-bottom:14px;'
                     f'border-top:14px solid #015f5c;box-shadow:0 6px 18px #00000014"><div style="font-size:1.7rem">{icon}</div>'
                     f'<b>{title}</b><br>{text}</div>', unsafe_allow_html=True)

if page.endswith("Overview"):
    st.markdown('<div style="text-align:center;padding:26px 0 10px"><span class="pill"><i>⚡</i>Accounts payable, from PDF to decision</span>'
                '<p style="max-width:680px;margin:22px auto;font-size:1.1rem">Invoices are read, checked against purchase orders and '
                'vendor records, and approved, held or rejected with the reason shown.</p></div>', unsafe_allow_html=True)
    st.columns([2, 1, 2])[1].button("Process an invoice", use_container_width=True,
                                    on_click=lambda: st.session_state.update(nav="📤 Upload invoice"))
    st.markdown("### How it works")
    cards([("📄", "1. Capture", "PDF, scan, photo or Word file."), ("🤖", "2. Read", "AI extracts the invoice fields."),
           ("✅", "3. Check", "Fixed rules test every invoice."), ("👤", "4. Resolve", "People handle exceptions.")])
    st.markdown("### Key capabilities")
    cards([("🔗", "PO matching", "Matches by PO number, or by vendor, items and amount."),
           ("📉", "Balance tracking", "Split invoices cannot quietly exceed a PO."),
           ("🕵️", "Duplicate detection", "Catches renumbered and reformatted repeats.")])
    cards([("🏦", "Bank change alert", "Holds invoices whose account differs from records."),
           ("🧮", "Arithmetic check", "Amount plus tax must equal the total."),
           ("🗂️", "Audit trail", "Every check and review is recorded and downloadable.")])
    cards([("💱", "Multi-currency", "12 currencies, converted at the invoice date rate."),
           ("📥", "Exception queue", "Review, correct, approve or ask for clarification."),
           ("🖼️", "Any format", "PDFs, scans, photos and Word files.")])

if page.endswith("Upload invoice"):
    with st.popover("🔄 Reset data"):
        st.write("This deletes all runs and reviews for everyone using the app.")
        secret = os.getenv("RESET_PASSWORD")
        typed = st.text_input("Admin password", type="password")
        if st.button("Yes, clear everything", disabled=LEVEL < 3):
            if not secret:
                st.error("Reset is locked. Add RESET_PASSWORD in the app secrets.")
            elif not hmac.compare_digest(typed.encode(), secret.encode()):
                st.error("Wrong password.")
            else:
                db.execute("delete from runs")
                db.execute("delete from reviews")
                db.commit()
                st.rerun()
    ups = st.file_uploader("Invoices (PDF, JPG, PNG or Word)", type=["pdf", "jpg", "jpeg", "png", "docx"],
                           accept_multiple_files=True)
    paths = []
    if ups and st.button("Process invoices", type="primary"):
        pathlib.Path("uploads").mkdir(exist_ok=True)
        for up in ups:
            try:
                paths.append(to_pdf(up.name, up.getvalue()))
            except Exception as e:
                st.error(f"Could not open {up.name}: {e}")

    with st.container(border=True, key="card_email"):
        st.markdown("#### 📧 Invoices by email")
        address = os.getenv("EMAIL_ADDRESS")
        st.caption(f"Email an invoice to {address}, then fetch it here." if address else "Email intake is not set up yet.")
        inbox = st.session_state.setdefault("inbox", [])
        if st.button("📥 Fetch from email", key="fetch_mail", disabled=not address):
            try:
                with st.spinner("Checking the inbox"):
                    files, ids = mail.fetch()
                    empty = [i for i in ids if not any(f[0].startswith(f"mail{i.decode()}_") for f in files)]
                    if empty:
                        mail.mark_read(empty)   # nothing to process in these emails
                for old in [k for k in st.session_state if str(k).startswith("sel_")]:
                    del st.session_state[old]
                st.session_state["inbox"] = inbox = files
                if not files:
                    st.info("No new invoices in unread emails.")
            except Exception as e:
                st.error(f"Could not reach the inbox ({type(e).__name__}). Check the email settings.")

        def ticked():
            return [f for f in st.session_state["inbox"] if st.session_state.get(f"sel_{f[0]}")]

        def tick_all():
            for f in st.session_state["inbox"]:
                st.session_state[f"sel_{f[0]}"] = st.session_state["sel_all"]

        def take(process_them):
            chosen_files = ticked()
            left = [f for f in st.session_state["inbox"] if f not in chosen_files]
            st.session_state["inbox"] = left
            uid = lambda f: f[0].split("_")[0][4:]
            st.session_state["done_mail"] = [u.encode() for u in {uid(f) for f in chosen_files} - {uid(f) for f in left}]
            if process_them:
                st.session_state["queue"] = chosen_files
            else:
                for name, _, sender in chosen_files:
                    db.execute("insert into reviews values(?,?,?,?,?)",
                               (0, now(), "Inbox user", "DISMISSED", f"{name} from {sender}"))
                db.commit()

        if inbox:
            st.markdown(f"**Review before processing** ({len(inbox)} waiting)")
            st.checkbox("Select all", key="sel_all", on_change=tick_all)
            for name, data, sender in inbox:
                row = st.container(border=True, key="mailrow_" + "".join(c for c in name if c.isalnum()))
                tick, info, look = row.columns([1, 7, 2])
                tick.checkbox("Select", key=f"sel_{name}", label_visibility="collapsed")
                info.markdown(f"**{name.split('_', 1)[1]}** · {len(data) / 1024:.0f} KB  \nFrom: {sender}")
                with look.popover("👁 Preview"):
                    try:
                        st.image(preview(str(to_pdf_temp(name, data))))
                    except Exception:
                        st.caption("Preview unavailable")
            count = len(ticked())
            go, drop = st.columns(2)
            go.button(f"✅ Process selected ({count})", key="run_mail", on_click=take, args=(True,),
                      disabled=not count, use_container_width=True)
            drop.button(f"✖ Dismiss selected ({count})", key="drop_mail", on_click=take, args=(False,),
                        disabled=not count, use_container_width=True)

        mail_ids = st.session_state.pop("done_mail", [])
        for name, data, sender in st.session_state.pop("queue", []):
            try:
                paths.append(to_pdf(name, data))
            except Exception as e:
                st.error(f"Could not open {name}: {e}")

    samples = [
        ("01_clean", "📄", "Clean invoice", "Valid invoice, matching PO", "APPROVE"),
        ("02_po_overrun", "⚠️", "Over PO", "Amount exceeds PO balance", "HOLD"),
        ("03_duplicate_scan", "📑", "Duplicate scan", "Already billed, sent again", "REJECT"),
        ("05_bank_changed", "🏦", "Bank changed", "Account differs from records", "HOLD"),
        ("04_no_po", "🔍", "No PO number", "PO worked out from items", "APPROVE"),
        ("06_unapproved", "🚫", "Unapproved vendor", "Vendor not on the list", "REJECT"),
        ("07_usd", "💵", "USD invoice", "Converted at the day's rate", "APPROVE"),
        ("08_eur", "💶", "EUR invoice", "Converted value exceeds PO", "HOLD"),
        ("10_not_received", "📦", "Goods not received", "Billed more than delivered", "HOLD")]
    slide = st.session_state.get("slide", 0)
    title, prev, count, nxt = st.columns([6, 1, 1, 1])
    title.markdown("#### ✨ Sample invoice scenarios")
    prev.button("←", key="prev", disabled=slide == 0, on_click=lambda: st.session_state.update(slide=slide - 1), use_container_width=True)
    count.markdown(f"<div style='text-align:center;padding-top:14px'>{slide + 1} / 3</div>", unsafe_allow_html=True)
    nxt.button("→", key="next", disabled=slide == 2, on_click=lambda: st.session_state.update(slide=slide + 1), use_container_width=True)
    badge = {"APPROVE": ("#dcfce7", "#166534", "✔ Expected: Approve"), "HOLD": ("#fef3c7", "#92400e", "! Expected: Hold"),
             "REJECT": ("#fee2e2", "#991b1b", "✖ Expected: Reject")}
    for col, (name, icon, label, text, expected) in zip(st.columns(4), samples[slide * 4:slide * 4 + 4]):
        bg, fg, tag = badge[expected]
        with col.container(border=True, key=f"card_s_{name}"):
            st.markdown(f"<div style='min-height:165px;text-align:center'><div style='font-size:2rem'>{icon}</div><b>{label}</b>"
                        f"<div style='font-size:.85rem;margin:4px 0 10px'>{text}</div><span style='background:{bg};color:{fg};"
                        f"border-radius:999px;padding:4px 12px;font-size:.8rem'>{tag}</span></div>", unsafe_allow_html=True)
            if st.button("Try now →", key=name, use_container_width=True):
                paths = [pathlib.Path("invoices") / f"{name}.pdf"]
    st.caption("Expected results assume fresh demo data.")

    if paths:
        bar = st.progress(0.0)
        for i, path in enumerate(paths, 1):
            st.subheader(path.name)
            began = time.time()
            fields, out = process(str(path))
            took = round(time.time() - began, 1)
            db.execute("insert into runs(at,file,decision,fields,checks) values(?,?,?,?,?)",
                       (datetime.datetime.now().isoformat(" ", "seconds"), str(path), out["decision"],
                        json.dumps(fields), json.dumps(out["checks"])))
            db.execute("update runs set seconds=? where id=(select max(id) from runs)", (took,))
            db.commit()
            card(out["decision"], out["checks"])
            bar.progress(i / len(paths), f"{i} of {len(paths)} processed")
    if mail_ids:
        try:
            mail.mark_read(mail_ids)
        except Exception:
            st.warning("Processed, but the emails could not be marked as read.")

STATUS = {"APPROVE": "Approved", "HOLD": "Held", "REJECT": "Rejected", "CLARIFY": "Clarification"}
SCALE = alt.Scale(domain=list(STATUS.values()), range=["#16a34a", "#f59e0b", "#dc2626", "#0d9488"])
every = db.execute("select id,at,file,decision,review,reviewer,comment,fields,seconds,checks from active order by id desc").fetchall()
final = lambda r: r[4] or r[3]

def stacked(data, x, y, title, horizontal=False):
    st.markdown(f"**{title}**")
    cat = alt.X if not horizontal else alt.Y
    num = alt.Y if not horizontal else alt.X
    st.altair_chart(alt.Chart(data).mark_bar().encode(
        **{("y" if horizontal else "x"): cat(f"{x}:N", title=None, axis=alt.Axis(labelLimit=260, labelAngle=0)),
           ("x" if horizontal else "y"): num(y, title=None)},
        color=alt.Color("Status:N", scale=SCALE, legend=alt.Legend(orient="top", title=None)),
        tooltip=[f"{x}:N", "Status:N", alt.Tooltip(y)]), use_container_width=True)

if page.endswith("Invoice history"):
    y, m, d = st.columns(3)
    year = y.selectbox("Year", ["All"] + sorted({r[1][:4] for r in every}))
    month = m.selectbox("Month", ["All"] + sorted({r[1][5:7] for r in every}),
                        format_func=lambda x: x if x == "All" else datetime.date(2000, int(x), 1).strftime("%B"))
    day = d.selectbox("Date", ["All"] + sorted({r[1][8:10] for r in every}))
    rows = [r for r in every if year in ("All", r[1][:4]) and month in ("All", r[1][5:7]) and day in ("All", r[1][8:10])]
    pick = st.radio("Show", ["All"] + list(STATUS), horizontal=True,
                    format_func=lambda k: f"{STATUS.get(k, 'All')} ({sum(k in ('All', final(r)) for r in rows)})")
    shown = [{"Run": r[0], "Date": r[1][:10], "Time": r[1][11:], "File": pathlib.Path(r[2]).name,
              "Vendor": json.loads(r[7]).get("vendor"), "Category": category(json.loads(r[7])),
              "Amount": money(json.loads(r[7])), "System": STATUS[r[3]],
              "Reviewer decision": STATUS.get(r[4], ""), "Reviewer": r[5] or "", "Comment": r[6] or ""}
             for r in rows if pick in ("All", final(r))]
    picked = st.data_editor(pd.DataFrame([{"Select": False, **row} for row in shown]), hide_index=True, use_container_width=True,
                            disabled=list(shown[0]) if shown else True, key=f"grid{len(every)}{pick}{year}{month}{day}")
    ids = [int(x) for x in picked.loc[picked.Select, "Run"]] if shown else []
    if ids:
        st.markdown(f"**Delete {len(ids)} selected record(s)**")
        a, b = st.columns(2)
        who = a.text_input("Your name", value=USER, disabled=AUTH, key="del_who")
        why = b.text_input("Reason for deleting", key="del_why")
        if st.button("🗑️ Delete selected", disabled=LEVEL < 2):
            if who.strip() and why.strip():
                for i in ids:
                    db.execute("update runs set deleted_at=?, deleted_by=?, delete_reason=? where id=?", (now(), who, why, i))
                    db.execute("insert into reviews values(?,?,?,?,?)", (i, now(), who, "DELETED", why))
                db.commit()
                st.rerun()
            else:
                st.error("Add your name and a reason.")
    gone = db.execute("select id,file,decision,deleted_at,deleted_by,delete_reason from runs where deleted_at is not null order by id desc").fetchall()
    if gone:
        with st.expander(f"Deleted records, kept for audit ({len(gone)})"):
            st.dataframe([{"Run": g[0], "File": pathlib.Path(g[1]).name, "Decision": g[2], "Deleted on": g[3],
                           "Deleted by": g[4], "Reason": g[5]} for g in gone], hide_index=True, use_container_width=True)
            st.caption("Deleted approvals still count towards PO balances and duplicate checks.")
            back = st.selectbox("Restore a record", [g[0] for g in gone], format_func=lambda x: f"Run #{x}")
            name = st.text_input("Your name", value=USER, disabled=AUTH, key="res_who")
            if st.button("Restore", disabled=LEVEL < 3) and name.strip():
                db.execute("update runs set deleted_at=null, deleted_by=null, delete_reason=null where id=?", (back,))
                db.execute("insert into reviews values(?,?,?,?,?)", (back, now(), name, "RESTORED", ""))
                db.commit()
                st.rerun()
    if shown:
        st.download_button("⬇️ Download this table (CSV)", pd.DataFrame(shown).to_csv(index=False).encode("utf-8-sig"),
                           "invoices.csv", "text/csv")
    st.subheader("Invoice detail")
    runs = db.execute("select id,file,decision,fields,checks,reviewer,review,comment from active order by id desc").fetchall()
    if not runs:
        st.info("Process an invoice first.")
    else:
        r = st.selectbox("Run", runs, format_func=lambda r: f"#{r[0]} {pathlib.Path(r[1]).name} ({r[2]})")
        left, right = st.columns(2)
        with left:
            try:
                st.image(preview(r[1]))
            except Exception:
                st.caption("Preview unavailable")
        with right:
            card(r[2], json.loads(r[4]))
            details(json.loads(r[3]), r[1])
            st.markdown("**How the decision was made**")
            st.markdown(flow(json.loads(r[4]), r[2]), unsafe_allow_html=True)
            if r[2] != "APPROVE":
                st.text_area("Draft message (edit and copy, nothing is sent)",
                             draft(json.loads(r[3]), json.loads(r[4])), height=220, key=f"d{r[0]}")
            at = db.execute("select at from runs where id=?", (r[0],)).fetchone()[0]
            st.download_button("⬇️ Download audit report", report((*r, at)), file_name=f"audit_run_{r[0]}.html",
                               mime="text/html", key=f"a{r[0]}")
            if r[6]:
                st.write(f"Reviewed by {r[5]}: **{r[6]}**. {r[7]}")
            elif r[2] != "APPROVE":
                st.info("Review this invoice in the Exception queue.")

if page.endswith("Exception queue"):
    items = db.execute("select id,file,decision,fields,checks,review from active where decision!='APPROVE' order by id desc").fetchall()
    if not items:
        st.info("No exceptions. Everything processed so far was approved.")
    else:
        table = []
        for i in items:
            f, failed = json.loads(i[3]), [c for c in json.loads(i[4]) if not c["passed"]]
            high = i[2] == "REJECT" or any(c["check"] == "Bank details" for c in failed)
            table.append({"Run": i[0], "Invoice": f.get("invoice_no"), "Vendor": f.get("vendor"),
                          "Exception": ", ".join(c["check"] for c in failed), "Amount": money(f),
                          "Severity": "🔴 High" if high else "🟡 Medium", "Status": i[5] or "Waiting"})
        if st.checkbox("Show only those waiting for review"):
            table = [t for t in table if t["Status"] == "Waiting"]
        st.dataframe(table, hide_index=True, use_container_width=True)
        if table:
            rid = st.selectbox("Open an exception", [t["Run"] for t in table], format_func=lambda x: f"Run #{x}")
            i = next(x for x in items if x[0] == rid)
            f, checks = json.loads(i[3]), json.loads(i[4])
            card(i[2], checks)
            po = next((p for p in load("purchase_orders") if p["po_number"] == f.get("po_used")), None)
            if po:
                value = float(po["amount_incl_tax"])
                used = sum(float(x["total"] or 0) for x in load("past_invoices") + history(skip=rid)
                           if x["po_number"] == po["po_number"] and x["status"] == "approved")
                unit = po.get("currency") or "INR"
                mine = (f.get("inr_total") if unit == "INR" and f.get("inr_total") else f.get("total")) or 0
                over = mine - (value - used)
                st.markdown(f"**{po['po_number']} reconciliation**")
                for col, (name, amount) in zip(st.columns(4), [("PO value", value), ("Already approved", used),
                                               ("Remaining", value - used), ("This invoice", mine)]):
                    col.metric(name, f"{unit} {amount:,.0f}")
                if over > 0:
                    st.warning(f"This invoice exceeds the remaining balance by {unit} {over:,.0f}.")
            who = st.text_input("Your name", value=USER, disabled=AUTH, key=f"w{rid}")
            note = st.text_input("Comment", key=f"n{rid}")
            action = None
            duplicate = already_approved(f, rid) or any(c["check"] == "Not a duplicate" and not c["passed"] for c in checks)
            if duplicate:
                st.error("This is a duplicate, so it cannot be approved or edited. It can only be rejected or queried.")
            if LEVEL < 2:
                st.info("Only a Reviewer or Admin can decide on exceptions.")
            for col, (label, value) in zip(st.columns(3), [("Approve", "APPROVE"), ("Reject", "REJECT"), ("Ask for clarification", "CLARIFY")]):
                if col.button(label, key=f"{value}{rid}", use_container_width=True,
                              disabled=LEVEL < 2 or (duplicate and value == "APPROVE")):
                    action = value
            if action and who and note:
                db.execute("update runs set reviewer=?,review=?,comment=? where id=?", (who, action, note, rid))
                db.execute("insert into reviews values(?,?,?,?,?)", (rid, now(), who, action, note))
                db.commit()
                st.rerun()
            elif action:
                st.error("Add your name and a comment.")
            with st.expander("Correct the extracted fields and check again"):
                keys = ["vendor", "invoice_no", "date", "po_number", "currency", "subtotal", "tax", "total", "bank_account", "ifsc"]
                new = {k: st.text_input(LABELS[k], "" if f.get(k) is None else str(f[k]), key=f"c{k}{rid}") for k in keys}
                if st.button("Save and re-run checks", key=f"fix{rid}", disabled=LEVEL < 2 or duplicate):
                    fixed, bad = dict(f), []
                    for k in ("po_used", "po_currency", "fx_rate", "fx_date", "inr_total", "fx_source", "fx_retrieved"):
                        fixed.pop(k, None)
                    for k, v in new.items():
                        fixed[k] = v.strip() or None
                        if k in ("subtotal", "tax", "total") and fixed[k]:
                            try:
                                fixed[k] = float(fixed[k].replace(",", ""))
                            except ValueError:
                                bad.append(LABELS[k])
                    changed = [LABELS[k] for k in keys if new[k] != ("" if f.get(k) is None else str(f[k]))]
                    if bad or not who or not changed:
                        st.error("Enter your name above, change at least one field and use numbers for amounts.")
                    else:
                        out = decide(fixed, history(skip=rid))
                        for c in out["checks"]:
                            if c["check"] == "PO match" and c["passed"]:
                                fixed["po_used"] = c["detail"]
                        # a corrected invoice still needs a person to sign it off
                        verdict = "HOLD" if out["decision"] == "APPROVE" else out["decision"]
                        if out["decision"] == "APPROVE":
                            out["checks"].append({"check": "Manual correction", "passed": False, "severity": "HOLD",
                                                  "detail": "All checks pass after editing. A reviewer must approve."})
                        db.execute("update runs set fields=?,checks=?,decision=?,review=null,reviewer=null,comment=null where id=?",
                                   (json.dumps(fixed), json.dumps(out["checks"]), verdict, rid))
                        db.execute("insert into reviews values(?,?,?,?,?)", (rid, now(), who, "CORRECTED", ", ".join(changed)))
                        db.commit()
                        st.rerun()
            past = db.execute("select at,who,action,comment from reviews where run=?", (rid,)).fetchall()
            if past:
                st.markdown("**Decision history**")
                st.dataframe([dict(zip(["Time", "Reviewer", "Action", "Comment"], p)) for p in past], hide_index=True, use_container_width=True)

if page.endswith("PO reconciliation"):
    spent = load("past_invoices") + history()
    table, parts = [], []
    for p in load("purchase_orders"):
        amount = float(p["amount_incl_tax"])
        used = sum(float(x["total"] or 0) for x in spent
                   if x["po_number"] == p["po_number"] and x["status"] == "approved")
        table.append({"PO": p["po_number"], "Vendor": p["vendor"], "Currency": p.get("currency") or "INR", "PO value": amount,
                      "Approved so far": used, "Remaining": amount - used,
                      "Used": min(used / amount, 1.0)})
        parts += [{"PO": p["po_number"], "Part": "Approved", "%": 100 * used / amount, "o": 0},
                  {"PO": p["po_number"], "Part": "Remaining", "%": 100 * max(amount - used, 0) / amount, "o": 1}]
    st.markdown("**How much of each purchase order is used**")
    st.altair_chart(alt.Chart(pd.DataFrame(parts)).mark_bar().encode(
        y=alt.Y("PO:N", title=None), x=alt.X("%:Q", title="% of PO"), order="o:Q",
        color=alt.Color("Part:N", scale=alt.Scale(domain=["Approved", "Remaining"], range=["#027f7b", "#bbe5d3"]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["PO:N", "Part:N", "%:Q"]), use_container_width=True)
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Used": st.column_config.ProgressColumn("Used", min_value=0.0, max_value=1.0)})

def panel(col, title, chart=None, table=None):
    with col.container(border=True, key="card_" + "".join(c for c in title if c.isalnum())):
        st.markdown(f"**{title}**")
        if table is not None:
            st.dataframe(table, hide_index=True, use_container_width=True, height=220)
        else:
            st.altair_chart(chart.properties(height=220), use_container_width=True)

if page.endswith("Analytics"):
    st.markdown("""<style>.hero{display:none}.stApp{background:#f4f6fb}.block-container{padding-top:2.5rem!important}
    .block-container h2{font-size:1.5rem}.block-container p{font-size:.88rem}
    .kpi{background:#fff;border:1px solid #e5e7eb;border-top:4px solid;border-radius:8px;padding:8px 12px;min-height:92px}
    .kpi b{display:block;font-size:1.45rem;line-height:1.3}.kpi span{font-size:.75rem;color:#6b7280}
    .mx{width:100%;border-collapse:collapse;font-size:.8rem}.mx th{text-align:left;color:#6b7280;background:#f3f4f6;padding:6px;font-size:.7rem}
    .mx td{padding:6px;border-top:1px solid #eef0f3}.bar{display:inline-block;width:60px;height:5px;background:#eef0f3;border-radius:3px;margin-right:6px;vertical-align:middle}
    .bar i{display:block;height:5px;border-radius:3px}</style>""", unsafe_allow_html=True)
    head, f0, f1, f2 = st.columns([2, 1, 1, 1])
    period = f0.selectbox("Period", ["All time", "Last 30 days", "Last 90 days", "Last 365 days", "Custom range"])
    today = datetime.date.today()
    start, end = datetime.date.min, today
    if period.startswith("Last"):
        start = today - datetime.timedelta(days=int(period.split()[1]) - 1)
    elif period == "Custom range":
        picked_range = f0.date_input("Invoice date between", (today - datetime.timedelta(days=30), today))
        if len(picked_range) == 2:
            start, end = picked_range
    head.markdown("## Payables dashboard")
    with head.popover("🔗 Copy dashboard link"):
        base = str(getattr(st.context, "url", "") or "").split("?")[0]
        st.caption("Click the copy icon on the right of the link.")
        st.code(base + "?page=analytics", language=None)
    if not every:
        st.info("No runs yet. Process an invoice to see analytics.")
    else:
        full = pd.DataFrame([{"Run": r[0], "Vendor": json.loads(r[7]).get("vendor") or "Unknown",
                              "Category": category(json.loads(r[7])), "Status": STATUS[final(r)],
                              "Amount": rupees(json.loads(r[7])), "Invoice amount": money(json.loads(r[7])), "Day": str(json.loads(r[7]).get("date") or r[1])[:10]} for r in every])
        vendor = f1.selectbox("Vendor", ["All"] + sorted(full.Vendor.unique()))
        outcome = f2.selectbox("Outcome", ["All"] + sorted(full.Status.unique()))
        data = full[(full.Vendor == vendor if vendor != "All" else True) & (full.Vendor.notna())]
        data = data[(data.Day >= start.isoformat()) & (data.Day <= end.isoformat())]
        if outcome != "All":
            data = data[data.Status == outcome]
        chosen = [r for r in every if r[0] in set(data.Run)]
        if not chosen:
            st.info("No invoices match these filters.")
        else:
            open_ = data[data.Status != "Approved"]
            kpis = [("Invoices", len(data)), ("Total value", f"₹{data.Amount.sum():,.0f}"),
                    ("Approved value", f"₹{data[data.Status == 'Approved'].Amount.sum():,.0f}"),
                    ("Not approved", f"₹{open_.Amount.sum():,.0f}"),
                    ("No person needed", f"{sum(r[3] != 'HOLD' for r in chosen) / len(chosen):.0%}")]
            looks = [("#2563eb", "in this view"), ("#0f766e", "rupee equivalent"), ("#16a34a", "cleared to pay"),
                     ("#ea580c", "held or rejected"), ("#7c3aed", "decided by rules")]
            for col, (name, value), (color, note) in zip(st.columns(5), kpis, looks):
                col.markdown(f'<div class="kpi" style="border-top-color:{color}"><b style="color:{color}">{value}</b>{name}<br><span>{note}</span></div>',
                             unsafe_allow_html=True)
            st.write("")
            green = "#059669"
            c1, c2, c3 = st.columns(3)
            def cell(pct, color):
                return f'<span class="bar"><i style="width:{pct:.0f}%;background:{color}"></i></span><span style="color:{color}">{pct:.0f}%</span>'
            vendors = []
            for name, group in data.groupby("Vendor"):
                theirs = [r for r in chosen if r[0] in set(group.Run)]
                vendors.append({"Vendor": name, "N": len(group), "Value": group.Amount.sum(),
                                "Approved": 100 * (group.Status == "Approved").mean(),
                                "Exception": 100 * sum(r[3] != "APPROVE" for r in theirs) / len(theirs),
                                "Auto": 100 * sum(r[3] != "HOLD" for r in theirs) / len(theirs)})
            body = "".join(f"<tr><td>{html.escape(str(v['Vendor']))}</td><td>{v['N']}</td><td>₹{v['Value']:,.0f}</td>"
                           f"<td>{cell(v['Approved'], '#16a34a')}</td><td>{cell(v['Exception'], '#ea580c')}</td>"
                           f"<td>{cell(v['Auto'], '#2563eb')}</td></tr>" for v in sorted(vendors, key=lambda v: -v["Value"]))
            with st.container(border=True, key="card_matrix"):
                st.markdown("**Vendor performance matrix**")
                st.markdown('<table class="mx"><tr><th>VENDOR</th><th>N</th><th>VALUE</th><th>APPROVED</th><th>EXCEPTIONS</th>'
                            f'<th>NO PERSON NEEDED</th></tr>{body}</table>', unsafe_allow_html=True)
            donut = alt.Chart(data).mark_arc(innerRadius=38, outerRadius=62).encode(
                theta="count()", tooltip=["Status:N", "count()"],
                color=alt.Color("Status:N", scale=SCALE, legend=alt.Legend(orient="bottom", title=None, columns=2))
            ).properties(autosize=alt.AutoSizeParams(type="fit", contains="padding"), padding={"top": 10, "bottom": 10, "left": 10, "right": 10})
            panel(c1, "Invoices by outcome", donut)
            reasons = pd.DataFrame([c["check"] for r in chosen for c in json.loads(r[9]) if not c["passed"]], columns=["Check"])
            panel(c2, "Why invoices get stopped", alt.Chart(reasons if len(reasons) else pd.DataFrame({"Check": ["Nothing stopped yet"]})).mark_bar(cornerRadiusEnd=6).encode(
                color=alt.Color("Check:N", scale=alt.Scale(scheme="tableau10"), legend=None),
                y=alt.Y("Check:N", sort="-x", title=None, axis=alt.Axis(labelLimit=140)),
                x=alt.X("count()", title=None, axis=alt.Axis(tickMinStep=1))))
            panel(c3, "Value by vendor (₹)", alt.Chart(data).mark_bar(cornerRadiusEnd=6).encode(
                y=alt.Y("Vendor:N", title=None, axis=alt.Axis(labelLimit=130)),
                x=alt.X("sum(Amount):Q", title=None, axis=alt.Axis(format="~s")),
                color=alt.Color("Status:N", scale=SCALE, legend=None), tooltip=["Vendor", "Status", "sum(Amount):Q"]))
            c1, c2 = st.columns(2)
            order = [("Bank details", "Possible payment fraud"), ("Not a duplicate", "Duplicate payment"),
                     ("Approved vendor", "Unapproved vendor"), ("Within PO balance", "Over budget"),
                     ("Arithmetic", "Wrong total"), ("Currency", "Foreign currency"), ("Required fields", "Missing details"), ("PO match", "No clear PO"), ("Goods received", "Not delivered")]
            risk = []
            for r in chosen:
                failed = {c["check"] for c in json.loads(r[9]) if not c["passed"]}
                if final(r) != "APPROVE":
                    name = next((label for check, label in order if check in failed), "Other")
                    risk.append({"Risk": name, "₹": rupees(json.loads(r[7]))})
            panel(c1, "Value stopped, by main risk (₹)", alt.Chart(pd.DataFrame(risk, columns=["Risk", "₹"])).mark_bar(
                cornerRadiusEnd=6).encode(color=alt.Color("Risk:N", scale=alt.Scale(scheme="category10"), legend=None), y=alt.Y("Risk:N", sort="-x", title=None, axis=alt.Axis(labelLimit=170)),
                x=alt.X("sum(₹):Q", title=None, axis=alt.Axis(format="~s"))))
            cur_data = pd.DataFrame([{"Currency": "INR" if is_rupees(f.get("currency")) else f["currency"], "₹": rupees(f)}
                                     for f in (json.loads(r[7]) for r in chosen)])
            panel(st, "Invoice value by currency (rupee equivalent)", alt.Chart(cur_data).mark_bar(color="#059669", cornerRadiusEnd=6).encode(
                y=alt.Y("Currency:N", title=None, sort="-x"), x=alt.X("sum(₹):Q", title=None, axis=alt.Axis(format="~s"))))
            spent = load("past_invoices") + history()
            use = pd.DataFrame([{"PO": p["po_number"], "Used %": round(100 * sum(float(x["total"] or 0) for x in spent
                                 if x["po_number"] == p["po_number"] and x["status"] == "approved") / float(p["amount_incl_tax"]))}
                                for p in load("purchase_orders")])
            panel(c2, "PO utilisation (all invoices)", alt.Chart(use).mark_bar(cornerRadiusEnd=6).encode(
                y=alt.Y("PO:N", title=None), x=alt.X("Used %:Q", title="% used"), tooltip=["PO", "Used %"],
                color=alt.condition("datum['Used %'] >= 80", alt.value("#f59e0b"), alt.value("#059669"))))
            runs_ = pd.DataFrame([{"Vendor": json.loads(r[7]).get("vendor") or "Unknown", "Day": r[1][:10],
                                   "Exception": 100 * (r[3] != "APPROVE"), "Auto": 100 * (r[3] != "HOLD"),
                                   "Seconds": r[8]} for r in chosen])
            c1, c2, c3 = st.columns(3)
            panel(c1, "Exception rate by vendor (%)", alt.Chart(runs_).mark_bar(color="#ea580c", cornerRadiusEnd=6).encode(
                y=alt.Y("Vendor:N", title=None, axis=alt.Axis(labelLimit=120)), x=alt.X("mean(Exception):Q", title=None)))
            line = alt.Chart(runs_).mark_line(point=True, color="#2563eb").encode(x=alt.X("Day:N", title=None))
            panel(c2, "Decided without a person, by day (%)", line.encode(y=alt.Y("mean(Auto):Q", title=None)))
            panel(c3, "Average processing time, by day (s)", line.encode(y=alt.Y("mean(Seconds):Q", title=None)))
            c1, c2 = st.columns(2)
            bubbles = pd.DataFrame(vendors)
            with st.container(border=True, key="card_bubble"):
                st.markdown("**Exception rate vs automation, by vendor** (bubble size = invoices)")
                st.altair_chart(alt.Chart(bubbles).mark_circle(opacity=.8).encode(
                    x=alt.X("Exception:Q", title="Exceptions (%)", scale=alt.Scale(domain=[-5, 105])),
                    y=alt.Y("Auto:Q", title="No person needed (%)", scale=alt.Scale(domain=[-5, 110])),
                    size=alt.Size("N:Q", scale=alt.Scale(range=[150, 900]), legend=None),
                    color=alt.Color("Vendor:N", scale=alt.Scale(scheme="tableau10"), legend=alt.Legend(orient="right", title=None)),
                    tooltip=["Vendor", "N", "Exception", "Auto"]).properties(height=260), use_container_width=True)
            def failed(r, name):
                return any(c["check"] == name and not c["passed"] for c in json.loads(r[9]))
            def stats(col, key, title, items):
                with col.container(border=True, key=key):
                    st.markdown(f"**{title}**")
                    for slot, (name, value, note, color) in zip(st.columns(3), items):
                        slot.markdown(f'<div class="kpi" style="border-top-color:{color}"><b style="color:{color}">{value}</b>'
                                      f'{name}<br><span>{note}</span></div>', unsafe_allow_html=True)
                    st.write("")
            c1, c2 = st.columns(2)
            caught = []
            for label, check, color in [("Duplicates", "Not a duplicate", "#dc2626"), ("Bank changes", "Bank details", "#7c3aed"),
                                        ("Over budget", "Within PO balance", "#ea580c")]:
                hits = [r for r in chosen if failed(r, check)]
                caught.append((label, len(hits), f"₹{sum(rupees(json.loads(r[7])) for r in hits):,.0f} flagged", color))
            stats(c1, "card_risks", "Risks caught", caught)
            waiting = [r for r in chosen if r[3] != "APPROVE" and r[4] is None]
            reviewed = [r for r in chosen if r[4] in ("APPROVE", "REJECT")]
            oldest = min((r[1] for r in waiting), default=None)
            age = f"{(datetime.datetime.now() - datetime.datetime.fromisoformat(oldest)).total_seconds() / 3600:.1f} h" if oldest else "0 h"
            stats(c2, "card_workload", "Review workload", [
                ("Waiting", len(waiting), "held or rejected, not reviewed", "#ea580c"),
                ("Oldest wait", age, "since processing", "#2563eb"),
                ("Overrides", sum(r[4] != r[3] for r in reviewed), "reviewer changed the decision", "#0f766e")])
            path = pathlib.Path("scorecard_pack/scorecard.csv")
            if path.exists():
                t = pd.read_csv(path)
                st.caption(f"Tested on {len(t)} labelled invoices: {(t.got == t.expected).sum()} correct decisions, "
                           f"{((t.got == 'APPROVE') & (t.expected != 'APPROVE')).sum()} wrong approvals.")
            panel(st, "Needs attention: largest invoices not approved",
                  table=open_.nlargest(8, "Amount")[["Run", "Vendor", "Category", "Invoice amount", "Status"]])

final_status = [r[0] or r[1] for r in db.execute("select review, decision from active")]
waiting = db.execute("select count(*) from active where decision='HOLD' and review is null").fetchone()[0]
live.markdown("".join(
    f'<div style="display:flex;justify-content:space-between;color:#fff;padding:4px 0">{n}<b style="color:{c}">{v}</b></div>'
    for n, v, c in [("Pending reviews", waiting, "#fb923c"), ("Approved", final_status.count("APPROVE"), "#4ade80"),
                    ("Rejected", final_status.count("REJECT"), "#f87171")]), unsafe_allow_html=True)

# Dark theme: follows the app's own Settings menu. Emitted last so it wins over the light styles.
if getattr(getattr(st.context, "theme", None), "type", None) == "dark":
    st.markdown("""<style>
    .stApp{background:linear-gradient(180deg,#07181a 0%,#0b1114 55%)!important;color:#e6f2f1!important}
    .stApp p,.stApp label,.stApp li,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp small{color:#e6f2f1!important}
    [data-testid="stSidebar"]{background:#04211f!important;border-right:1px solid #134e4a}
    .hero{background:linear-gradient(120deg,#052e2b,#0f766e)!important}
    .hero h1,.hero p{color:#f0fdfa!important}
    .cap,[class*="st-key-card"],.kpi,[data-testid="stMetric"]{background:#10201f!important;color:#e6f2f1!important;box-shadow:0 4px 18px #0009!important}
    .cap{border-top-color:#2dd4bf!important}
    .kpi{border-color:#1f3b39;border-top-width:4px}.kpi span{color:#94a3b8!important}
    .pill{background:#0f3b38!important;color:#5eead4!important}.pill i{background:#14b8a6!important;color:#04211f!important}
    .mx th{background:#163130!important;color:#a7c4c2!important}.mx td{border-color:#1f3b39!important}.bar{background:#27403e!important}
    .APPROVE{background:#0f2e1c!important}.HOLD{background:#332708!important}.REJECT{background:#361414!important}
    [class*="st-key-mailrow_"]{background:#10201f!important;border-color:#2f5653!important}
    .card,.card h3{color:#f8fafc!important}
    [data-testid="stFileUploader"] section,.stTabs [role="tab"]{background:#10201f!important;border-color:#2dd4bf!important}
    .stButton button p,.stDownloadButton button p{color:#fff!important}
    [data-testid="stPopover"] button{background:#10201f!important;border-color:#2f5653!important}
    </style>""", unsafe_allow_html=True)
