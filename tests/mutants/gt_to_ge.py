"""Move comparison boundaries: GT becomes GE and LT becomes LE."""
import re
from _common import run

run(lambda text, schema: re.sub(
    r"^(\s*)(GT|LT)(\s)",
    lambda m: m.group(1) + {"GT": "GE", "LT": "LE"}[m.group(2).upper()] + m.group(3),
    text, flags=re.I | re.M))
