"""Exports 2020-2024 season data from the warehouse view to docs/data.js for the website.
Run from the project root:  python -m src.export_site_data
"""
import json
import pandas as pd
from src.db import engine
from src.config import PROJECT_ROOT

df = pd.read_sql("SELECT * FROM vw_tableau_main WHERE year BETWEEN 2020 AND 2024", engine)
df["race_date"] = df["race_date"].astype(str)
out = {"seasons": {}}

for year, g in df.groupby("year"):
    drivers = [{"name": n, "team": d["constructor_name"].mode()[0],
                "points": float(d["points"].sum()),
                "wins": int((d["finish_position"] == 1).sum()),
                "podiums": int((d["finish_position"] <= 3).sum()),
                "races": int(len(d))} for n, d in g.groupby("driver_name")]
    drivers.sort(key=lambda r: -r["points"])

    teams = [{"name": n, "points": float(d["points"].sum()),
              "wins": int((d["finish_position"] == 1).sum())} for n, d in g.groupby("constructor_name")]
    teams.sort(key=lambda r: -r["points"])

    races = []
    for (rnd, rname), r in g.groupby(["round", "race_name"]):
        r = r.sort_values("finish_position")
        top = r.head(3)
        races.append({"round": int(rnd), "name": rname, "circuit": r["circuit_name"].iloc[0],
                      "country": r["circuit_country"].iloc[0], "date": r["race_date"].iloc[0],
                      "podium": [{"driver": a, "team": b} for a, b in zip(top["driver_name"], top["constructor_name"])]})
    races.sort(key=lambda r: r["round"])

    pivot = g.pivot_table(index="round", columns="driver_name", values="points", aggfunc="sum").fillna(0).cumsum()
    keep = [d["name"] for d in drivers[:8]]
    prog = {n: [round(float(v), 1) for v in pivot[n]] for n in keep}

    out["seasons"][str(year)] = {"drivers": drivers, "teams": teams, "races": races, "progression": prog}

path = PROJECT_ROOT / "docs" / "data.js"
path.write_text("window.F1=" + json.dumps(out, ensure_ascii=False) + ";", encoding="utf-8")
print(f"Wrote {path}")
