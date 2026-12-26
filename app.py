import json, os, pathlib, sqlite3, datetime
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

db = sqlite3.connect("runs.db")
db.execute("""create table if not exists runs(id integer primary key, at text, file text,
    decision text, fields text, checks text, reviewer text, review text, comment text)""")
COLOR = {"APPROVE": st.success, "HOLD": st.warning, "REJECT": st.error}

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
        st.json(fields, expanded=False)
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
        box.update(label="Done", state="complete", expanded=True)
    return fields, out

st.title("Invoice Desk")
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
            reasons = [c["detail"] for c in out["checks"] if not c["passed"]]
            COLOR[out["decision"]](f"{out['decision']}: " + ("; ".join(reasons) or "All checks passed"))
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
            COLOR[r[2]](r[2])
            for c in json.loads(r[4]):
                st.write(("✅ " if c["passed"] else "❌ ") + f"**{c['check']}**: {c['detail']}")
            st.json(json.loads(r[3]), expanded=False)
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
    cols = st.columns(3)
    for col, d in zip(cols, ["APPROVE", "HOLD", "REJECT"]):
        col.metric(d, sum(r[3] == d for r in rows))
    st.dataframe([{"Run": r[0], "Time": r[1], "File": pathlib.Path(r[2]).name,
                   "Vendor": json.loads(r[7]).get("vendor"), "Amount": json.loads(r[7]).get("total"),
                   "System": r[3], "Reviewer decision": r[4], "Reviewer": r[5], "Comment": r[6]} for r in rows],
                 hide_index=True)
    if st.checkbox("I want to clear all runs") and st.button("Reset demo data"):
        db.execute("delete from runs")
        db.commit()
        st.rerun()
