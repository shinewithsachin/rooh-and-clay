"""
Builds app/data/pincodes.json.gz from India Post's "All India Pincode Directory" CSV.

    python scripts/build_pincodes.py path/to/pincode.csv

Source: India Post, published on data.gov.in (Government Open Data License - India).
Expected columns: CircleName, RegionName, DivisionName, OfficeName, Pincode, OfficeType,
Delivery, District, StateName, Latitude, Longitude.
"""

import collections
import csv
import gzip
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.india import canonical_state  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "app" / "data" / "pincodes.json.gz"
MAX_LOCALITIES = 8

# Postal districts that differ from the city name people write on an address.
CITY_OVERRIDES = {
    "BENGALURU URBAN": "Bengaluru",
    "MUMBAI SUBURBAN": "Mumbai",
    "KAMRUP METRO": "Guwahati",
    "LEH LADAKH": "Leh",
}

# Office-type codes ("Amba B.O (Alauli S.O)", "Aliganj SO South Delhi", "Chennai G.P.O."):
# keep only the place name in front of the first code.
OFFICE_CODE = re.compile(
    r"(?:\s+|(?<=\)))(?:D\.?S\.?O|[BSH]\.?\s?O|G\.?\s?P\.?\s?O|BO|SO|HO|GPO)\b\.?.*$"  # code anywhere (even glued after ")")
    r"|\s+P\.?\s?O\.?$",  # a trailing "PO" only
    re.IGNORECASE,
)
TEST_OFFICE = re.compile(r"^test\b", re.IGNORECASE)  # India Post's internal "TEST OFFICE" at PIN 999999
SMALL_WORDS = re.compile(r"(?<=\s)(And|Of|The|On)\b")
OFFICE_RANK = {"HO": 0, "PO": 1, "SO": 1, "BO": 2}


def tidy(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    if name.isupper() or name.islower():
        name = SMALL_WORDS.sub(lambda m: m.group(1).lower(), name.title())
    return name


def place_name(office: str) -> str:
    return tidy(OFFICE_CODE.sub("", office.strip()))


def city_for(district: str, state: str) -> str:
    key = district.strip().upper()
    if state == "Delhi":
        return "New Delhi" if key == "NEW DELHI" else "Delhi"
    return CITY_OVERRIDES.get(key) or tidy(district)


def main(csv_path: str) -> None:
    pins: dict[str, dict] = collections.defaultdict(
        lambda: {"states": collections.Counter(), "districts": collections.Counter(), "offices": {}}
    )
    unmapped = collections.Counter()
    with open(csv_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pin = row["Pincode"].strip()
            if not re.fullmatch(r"[1-9]\d{5}", pin) or TEST_OFFICE.match(row["OfficeName"].strip()):
                continue
            state = canonical_state(row["StateName"])
            if state is None:
                unmapped[row["StateName"]] += 1
                continue
            entry = pins[pin]
            entry["states"][state] += 1
            entry["districts"][row["District"].strip()] += 1
            office = place_name(row["OfficeName"])
            rank = OFFICE_RANK.get(row["OfficeType"].strip().upper(), 3) + (0 if row["Delivery"] == "Delivery" else 2)
            if office and (office not in entry["offices"] or rank < entry["offices"][office]):
                entry["offices"][office] = rank
    if unmapped:
        raise SystemExit(f"Unmapped state names (add them to app/india.py aliases): {dict(unmapped)}")

    states: list[str] = []
    districts: list[str] = []
    state_idx: dict[str, int] = {}
    district_idx: dict[str, int] = {}
    out_pins: dict[str, list] = {}
    for pin in sorted(pins):
        entry = pins[pin]
        pin_states = [s for s, _ in sorted(entry["states"].items(), key=lambda kv: (-kv[1], kv[0]))]
        district = sorted(entry["districts"].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        city = city_for(district, pin_states[0])
        for s in pin_states:
            if s not in state_idx:
                state_idx[s] = len(states)
                states.append(s)
        if city not in district_idx:
            district_idx[city] = len(districts)
            districts.append(city)
        localities = [o for o, _ in sorted(entry["offices"].items(), key=lambda kv: (kv[1], kv[0]))][:MAX_LOCALITIES]
        out_pins[pin] = [district_idx[city], [state_idx[s] for s in pin_states], localities]

    payload = {
        "source": "India Post All India Pincode Directory (data.gov.in, GODL-India)",
        "states": states,
        "districts": districts,
        "pins": out_pins,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with gzip.GzipFile(OUT, "wb", compresslevel=9, mtime=0) as gz:
        gz.write(raw)
    print(f"{len(out_pins)} PIN codes, {len(states)} states/UTs, {len(districts)} cities/districts")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB compressed, {len(raw) / 1024:.0f} KB raw)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
