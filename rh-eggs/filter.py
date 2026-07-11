import re

infra = set("""api cdn cache edge ns dns mx smtp imap pop mail webmail owa exchange relay
autoconfig autodiscover git gitlab jenkins ci cd deploy docker registry grafana kibana
prometheus nagios monitor monitoring log logs kafka redis mongo mysql postgres db database
rabbitmq proxy lb gateway auth oauth sso login connect graphql rest ws node health sandbox
stage staging stg prod preprod qa dev test demo beta alpha lab poc preview prototype""".split())

kept, dropped = [], []
for line in open("candidates.txt"):
    host = line.strip()
    if not host or not host.endswith("robinhood.com"):
        continue
    first = host.split(".")[0]
    # normalize: strip trailing digits/hyphens for matching? keep exact first-label match on infra words
    # also treat labels that are infra word + digits (e.g. ns1) as infra
    base = re.sub(r'[-_]?\d+$', '', first)
    if first in infra or base in infra:
        dropped.append(host)
    else:
        kept.append(host)

with open("targets.txt","w") as f:
    f.write("\n".join(kept)+"\n")

print(f"kept {len(kept)}, dropped {len(dropped)}")
print("--- KEPT ---")
print("\n".join(kept))
