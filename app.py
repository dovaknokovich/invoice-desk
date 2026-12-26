import json, os, pathlib, sqlite3, datetime, html
import pypdfium2 as pdfium
import streamlit as st
import extract as ex
from rules import decide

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
</style>""", unsafe_allow_html=True)

HEAD = {"APPROVE": "✅ Approved for payment", "HOLD": "⏸️ Held for review", "REJECT": "⛔ Rejected"}
LABELS = {"vendor": "Vendor", "invoice_no": "Invoice number", "date": "Invoice date", "po_number": "PO on invoice",
          "po_used": "PO matched", "subtotal": "Amount before tax", "tax": "Tax", "total": "Total",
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

def details(fields):
    rows = [{"Field": v, "Value": f"{fields[k]:,.2f}" if isinstance(fields[k], (int, float)) else str(fields[k])}
            for k, v in LABELS.items() if fields.get(k) is not None]
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)

db = sqlite3.connect("runs.db")
db.execute("""create table if not exists runs(id integer primary key, at text, file text,
    decision text, fields text, checks text, reviewer text, review text, comment text)""")

STEPS = ["Required fields", "Approved vendor", "Not a duplicate", "Bank details",
         "Arithmetic", "PO match", "Within PO balance"]

def flow(checks, decision):
    done = {c["check"]: c for c in checks}
    lines = ['digraph { rankdir=TB; bgcolor="white"; node [shape=box, style="rounded,filled", fontname="Helvetica"];',
             'start [label="Invoice PDF", fillcolor="#e8eefc"]; read [label="AI reads the fields", fillcolor="#e8eefc"]; start -> read;']
    prev = "read"
    steps = STEPS if "Reading" not in done else ["Reading"]
    for i, name in enumerate(steps):
        c = done.get(name)
        if c is None:
            color, note = "#eeeeee", "not run"
        elif c["passed"]:
            color, note = "#d5f0d5", "passed"
        else:
            color = "#f8d0d0" if c["severity"] == "REJECT" else "#fdebb5"
            note = "failed: " + c["severity"]
        lines.append(f's{i} [label="{name}\\n{note}", fillcolor="{color}"]; {prev} -> s{i};')
        prev = f"s{i}"
    end = {"APPROVE": "#7fd07f", "HOLD": "#ffd45c", "REJECT": "#f08080"}[decision]
    lines.append(f'out [label="{decision}", fillcolor="{end}"]; {prev} -> out;')
    if decision == "HOLD":
        lines.append('human [label="Reviewer approves or rejects", fillcolor="#e8eefc"]; out -> human;')
    return "\n".join(lines + ["}"])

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
        details(fields)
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
        st.write(f"**3. Decision: {out['decision']}**")
        st.graphviz_chart(flow(out["checks"], out["decision"]))
        box.update(label="Done", state="complete", expanded=True)
    return fields, out

st.markdown('<div class="hero"><h1>🧾 Invoice Desk</h1><p>AI reads the invoice. Fixed rules decide. '
            'People handle the exceptions.</p></div>', unsafe_allow_html=True)
run_tab, detail_tab, dash_tab = st.tabs(["Upload and run", "Invoice detail", "Dashboard"])

with run_tab:
    ups = st.file_uploader("Invoice PDFs", type="pdf", accept_multiple_files=True)
    if ups and st.button("Process invoices", type="primary"):
        pathlib.Path("uploads").mkdir(exist_ok=True)
        bar = st.progress(0.0)
        for i, up in enumerate(ups, 1):
            path = pathlib.Path("uploads") / pathlib.Path(up.name).name
            path.write_bytes(up.getvalue())
            st.subheader(up.name)
            fields, out = process(str(path))
            db.execute("insert into runs(at,file,decision,fields,checks) values(?,?,?,?,?)",
                       (datetime.datetime.now().isoformat(" ", "seconds"), str(path), out["decision"],
                        json.dumps(fields), json.dumps(out["checks"])))
            db.commit()
            card(out["decision"], out["checks"])
            bar.progress(i / len(ups), f"{i} of {len(ups)} processed")

with detail_tab:
    runs = db.execute("select id,file,decision,fields,checks,reviewer,review,comment from runs order by id desc").fetchall()
    if not runs:
        st.info("Process an invoice first.")
    else:
        r = st.selectbox("Run", runs, format_func=lambda r: f"#{r[0]} {pathlib.Path(r[1]).name} ({r[2]})")
        left, right = st.columns(2)
        with left:
            try:
                st.image(pdfium.PdfDocument(r[1])[0].render(scale=1.5).to_pil())
            except Exception:
                st.caption("Preview unavailable")
        with right:
            card(r[2], json.loads(r[4]))
            details(json.loads(r[3]))
            st.markdown("**How the decision was made**")
            st.graphviz_chart(flow(json.loads(r[4]), r[2]))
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
    cols = st.columns(5)
    cols[0].metric("Invoices", len(rows))
    for col, d, name in zip(cols[1:4], ["APPROVE", "HOLD", "REJECT"], ["Approved", "Held", "Rejected"]):
        col.metric(name, sum(r[3] == d for r in rows))
    cols[4].metric("Value not approved", f"₹{stopped:,.0f}")
    icon = {"APPROVE": "🟢 Approve", "HOLD": "🟡 Hold", "REJECT": "🔴 Reject", None: ""}
    st.dataframe([{"Run": r[0], "Time": r[1], "File": pathlib.Path(r[2]).name,
                   "Vendor": json.loads(r[7]).get("vendor"), "Amount (₹)": json.loads(r[7]).get("total"),
                   "System": icon[r[3]], "Reviewer decision": icon[r[4]], "Reviewer": r[5], "Comment": r[6]} for r in rows],
                 hide_index=True, use_container_width=True)
    if st.checkbox("I want to clear all runs") and st.button("Reset demo data"):
        db.execute("delete from runs")
        db.commit()
        st.rerun()
