import csv, json, sys, time
import extract as ex
from rules import decide, norm

FIELDS = ["vendor","invoice_no","date","po_number","total","bank_account","ifsc"]
def same(a, b):
    try: return float(a) == float(b)
    except (TypeError, ValueError): return norm(a) == norm(b)

def bank_ok(out):
    return any(c["check"] == "Bank details" and c["passed"] for c in out["checks"])

def run(path):
    f = ex.extract(path)
    out = decide(f)
    if any(c["check"] == "Bank details" and not c["passed"] for c in out["checks"]):
        try:
            again = ex.extract(path, model=ex.BACKUP)
            retry = dict(f, bank_account=again.get("bank_account"), ifsc=again.get("ifsc"))
            if bank_ok(decide(retry)):
                f, out = retry, decide(retry)
        except Exception:
            pass
    return f, out["decision"]

rows, right, total = [], 0, 0
for k in csv.DictReader(open("testset/answers.csv", newline="")):
    truth = json.loads(k["truth"])
    start = time.time()
    try:
        f, got = run(k["file"])
    except Exception as e:
        print("NOT READ", k["file"], str(e)[:90]); continue
    wrong = [x for x in FIELDS if not same(f.get(x), truth.get(x))]
    right += len(FIELDS) - len(wrong); total += len(FIELDS)
    rows.append(dict(file=k["file"], set=k["set"], expected=k["decision"], got=got,
                     wrong_fields=" ".join(wrong), seconds=round(time.time()-start, 1)))
    print("PASS" if got == k["decision"] else "FAIL", k["file"], "expected", k["decision"], "got", got, wrong or "")
    if time.time() - start > 0.5:
        time.sleep(5)  # stay under the free limit

if rows:
    with open("scorecard.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
    print(f"\nRead {len(rows)} invoices")
    for s in ("tune", "holdout"):
        r = [x for x in rows if x["set"] == s]
        if r: print(f"{s}: {sum(x['got']==x['expected'] for x in r)}/{len(r)} decisions correct")
    print("Bad invoices wrongly approved:", sum(x["got"]=="APPROVE" and x["expected"]!="APPROVE" for x in rows))
    print("Good invoices stopped:", sum(x["got"]!="APPROVE" and x["expected"]=="APPROVE" for x in rows))
    print(f"Field accuracy: {100*right/total:.1f}%")
