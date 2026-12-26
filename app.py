import json, os, pathlib, re, sqlite3, datetime, html, threading
import pypdfium2 as pdfium
import streamlit as st
import extract as ex
from rules import decide, load
import pandas as pd
import io, textwrap, docx
from PIL import Image, ImageOps
from reportlab.pdfgen import canvas

st.set_page_config(page_title="Invoice Desk", layout="wide")
try:
    for k in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if k in st.secrets:
            os.environ[k] = st.secrets[k]
except Exception:
    pass

st.markdown("""<style>
.block-container{max-width:1150px;padding-top:3rem}
.hero{background:linear-gradient(120deg,#14213d,#2b4c7e);color:#fff;padding:22px 28px;border-radius:14px;margin-bottom:14px}
.hero h1{color:#fff;margin:0;padding:0;font-size:2rem}.hero p{margin:6px 0 0;opacity:.85}
.card{border-radius:12px;padding:16px 20px;margin:8px 0;border-left:8px solid;color:#1c1c1c}
.card h3{margin:0 0 4px;padding:0;color:#1c1c1c}
.APPROVE{background:#e7f6e7;border-color:#2e9e44}.HOLD{background:#fff4d6;border-color:#e0a100}.REJECT{background:#fde8e8;border-color:#d13b3b}
[data-testid="stMetric"]{border:1px solid #8884;border-radius:12px;padding:12px 16px}
.stApp{background:linear-gradient(180deg,#eef2ff 0%,#fdf4ff 45%,#fff 100%);color:#1c1c1c}
[data-testid="stHeader"]{background:transparent}
.stApp p,.stApp label,.stApp li,.stApp h2,.stApp h3{color:#1c1c1c}
.hero{background:linear-gradient(120deg,#4f46e5,#9333ea 55%,#ec4899);box-shadow:0 10px 28px #7c3aed44}
.hero p{color:#fff!important}
.stTabs [role="tab"]{background:#fff;border-radius:999px;padding:6px 18px;margin-right:6px;border:1px solid #c7d2fe}
.stTabs [role="tab"][aria-selected="true"]{background:#4f46e5}
.stTabs [role="tab"][aria-selected="true"] p{color:#fff}
.stButton button,.stDownloadButton button{background:linear-gradient(90deg,#4f46e5,#9333ea);border:0;border-radius:10px;font-weight:600}
.stApp .stButton button p,.stApp .stDownloadButton button p{color:#fff}
[data-testid="stFileUploader"] section{background:#fff;border:2px dashed #818cf8;border-radius:14px}
[data-testid="stSidebar"]{background:#1e1b4b}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] li,[data-testid="stSidebar"] h3{color:#eef2ff}
.tile{border-radius:14px;padding:14px 16px;color:#fff;box-shadow:0 6px 16px #0002}
.tile b{display:block;font-size:1.6rem}
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("""### How a decision is made
🟢 **Approve**: every check passes

🟡 **Hold**: a person must look

- Missing details or wrong totals
- Bank details differ
- No clear PO, or over its balance

🔴 **Reject**: must not be paid

- Vendor not approved
- Duplicate invoice""")

HEAD = {"APPROVE": "✅ Approved for payment", "HOLD": "⏸️ Held for review", "REJECT": "⛔ Rejected"}
LABELS = {"vendor": "Vendor", "invoice_no": "Invoice number", "date": "Invoice date", "po_number": "PO on invoice",
          "po_used": "PO matched", "category": "Expense category", "subtotal": "Amount before tax", "tax": "Tax", "total": "Total",
          "bank_account": "Bank account", "ifsc": "IFSC"}
NEXT = {"Required fields": "Ask the vendor for a corrected invoice with all details.",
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
    if key in ("po_used", "category"):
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
    rows = [{"Field": v, "Value": f"{fields[k]:,.2f}" if isinstance(fields[k], (int, float)) else str(fields[k]),
             "Reliability": status(k, fields[k], path)}
            for k, v in LABELS.items() if fields.get(k) is not None]
    missing = [LABELS[k] for k in ("vendor", "invoice_no", "date", "total", "bank_account", "ifsc") if not fields.get(k)]
    rows += [{"Field": m, "Value": "", "Reliability": "🔴 Missing"} for m in missing]
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)

db = sqlite3.connect("runs.db")
db.execute("""create table if not exists runs(id integer primary key, at text, file text,
    decision text, fields text, checks text, reviewer text, review text, comment text)""")

STEPS = ["Required fields", "Approved vendor", "Not a duplicate", "Bank details",
         "Arithmetic", "PO match", "Within PO balance"]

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
    asks = {"Not a duplicate": "our records show this invoice was already received",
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

def history():
    rows = db.execute("select decision, review, fields from runs").fetchall()
    out = []
    for decision, review, fields in rows:
        f = json.loads(fields)
        if (review or decision) == "APPROVE":
            out.append({"vendor": f.get("vendor"), "invoice_no": f.get("invoice_no"),
                        "po_number": f.get("po_used"), "total": f.get("total"), "status": "approved"})
    return out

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
        if any(c["check"] == "Bank details" and not c["passed"] for c in out["checks"]):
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

st.markdown('<div class="hero"><h1>🧾 Invoice Desk</h1><p>AI reads the invoice. Fixed rules decide. '
            'People handle the exceptions.</p></div>', unsafe_allow_html=True)
run_tab, detail_tab, dash_tab = st.tabs(["Upload and run", "Invoice detail", "Dashboard"])

with run_tab:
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

    st.markdown("**No PDF handy? Try a sample invoice**")
    samples = [("Clean", "01_clean"), ("Over PO", "02_po_overrun"), ("Duplicate scan", "03_duplicate_scan"),
               ("No PO", "04_no_po"), ("Bank changed", "05_bank_changed"), ("Unapproved", "06_unapproved")]
    for col, (label, name) in zip(st.columns(len(samples)), samples):
        if col.button(label, key=name, use_container_width=True):
            paths = [pathlib.Path("invoices") / f"{name}.pdf"]

    if paths:
        bar = st.progress(0.0)
        for i, path in enumerate(paths, 1):
            st.subheader(path.name)
            fields, out = process(str(path))
            db.execute("insert into runs(at,file,decision,fields,checks) values(?,?,?,?,?)",
                       (datetime.datetime.now().isoformat(" ", "seconds"), str(path), out["decision"],
                        json.dumps(fields), json.dumps(out["checks"])))
            db.commit()
            card(out["decision"], out["checks"])
            bar.progress(i / len(paths), f"{i} of {len(paths)} processed")

with detail_tab:
    runs = db.execute("select id,file,decision,fields,checks,reviewer,review,comment from runs order by id desc").fetchall()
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
            elif r[2] == "HOLD" and r[3] != "{}":
                who = st.text_input("Your name", key=f"w{r[0]}")
                note = st.text_input("Reason", key=f"n{r[0]}")
                a, b = st.columns(2)
                choice = "APPROVE" if a.button("Approve") else "REJECT" if b.button("Reject") else None
                if choice and who and note:
                    db.execute("update runs set reviewer=?,review=?,comment=? where id=?", (who, choice, note, r[0]))
                    db.commit()
                    st.rerun()
                elif choice:
                    st.error("Add your name and a reason.")

with dash_tab:
    rows = db.execute("select id,at,file,decision,review,reviewer,comment,fields from runs order by id desc").fetchall()
    if not rows:
        st.info("No runs yet. Process an invoice to see it here.")
    stopped = sum(json.loads(r[7]).get("total") or 0 for r in rows if (r[4] or r[3]) != "APPROVE")
    tiles = [("Invoices", len(rows), "#4f46e5")]
    tiles += [(n, sum(r[3] == d for r in rows), c) for d, n, c in
              [("APPROVE", "Approved", "#15803d"), ("HOLD", "Held", "#b45309"), ("REJECT", "Rejected", "#b91c1c")]]
    tiles.append(("Value not approved", f"₹{stopped:,.0f}", "#9333ea"))
    for col, (name, value, color) in zip(st.columns(5), tiles):
        col.markdown(f'<div class="tile" style="background:{color}">{name}<b>{value}</b></div>', unsafe_allow_html=True)
    st.write("")
    icon = {"APPROVE": "🟢 Approve", "HOLD": "🟡 Hold", "REJECT": "🔴 Reject", None: ""}
    st.dataframe([{"Run": r[0], "Time": r[1], "File": pathlib.Path(r[2]).name,
                   "Vendor": json.loads(r[7]).get("vendor"), "Category": category(json.loads(r[7])), "Amount (₹)": json.loads(r[7]).get("total"),
                   "System": icon[r[3]], "Reviewer decision": icon[r[4]], "Reviewer": r[5], "Comment": r[6]} for r in rows],
                 hide_index=True, use_container_width=True)
    if rows:
        st.subheader("Spend insights")
        paid = [json.loads(r[7]) for r in rows if (r[4] or r[3]) == "APPROVE"]
        left, right = st.columns(2)
        for col, title, pick in [(left, "Approved spend by vendor", lambda f: f.get("vendor")),
                                 (right, "Approved spend by category", category)]:
            col.markdown(f"**{title}**")
            if paid:
                data = pd.DataFrame([{"name": pick(f) or "Unknown", "₹": f.get("total") or 0} for f in paid])
                col.bar_chart(data.groupby("name")["₹"].sum())
            else:
                col.caption("Nothing approved yet.")
        reasons = [c["check"] for (checks,) in db.execute("select checks from runs")
                   for c in json.loads(checks) if not c["passed"]]
        if reasons:
            st.markdown("**Why invoices get stopped** (failed checks)")
            st.bar_chart(pd.Series(reasons).value_counts())

    st.subheader("Purchase order balances")
    spent = load("past_invoices") + history()
    table = []
    for p in load("purchase_orders"):
        amount = float(p["amount_incl_tax"])
        used = sum(float(x["total"] or 0) for x in spent
                   if x["po_number"] == p["po_number"] and x["status"] == "approved")
        table.append({"PO": p["po_number"], "Vendor": p["vendor"], "PO value (₹)": amount,
                      "Approved so far (₹)": used, "Remaining (₹)": amount - used,
                      "Used": min(used / amount, 1.0)})
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Used": st.column_config.ProgressColumn("Used", min_value=0.0, max_value=1.0)})

    if st.checkbox("I want to clear all runs") and st.button("Reset demo data"):
        db.execute("delete from runs")
        db.commit()
        st.rerun()
