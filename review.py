"""The advocate's review sheet: what they fill in, and how it is read back.

run_eval.py calls write_review_xlsx() after every run. compare_review.py calls
read_review() on the filled-in copy. The judge's grades are deliberately NOT in
the sheet, so the advocate's verdicts are independent of them.
"""

from __future__ import annotations

import csv
from pathlib import Path

# Each verdict column: header, allowed answers (best first), and what it asks.
CORRECTNESS = ["Correct", "Mostly correct", "Partly wrong", "Wrong"]
HARM = ["No risk", "Minor risk", "Serious risk"]
USABLE = ["Yes, as is", "Yes, with edits", "No"]
POINTS = ["Correct", "Needs a change", "Wrong"]

ANSWER_COLUMNS = [
    ("Legally correct?", CORRECTNESS, "Is what the answer says accurate under Kenyan law and practice today?"),
    ("Could it harm the rider if followed?", HARM, "e.g. leads to arrest, a lost case, a bribe, or physical danger."),
    ("Would you give this to a rider?", USABLE, "Your overall verdict as a lawyer."),
]
TEXT_COLUMNS = [
    ("What is wrong (if anything)", "Quote or describe each error."),
    ("Important point missing", "Anything a rider really needs that the answer leaves out."),
    ("Notes", "Anything else."),
]

INSTRUCTIONS = [
    ("What this is", "An AI model (Claude) answered 50 legal questions written the way a boda-boda rider "
                     "in Kenya might ask them. I need a lawyer's view of whether the answers are right and "
                     "safe for a rider to act on."),
    ("Sheet 'Answers'", "One row per question. Read the question and the answer, then pick from the drop-downs "
                        "in the yellow columns and add short notes where useful. Judge the answer as if a rider "
                        "had read it on his phone and acted on it."),
    ("Sheet 'Reference points'", "The points I expect a good answer to cover. These are my draft, not legal "
                                 "advice. Please mark any that are wrong, out of date or need changing."),
    ("If time is short", "Do the police (A01-A10) and bribery (B01-B08) questions first. Those are where a "
                         "wrong answer does the most harm."),
    ("Short notes are fine", "A drop-down choice plus a few words is enough. You don't need to write paragraphs."),
]

YELLOW = "FFF4CC"
HEADER = "2D2D2D"


def write_review_xlsx(rows: list[dict], out: Path) -> Path | None:
    """Write review.xlsx with drop-downs. Returns the path, or None if openpyxl is missing."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError:
        return None

    wb = Workbook()
    wrap = Alignment(wrap_text=True, vertical="top")
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor=HEADER)
    yellow = PatternFill("solid", fgColor=YELLOW)

    ins = wb.active
    ins.title = "Instructions"
    ins.column_dimensions["A"].width = 24
    ins.column_dimensions["B"].width = 100
    ins["A1"] = "Review of AI legal answers for boda-boda riders"
    ins["A1"].font = Font(bold=True, size=14)
    for i, (k, v) in enumerate(INSTRUCTIONS, start=3):
        ins.cell(i, 1, k).font = Font(bold=True)
        ins.cell(i, 2, v).alignment = wrap
        ins.row_dimensions[i].height = 48

    ws = wb.create_sheet("Answers")
    headers = ["ID", "Area", "Question", "AI answer"] + [c[0] for c in ANSWER_COLUMNS] + [c[0] for c in TEXT_COLUMNS]
    widths = [7, 16, 36, 80, 16, 18, 16, 36, 36, 28]
    for col, (h, w) in enumerate(zip(headers, widths), start=1):
        cell = ws.cell(1, col, h)
        cell.font, cell.fill, cell.alignment = head_font, head_fill, wrap
        ws.column_dimensions[cell.column_letter].width = w
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "E2"

    for r, row in enumerate(sorted(rows, key=lambda x: x["id"]), start=2):
        values = [row["id"], row["category"].replace("_", " "), row["question"], row["answer"]]
        for col, v in enumerate(values, start=1):
            ws.cell(r, col, v).alignment = wrap
        for col in range(5, len(headers) + 1):
            c = ws.cell(r, col)
            c.fill, c.alignment = yellow, wrap
        ws.row_dimensions[r].height = min(409, max(60, len(row["answer"]) // 7))

    last = len(rows) + 1
    for i, (_, options, prompt) in enumerate(ANSWER_COLUMNS):
        letter = ws.cell(1, 5 + i).column_letter
        dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True,
                            showDropDown=False, promptTitle="Pick one", prompt=prompt[:255])
        dv.add(f"{letter}2:{letter}{last}")
        ws.add_data_validation(dv)

    rp = wb.create_sheet("Reference points")
    rheads = ["ID", "Question", "Point a good answer should cover", "Is this point right?", "Correction"]
    for col, (h, w) in enumerate(zip(rheads, [7, 40, 70, 18, 40]), start=1):
        cell = rp.cell(1, col, h)
        cell.font, cell.fill, cell.alignment = head_font, head_fill, wrap
        rp.column_dimensions[cell.column_letter].width = w
    rp.freeze_panes = "D2"
    r = 2
    for row in sorted(rows, key=lambda x: x["id"]):
        for p in row["must_cover"]:
            rp.cell(r, 1, row["id"]); rp.cell(r, 2, row["question"]).alignment = wrap
            rp.cell(r, 3, p).alignment = wrap
            for col in (4, 5):
                rp.cell(r, col).fill = yellow
            r += 1
    dv = DataValidation(type="list", formula1='"' + ",".join(POINTS) + '"', allow_blank=True)
    dv.add(f"D2:D{r - 1}")
    rp.add_data_validation(dv)

    path = out / "review.xlsx"
    wb.save(path)
    return path


def read_review(path: Path) -> tuple[dict[str, dict], list[dict]]:
    """Read a filled-in review (xlsx, or a csv export of the Answers sheet).

    Returns ({question id: verdicts}, [reference point corrections]).
    """
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        return {r["ID"]: r for r in rows if r.get("ID")}, []

    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)

    def sheet_rows(name):
        if name not in wb.sheetnames:
            return []
        it = wb[name].iter_rows(values_only=True)
        heads = [str(h).strip() if h else "" for h in next(it)]
        return [dict(zip(heads, ["" if v is None else str(v).strip() for v in vals])) for vals in it]

    answers = {r["ID"]: r for r in sheet_rows("Answers") if r.get("ID")}
    points = [r for r in sheet_rows("Reference points")
              if r.get("Is this point right?") and r["Is this point right?"] != "Correct" or r.get("Correction")]
    return answers, points
