"""Download the HHS OCR breach reports (Under Investigation + Archive) and build hhs_breaches.csv.

Run by .github/workflows/refresh-data.yml on GitHub's servers (no laptop needed), or locally:
    pip install requests && python scripts/fetch_hhs.py

Cleaning rules (documented for the project):
  1. Export both portal lists as CSV, unchanged -> HHS_raw_archive_export.csv, HHS_raw_under_investigation_export.csv
  2. Keep reports with Breach Submission Date from 2020-01-01 to 2025-12-31
  3. Combine the two lists (archive first), drop exact duplicates across the 8 data fields
  4. Drop the free-text Web Description column, add a List column, sort by submission date
"""
import csv
import hashlib
import io
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://ocrportal.hhs.gov/ocr/breach/"
ROOT = Path(__file__).resolve().parent.parent
HEADER = ["Name of Covered Entity", "State", "Covered Entity Type", "Individuals Affected",
          "Breach Submission Date", "Type of Breach", "Location of Breached Information",
          "Business Associate Present", "List"]


def view_state(text):
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', text) or \
        re.search(r'javax\.faces\.ViewState:0"><!\[CDATA\[([^\]]+)\]\]>', text)
    return m.group(1) if m else None


def download():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (UT Dallas course project; HHS breach data refresh)"
    front = s.get(BASE + "breach_frontpage.jsf", timeout=60).text
    link = re.search(r"\{'(ocrForm:j_idt\d+)':'ocrForm:j_idt\d+'\},''\);return false\">\s*View HIPAA Breach Reports", front)
    if not link:
        sys.exit("Could not find the 'View HIPAA Breach Reports' link on the HHS front page.")
    page = s.post(BASE + "breach_frontpage.jsf", timeout=60, data={
        "ocrForm": "ocrForm", link.group(1): link.group(1), "javax.faces.ViewState": view_state(front)}).text
    vs = view_state(page)
    tabs = re.search(r"(ocrForm:j_idt\d+):archiveTab", page)
    csv_link = re.search(r"\{'(ocrForm:j_idt\d+)':'ocrForm:j_idt\d+'\},''\);return false\"><img[^>]*csv\.png", page)
    if not (vs and tabs and csv_link):
        sys.exit("HHS report page layout changed: could not find the tabs or the CSV export button.")
    tv, csv_id = tabs.group(1), csv_link.group(1)

    def export(index, tab):
        nonlocal vs
        ajax = s.post(BASE + "breach_report_hip.jsf", timeout=120,
                      headers={"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"},
                      data={"javax.faces.partial.ajax": "true", "javax.faces.source": tv,
                            "javax.faces.partial.execute": tv,
                            "javax.faces.partial.render": "ocrForm:breachReports ocrForm:results",
                            "javax.faces.behavior.event": "tabChange", "javax.faces.partial.event": "tabChange",
                            f"{tv}_newTab": f"{tv}:{tab}", f"{tv}_tabindex": str(index), "ocrForm": "ocrForm",
                            f"{tv}_activeIndex": str(index), "ocrForm:reportResultTable_rppDD": "100",
                            "ocrForm:reportResultTable_rowExpansionState": "", "javax.faces.ViewState": vs}).text
        vs = view_state(ajax) or vs
        r = s.post(BASE + "breach_report_hip.jsf", timeout=300, data={
            "ocrForm": "ocrForm", f"{tv}_activeIndex": str(index), "ocrForm:reportResultTable_rppDD": "100",
            "ocrForm:reportResultTable_rowExpansionState": "", csv_id: csv_id, "javax.faces.ViewState": vs})
        r.encoding = "utf-8"
        if "text/csv" not in r.headers.get("content-type", ""):
            sys.exit(f"Export of {tab} did not return a CSV file.")
        return r.text

    archive = export(1, "archiveTab")
    current = export(0, "underInvestigationTab")
    return archive, current


def rows_of(text):
    return [r for r in csv.reader(io.StringIO(text, newline="")) if len(r) >= 8][1:]


def build(archive_text, current_text):
    def prep(rows, label):
        out = []
        for r in rows:
            m, d, y = r[4].split("/")
            date = f"{y}-{m}-{d}"
            if "2020-01-01" <= date <= "2025-12-31":
                out.append([r[0], r[1], r[2], str(int(r[3])), date, r[5], r[6], r[7], label])
        return out

    combined = prep(rows_of(archive_text), "Archive") + prep(rows_of(current_text), "Under Investigation")
    seen, kept = set(), []
    for r in combined:
        key = tuple(r[:8])
        if key not in seen:
            seen.add(key)
            kept.append(r)
    kept.sort(key=lambda r: r[4])  # Python's sort is stable: ties keep archive-then-current order

    def esc(v):
        return '"' + v.replace('"', '""') + '"' if re.search(r'[",\n\r]', v) else v

    return "\n".join(",".join(esc(v) for v in r) for r in [HEADER] + kept) + "\n", len(combined), len(kept)


def main():
    if len(sys.argv) == 3:  # offline: python fetch_hhs.py archive.csv current.csv
        archive, current = (Path(p).read_text(encoding="utf-8") for p in sys.argv[1:3])
    else:
        archive, current = download()
        (ROOT / "HHS_raw_archive_export.csv").write_text(archive, encoding="utf-8", newline="")
        (ROOT / "HHS_raw_under_investigation_export.csv").write_text(current, encoding="utf-8", newline="")
    clean, n_in_range, n_kept = build(archive, current)
    (ROOT / "hhs_breaches.csv").write_text(clean, encoding="utf-8", newline="")
    note = (f"HHS OCR breach portal export: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC\n"
            f"Archive reports: {len(rows_of(archive))}\nUnder Investigation reports: {len(rows_of(current))}\n"
            f"Submitted 2020-2025 (both lists): {n_in_range}\nAfter removing exact duplicates: {n_kept}\n"
            f"hhs_breaches.csv sha256: {hashlib.sha256(clean.encode('utf-8')).hexdigest()}\n")
    (ROOT / "data_snapshot.txt").write_text(note, encoding="utf-8")
    print(note)


if __name__ == "__main__":
    main()
