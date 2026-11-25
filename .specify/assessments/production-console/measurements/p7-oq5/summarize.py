import glob
import json
import statistics as st
import sys


def median_of(rows, field):
    return st.median(x[field] for x in rows)


pattern = sys.argv[1] if len(sys.argv) > 1 else "results*.jsonl"
rows = [json.loads(line) for f in sorted(glob.glob(pattern)) for line in open(f)]
by = {}
for r in rows:
    i = r["inner"] or {}
    if "t0" not in i:
        continue
    k = (r["runtime"], r["repo"])
    by.setdefault(k, []).append(
        dict(
            wall=r["wall_s"],
            clone=i["t1"] - i["t0"],
            install=i["t2"] - i["t1"],
            test=i["t3"] - i["t2"],
            summary=i["summary"],
        )
    )
rts = sorted({k[0] for k in by})
repos = sorted({k[1] for k in by})
print("| repo | runtime | n | wall | clone | install | test | test result |")
print("|---|---|---|---|---|---|---|---|")
for repo in repos:
    for rt in rts:
        v = by.get((rt, repo))
        if not v:
            continue
        res = sorted({x["summary"].split(" in ")[0] for x in v})
        print(
            f"| {repo} | {rt} | {len(v)} | {median_of(v, 'wall'):.1f} | "
            f"{median_of(v, 'clone'):.2f} | {median_of(v, 'install'):.1f} | "
            f"{median_of(v, 'test'):.2f} | {'; '.join(res)} |"
        )
if len(rts) > 1:
    base = "runc"
    for rt in rts:
        if rt == base:
            continue
        for f in ("wall", "install", "test"):
            ratios = [
                st.median(x[f] for x in by[(rt, r)]) / st.median(x[f] for x in by[(base, r)])
                for r in repos
                if (rt, r) in by and (base, r) in by
            ]
            if ratios:
                per_repo = ", ".join(f"{x:.2f}" for x in ratios)
                print(
                    f"{rt}/{base} {f}: median ratio {st.median(ratios):.2f} (per repo {per_repo})"
                )
