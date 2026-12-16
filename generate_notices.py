import json
from pathlib import Path
import pymupdf

OUT = Path("samples_v0")
OUT.mkdir(exist_ok=True)

SAMPLES = [
    {
        "notice_id": "notice_001",
        "order_number": "CDSCO/SYN/2026/001",
        "source_type": "order",
        "api": "Carbimazole",
        "adverse_reaction": "Agranulocytosis",
        "scope": {"route": "oral", "dosage_form": "tablet"},
        "action_phrase": "update package insert to include Agranulocytosis within 30 days",
        "text": (
            "CDSCO Safety Order (Ref: CDSCO/SYN/2026/001, 17 Feb 2026)\n"
            "All manufacturers of oral Carbimazole tablets are directed to update "
            "package inserts to include Agranulocytosis as a serious adverse reaction within 30 days."
        ),
    },
    {
        "notice_id": "notice_002",
        "order_number": "PVPI/SYN/2026/002",
        "source_type": "safety_alert",
        "api": "Vancomycin",
        "adverse_reaction": "DRESS syndrome",
        "scope": {"route": "unknown", "dosage_form": "unknown"},
        "action_phrase": "monitor patients for DRESS and report suspected ADRs to PvPI",
        "text": (
            "IPC-PvPI Safety Alert (Ref: PVPI/SYN/2026/002, 02 Mar 2026)\n"
            "Healthcare professionals are alerted to monitor patients receiving Vancomycin "
            "for DRESS syndrome and report suspected ADRs to PvPI."
        ),
    },
    {
        "notice_id": "notice_003",
        "order_number": "CDSCO/SYN/2026/003",
        "source_type": "recommendation",
        "api": "Azithromycin",
        "adverse_reaction": "QT prolongation",
        "scope": {"route": "oral", "dosage_form": "tablet"},
        "action_phrase": "add QT prolongation to the warnings section of prescribing information",
        "text": (
            "CDSCO Recommendation (Ref: CDSCO/SYN/2026/003, 10 Mar 2026)\n"
            "Manufacturers of oral Azithromycin tablets are recommended to add "
            "QT prolongation to the warnings section of prescribing information."
        ),
    },
    {
        "notice_id": "notice_004",
        "order_number": "CDSCO/SYN/2026/004",
        "source_type": "other",
        "api": None,
        "adverse_reaction": None,
        "scope": {"route": "unknown", "dosage_form": "unknown"},
        "action_phrase": None,
        "text": (
            "CDSCO Circular (Ref: CDSCO/SYN/2026/004, 15 Mar 2026)\n"
            "Stakeholders are reminded to renew expiring Digital Signature Certificates "
            "on the SUGAM portal 15 days before expiry. No product action is required."
        ),
    },
]

for item in SAMPLES:
    stem = item["notice_id"]
    text = item["text"]
    label = {k: v for k, v in item.items() if k != "text"}

    (OUT / f"{stem}.txt").write_text(text + "\n", encoding="utf-8")
    (OUT / f"{stem}.json").write_text(json.dumps(label, indent=2) + "\n", encoding="utf-8")

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text, fontsize=11)
    doc.save(OUT / f"{stem}.pdf")
    doc.close()

print(f"Created {len(SAMPLES)} samples in {OUT}/")