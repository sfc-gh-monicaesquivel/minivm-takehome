"""Make the optimized program fail at run time (an undefined register in OUT)."""
from _common import run, sub_all

run(lambda text, schema: sub_all(text, r"^(\s*OUT\s+)", r"\1__undefined_register, "))
