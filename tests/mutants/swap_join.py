"""HJOIN li, ri, lk, rk becomes HJOIN ri, li, rk, lk: same pairs, different order."""
from _common import run, sub_all

run(lambda text, schema: sub_all(
    text, r"^(\s*)(HJOIN|NLJOIN)(\s+)(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)", r"\1\2\3\5, \4, \7, \6"))
