"""Command-line demo of the full pipeline on the synthetic example data and the demo packs.

    python -m nutriliser.demo [--out out/]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .pipeline import load_workspace, run

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", default=str(ROOT / "examples"))
    ap.add_argument("--packs", default=str(ROOT / "examples" / "packs" / "demo"))
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    ws = load_workspace(Path(a.examples), Path(a.packs))
    rep = run(ws)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "plan.geojson").write_text(json.dumps(rep.pop("geojson"), indent=1))
    (out / "report.json").write_text(json.dumps(rep, indent=1, default=str))

    print(f"Rule pack {rep['rule_pack']}  model pack {rep['model_pack']}")
    for pid, p in rep["parcels"].items():
        print(f"\n{pid}  {p['crop']}  planned {p['planned_n_kg_ha']:.0f} kg N/ha  ({p['basis']})")
        for c in p["season_checks"]:
            print(f"   [{c['outcome']}] {c['message']}")
        for line in p["plan"]:
            flag = "; ".join(f"[{c['outcome']}] {c['message']}" for c in line["checks"]) or "ok"
            print(f"   plan {line['window_start']}..{line['window_end']} {line['n_kg_ha']} kg N/ha: {flag}; "
                  f"suitable days {line['suitable_days'][:3]}")
        for r in p["records"]:
            for c in r["checks"]:
                print(f"   record {r['applied_on']} {r['fertiliser']}: [{c['outcome']}] {c['message']}"
                      + (f"  (rule status: {c['rule_status']})" if c["rule_id"] != "-" else ""))
        som = p["som_projection_pct"]
        print(f"   SOM in 10 years: {som['straw_removed'][-1]}% (straw removed) vs "
              f"{som['straw_incorporated_plus_manure'][-1]}% (straw + manure)")
    for c in rep["holding_checks"]:
        print(f"\nHolding: [{c['outcome']}] {c['message']}")
    print("\nAccess decisions:", [(d["allow"], d["reason"]) for d in rep["access"]])
    print(f"Ledger entries: {rep['ledger_entries']}, intact: {rep['ledger_intact']}")
    print(f"Wrote {out/'plan.geojson'} and {out/'report.json'}")


if __name__ == "__main__":
    main()
