"""Flip NULL placement (NF <-> NL) in every sort key."""
import re
from _common import run

run(lambda text, schema: re.sub(
    r"\b(ASC|DESC)\s+(NF|NL)\b",
    lambda m: f"{m.group(1)} {'NL' if m.group(2).upper() == 'NF' else 'NF'}", text, flags=re.I))
