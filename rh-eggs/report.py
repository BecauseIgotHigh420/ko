import json
results = json.load(open("results.json"))

LORE = {"golden-eagle","golden-eagle-qa","golden-eagle-latest","kringle-cf","oak","oak-cf-test",
        "minerva-staging","hermes","hermes-admin","harmonia","moneta","quorum","quorum-ui",
        "nummus","cami","underthehoodpod","thankyou","weareallinvestors","crumbs","skills",
        "tbx","unifi","roadshow","startinvesting","forensics"}

def snip(r):
    s = (r["snippet"] or "").replace("|","\\|").replace("\n"," ").strip()
    return s[:80] if s else ("(empty body)" if r["status"]=="200" else "—")

def egg(r):
    if r["status"]!="200": return False
    if r["size"] < 2048: return True
    if "text/plain" in r["ctype"].lower(): return True
    return False

eggs = sorted([r for r in results if egg(r)], key=lambda x:x["size"])
shells = sorted([r for r in results if r["status"]=="200" and not egg(r)], key=lambda x:-x["size"])
errs = [r for r in results if r["status"] not in ("200",)]

def row(r):
    final = r["final"]
    note = ""
    if final and final.rstrip("/") != r["url"].rstrip("/"):
        note = f" →{final.split('//')[-1][:40]}"
    return f"| {r['url']} | {r['status']}{note} | {r['size']}B | {snip(r)} |"

out = []
out.append("### Likely eggs (200, small/plain body)\n")
out.append("| URL | HTTP status | body-size | first-line snippet |")
out.append("|---|---|---|---|")
for r in eggs: out.append(row(r))

out.append("\n### App shells / redirects (200, full pages)\n")
out.append("| URL | HTTP status | body-size | note |")
out.append("|---|---|---|---|")
for r in shells: out.append(row(r))

# error breakdown
from collections import Counter
c = Counter(r["status"] for r in errs)
out.append(f"\n### Non-200 responses (gated / dead): {dict(c)}\n")

open("REPORT.md","w").write("\n".join(out))
print("\n".join(out))
print("\n\n=== LORE SUBDOMAINS IN TARGETS (leads) ===")
for r in results:
    h=r["host"].split(".")[0]
    if h in LORE:
        print(f"  {r['host']:40s} status={r['status']} size={r['size']}")
