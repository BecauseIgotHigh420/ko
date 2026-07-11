import json
results = json.load(open("results.json"))

def is_egg(r):
    if r["status"] != "200": return False
    ct = r["ctype"].lower()
    # small body
    if r["size"] < 2048: return True
    # plain text content types
    if "text/plain" in ct: return True
    return False

eggs = [r for r in results if is_egg(r)]
big200 = [r for r in results if r["status"]=="200" and not is_egg(r)]

print("=== LIKELY EGGS (200, small/plain body) ===")
for r in sorted(eggs, key=lambda x:x["size"]):
    print(f"\n{r['url']}  [{r['status']}] size={r['size']} ct={r['ctype']}")
    print(f"  final: {r['final']}")
    print(f"  snippet: {r['snippet'][:200]}")

print("\n\n=== OTHER 200s (full app shells / big bodies) ===")
for r in big200:
    print(f"{r['url']}  size={r['size']} ct={r['ctype']}  final={r['final']}")
