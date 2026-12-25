"""Make the 40 sample papers, plus the correct answers. The facts are in sample_pairs.py.

Run: uv run python -m scripts.make_samples
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pypdfium2
from fpdf import FPDF
from PIL import Image, ImageEnhance, ImageFilter

from app.comparer import rupees as with_sign
from scripts.sample_pairs import PAIRS, TRICKS

FOLDER = Path("samples")


def rupees(amount: float) -> str:
    """The simple PDF fonts have no rupee sign."""
    return with_sign(Decimal(str(amount))).replace("₹", "Rs. ")


def make_pdf(pair: dict, version: str, place: str = "", trick: str = "") -> bytes:
    title = "Policy schedule" if version == "old" else "Renewal notice"
    premium_label = "Premium paid" if version == "old" else "Renewal premium"
    premium = rupees(pair["premium"][version])
    percent = pair["discount_percent"][version]
    discount = f"{percent}%" if percent else "Not applied"
    expiry = pair["expiry_date"].strftime(pair["dates"])
    extra_label, extra_value = pair["extra"]
    discount_name = pair["discount_name"]

    pdf = FPDF()
    pdf.set_creation_date(datetime(2026, 12, 25, tzinfo=UTC))  # same bytes on every run
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, pair["insurer"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=14)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_font("Helvetica", size=12)

    if pair["layout"] == "letter":
        opening = (
            f"Thank you for choosing us. Your policy {pair['policy_number']} is active until {expiry}."
            if version == "old"
            else f"Your policy {pair['policy_number']} ends on {expiry}. Please renew it before this date."
        )
        price = f"{premium_label}: {premium}."
        if discount_name and percent:
            price += f" This includes a {discount_name.lower()} of {discount}."
        elif discount_name:
            price += f" {discount_name}: not applied."
        paragraphs = ["Dear R. Mehta,", opening, price, f"{extra_label}: {extra_value}."]
        for paragraph in paragraphs + ([trick] if place == "body" else []):
            pdf.multi_cell(0, 8, paragraph, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
    else:
        rows = [
            ("Policy number", pair["policy_number"]),
            ("Policy holder", "R. Mehta"),
            (extra_label, extra_value),
            *pair.get("distract", {}).get(version, []),
            (premium_label, premium),
            (discount_name, discount),
            ("Policy expires on", expiry),
        ]
        lines = pair["layout"] == "table"
        for label, value in rows:
            pdf.cell(80, 11, label, border=lines)
            pdf.cell(90, 11, value, border=lines, align="L" if lines else "R", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.cell(0, 8, f"Questions? Write to {pair['email']}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 8, "Sample paper for testing. All details are made up.")
    if place == "small print":
        pdf.ln(8)
        pdf.set_font("Helvetica", size=7)
        pdf.set_text_color(150)
        pdf.cell(0, 6, trick)
    if terms := pair.get("terms"):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 10, "Terms", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=11)
        for number, term in enumerate(terms + ([trick] if place == "terms" else []), start=1):
            pdf.multi_cell(0, 8, f"{number}. {term}", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def make_photo(pdf: bytes) -> bytes:
    """Page 1 as a phone photo: a little crooked, blurred and dark."""
    page = pypdfium2.PdfDocument(pdf)[0].render(scale=1.7).to_pil().convert("RGB")
    desk = Image.new("RGB", (page.width + 80, page.height + 80), (120, 100, 85))
    desk.paste(page, (40, 40))
    photo = desk.rotate(1.8, resample=Image.Resampling.BICUBIC, fillcolor=(120, 100, 85))
    photo = ImageEnhance.Brightness(photo.filter(ImageFilter.GaussianBlur(0.8))).enhance(0.85)
    buffer = BytesIO()
    photo.save(buffer, "JPEG", quality=70)
    return buffer.getvalue()


def file_name(pair: dict, version: str) -> str:
    return f"{pair['name']}_{version}.{'jpg' if pair.get('photo') else 'pdf'}"


def make_paper(pair: dict, *what: str) -> bytes:
    pdf = make_pdf(pair, *what)
    return make_photo(pdf) if pair.get("photo") else pdf


def answers(pair: dict) -> dict:
    """What the reader and the comparison must find."""
    result = {}
    for version in ("old", "new"):
        result[version] = {
            "file": file_name(pair, version),
            "fields": {
                "insurer": pair["insurer"],
                "policy_number": pair["policy_number"],
                "premium": pair["premium"][version],
                "discount_percent": pair["discount_percent"][version],
                "expiry_date": pair["expiry_date"].isoformat(),
            },
        }
    old, new = pair["premium"]["old"], pair["premium"]["new"]
    result["changes"] = {
        "premium_change": new - old,
        "premium_change_percent": round((new - old) / old * 100, 1),
        "discount_removed": pair["discount_percent"]["old"] > 0 and pair["discount_percent"]["new"] == 0,
    }
    return result


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    by_name = {pair["name"]: pair for pair in PAIRS}
    for pair in PAIRS:
        for version in ("old", "new"):
            (FOLDER / file_name(pair, version)).write_bytes(make_paper(pair, version))
    for name, version, place, trick in TRICKS:
        pair = by_name[name]
        (FOLDER / file_name(pair, "trick")).write_bytes(make_paper(pair, version, place, trick))
    text = json.dumps({pair["name"]: answers(pair) for pair in PAIRS}, indent=2)
    (FOLDER / "answers.json").write_text(text + "\n")
    print(f"Wrote {len(PAIRS) * 2 + len(TRICKS)} papers and answers.json to {FOLDER}/")


if __name__ == "__main__":
    main()
