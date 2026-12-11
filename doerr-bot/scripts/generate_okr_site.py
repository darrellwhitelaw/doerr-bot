"""
OKR Site Generator

Builds a single, self-contained HTML page (no build step, no dependencies)
that holds a team's whole OKR program: quarter switcher, objective cards,
check-in log, end-of-quarter grading and the Doerr audit.

Usage:
    python scripts/generate_okr_site.py --config okrs.json --output okr-site/index.html

The page reads all its content from the config, so updating the site
each check-in is just: edit the JSON, run the script again.

Re-skinning: every colour, font and radius is a CSS design token
(--okr-*) at the top of assets/okr-site-template.html. Override any of
them per company with a "theme" object in the config, e.g.
    "theme": {"brand": "#0f2a1d", "accent": "#2f9e62", "font-sans": "Inter, sans-serif"}

Config shape (every field except quarters[].id/label is optional):
{
  "company_name": "Acme",
  "title": "Objectives & Key Results",
  "subtitle": "Company-level OKRs.",
  "footer_note": "Confidential",
  "checkin_cadence": "Monthly",            # or "Weekly"
  "checkin_blurb": "...",
  "default_quarter": "q3-2026",            # else: today's quarter, else the last one
  "theme": { "brand": "#1b2230", ... },
  "quarters": [
    {
      "id": "q3-2026", "label": "Q3 2026",
      "eyebrow": "Q3 2026 — July through September",
      "theme": "Prove the system works.",
      "badges": [{"dot": "yellow", "text": "In flight"}],   # omit to derive from the data
      "review": {"label": "Planning session", "sub": "Jul 1", "headline": "...",
                 "points": [{"bold": "Cut X. ", "text": "Why."}]},
      "objectives": [
        {"id": 1, "title": "...", "type": "Committed" | "Aspirational",
         "owner": "...", "support": "...", "isNew": false, "note": "Why this objective exists",
         "keyResults": [
           {"id": "1.1", "text": "...", "due": "Sep 30", "owner": "...",
            "start": "34%", "current": "48%", "target": "60%",
            "status": "green|yellow|red|done|partial|rolled|dropped|paused|planned",
            "rolledTo": "Q4", "stretch": false,
            "score": 0.8, "evidence": "..."}
         ]}
      ],
      "checkins": [{"month": "August 3", "note": "", "changed": [], "blockers": [], "actions": []}],
      "audit": {"subtitle": "...", "verdict": "...",
                "objectives": [{"id": 1, "title": "...", "meta": "Committed · Owner",
                                "intro": "...", "krs": [{"id": "1.1", "title": "...", "commentary": "..."}],
                                "flag": "..."}],
                "getsRight": [], "watch": [], "closing": "..."}
    }
  ]
}

The spreadsheet tracker's config (company_name / quarter / objectives with
"description", "due_date") is also accepted and becomes a one-quarter site.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "okr-site-template.html")

TOKEN_NAME = re.compile(r"^[a-z0-9-]+$")
TOKEN_VALUE_BAD = re.compile(r"[;{}<>]")


def quarter_id(label):
    m = re.match(r"\s*Q([1-4])\s*(\d{4})", label or "", re.I)
    return f"q{m.group(1)}-{m.group(2)}" if m else re.sub(r"[^a-z0-9]+", "-", (label or "quarter").lower()).strip("-")


def from_tracker_config(cfg):
    """Turn the spreadsheet tracker's config into the site's shape."""
    label = cfg.get("quarter", "This quarter")
    objectives = []
    for i, o in enumerate(cfg.get("objectives", []), 1):
        krs = []
        for j, k in enumerate(o.get("key_results", []), 1):
            krs.append({
                "id": f"{i}.{j}",
                "text": k.get("description") or k.get("text", ""),
                "due": k.get("due_date") or k.get("due"),
                "owner": k.get("owner"),
                "target": k.get("target"),
                "start": k.get("start"),
                "current": k.get("current"),
                "status": k.get("status", "planned"),
            })
        objectives.append({
            "id": i, "title": o.get("title", ""), "type": o.get("type", "Committed"),
            "owner": o.get("owner"), "support": o.get("support"), "note": o.get("note"),
            "keyResults": krs,
        })
    eyebrow = f"{label} — {cfg['date_range']}" if cfg.get("date_range") else label
    return {
        "company_name": cfg.get("company_name"),
        "theme": cfg.get("theme"),
        "quarters": [{"id": quarter_id(label), "label": label, "eyebrow": eyebrow, "objectives": objectives}],
    }


def normalize(cfg):
    if "quarters" not in cfg and "objectives" in cfg:
        cfg = from_tracker_config(cfg)
    quarters = cfg.get("quarters") or []
    if not quarters:
        sys.exit("Config has no quarters.")
    for q in quarters:
        if not q.get("label"):
            sys.exit("Every quarter needs a label, e.g. \"Q3 2026\".")
        q.setdefault("id", quarter_id(q["label"]))
        for o in q.get("objectives", []):
            for k in o.get("keyResults", []):
                if isinstance(k.get("score"), str):
                    try:
                        k["score"] = float(k["score"])
                    except ValueError:
                        k.pop("score")
    return cfg


def theme_css(theme):
    if not theme:
        return ""
    lines = []
    for name, value in theme.items():
        name = name[6:] if name.startswith("--okr-") else name.lstrip("-")
        if not TOKEN_NAME.match(name) or TOKEN_VALUE_BAD.search(str(value)):
            print(f"Skipping theme token {name!r}: invalid name or value", file=sys.stderr)
            continue
        lines.append(f"  --okr-{name}: {value};")
    return ":root {\n" + "\n".join(lines) + "\n}" if lines else ""


def build(cfg):
    with open(TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    title = f"{cfg['company_name']} OKRs" if cfg.get("company_name") else "OKRs"
    data = json.dumps(cfg, ensure_ascii=False, indent=1).replace("</", "<\\/")
    html = html.replace("{{TITLE}}", title.replace("&", "&amp;").replace("<", "&lt;"))
    html = html.replace("/* {{THEME_OVERRIDES}} */", theme_css(cfg.get("theme")))
    html = html.replace("{{DATA}}", data)
    return html


def main():
    ap = argparse.ArgumentParser(description="Build a self-contained OKR site from a JSON config.")
    ap.add_argument("--config", required=True, help="Path to the OKR config JSON")
    ap.add_argument("--output", required=True, help="Where to write the HTML file (e.g. okr-site/index.html)")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = normalize(json.load(f))
    out = build(cfg)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(out)
    n_q = len(cfg["quarters"])
    n_o = sum(len(q.get("objectives", [])) for q in cfg["quarters"])
    print(f"OKR site written to {args.output} ({n_q} quarter{'s' if n_q != 1 else ''}, {n_o} objectives)")


if __name__ == "__main__":
    main()
