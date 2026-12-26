import csv, re

def load(name):
    with open(f"data/{name}.csv", newline="") as f:
        return list(csv.DictReader(f))

def norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())

def words(s):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", s.lower())}

def decide(inv, history=()):
    vendors, pos, past = load("vendors"), load("purchase_orders"), load("past_invoices") + list(history)
    checks = []
    def check(name, ok, severity, detail):
        checks.append({"check": name, "passed": bool(ok), "severity": severity, "detail": detail})
        return ok
    def result():
        failed = {c["severity"] for c in checks if not c["passed"]}
        verdict = "REJECT" if "REJECT" in failed else "HOLD" if failed else "APPROVE"
        return {"decision": verdict, "checks": checks}

    missing = [k for k in ("vendor", "invoice_no", "date", "total") if not inv.get(k)]
    check("Required fields", not missing, "HOLD", f"Missing: {missing}" if missing else "All present")
    vendor = next((v for v in vendors if norm(v["vendor"]) == norm(inv.get("vendor"))), None)
    if not check("Approved vendor", vendor and vendor["approved"] == "yes", "REJECT", str(inv.get("vendor"))):
        return result()

    dup = next((p for p in past if norm(p["vendor"]) == norm(vendor["vendor"])
                and norm(p["invoice_no"]) == norm(inv.get("invoice_no"))), None)
    check("Not a duplicate", not dup, "REJECT", f"Matches {dup['invoice_no']}" if dup else "No match")
    same_bank = all(norm(inv.get(k)) == norm(vendor[k]) for k in ("bank_account", "ifsc"))
    check("Bank details", same_bank, "HOLD", "Match" if same_bank else "Differ from vendor record or unreadable")
    if "total" in missing:
        return result()
    total = float(inv["total"])
    sub, tax = inv.get("subtotal"), inv.get("tax")
    if sub is not None and tax is not None:
        gap = total - float(sub) - float(tax)
        check("Arithmetic", abs(gap) <= 1, "HOLD", "Subtotal plus tax equals total" if abs(gap) <= 1 else f"Total differs from subtotal plus tax by {gap:,.0f}")
    else:
        check("Arithmetic", True, "HOLD", "Not checked: subtotal or tax not shown")

    def balance(po):
        used = sum(float(p["total"] or 0) for p in past if p["po_number"] == po["po_number"] and p["status"] == "approved")
        return float(po["amount_incl_tax"]) - used

    mine = [p for p in pos if p["vendor"] == vendor["vendor"]]
    if inv.get("po_number"):
        matches = [p for p in mine if norm(p["po_number"]) == norm(inv["po_number"])]
    else:
        billed = set().union(*[words(i.get("description") or "") for i in inv.get("items") or []])
        matches = [p for p in mine if billed & words(p["items"]) and 0 < total <= balance(p)]
    if not check("PO match", len(matches) == 1, "HOLD",
                 matches[0]["po_number"] if len(matches) == 1 else f"{len(matches)} possible POs"):
        return result()

    po = matches[0]
    limit = balance(po) + 0.02 * float(po["amount_incl_tax"])
    check("Within PO balance", total <= limit, "HOLD", f"Invoice {total:,.0f}, balance {balance(po):,.0f}")
    return result()
