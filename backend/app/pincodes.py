"""
PIN code lookup from the bundled India Post directory (app/data/pincodes.json.gz).

Everything is served from memory: no external API calls, so lookups take about a
millisecond, keep working if third-party services are down, and never share a
shopper's PIN code with anyone. Rebuild the data with scripts/build_pincodes.py.
"""

import gzip
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "pincodes.json.gz"
PIN_PATTERN = re.compile(r"^[1-9]\d{5}$")


@dataclass(frozen=True)
class PinInfo:
    pincode: str
    city: str  # the district name, the closest stable stand-in for "city" in postal data
    states: tuple[str, ...]  # nearly always one; a few border PIN codes span two
    localities: tuple[str, ...]  # post office areas within the PIN code

    @property
    def state(self) -> str:
        return self.states[0]


@cache
def _directory() -> dict:
    if not DATA_FILE.exists():
        return {"states": [], "districts": [], "pins": {}}
    with gzip.open(DATA_FILE, "rt", encoding="utf-8") as f:
        return json.load(f)


def lookup(pincode: str) -> PinInfo | None:
    """Returns what India Post knows about a PIN code, or None if it is unknown."""
    if not PIN_PATTERN.match(pincode):
        return None
    data = _directory()
    row = data["pins"].get(pincode)
    if row is None:
        return None
    district_idx, state_idxs, localities = row
    return PinInfo(
        pincode=pincode,
        city=data["districts"][district_idx],
        states=tuple(data["states"][i] for i in state_idxs),
        localities=tuple(localities),
    )


def directory_size() -> int:
    return len(_directory()["pins"])
