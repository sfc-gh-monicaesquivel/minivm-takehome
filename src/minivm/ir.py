"""Minimal MiniVM program parser and printer.

Operands are kept as raw text; helpers classify them. This is enough for the
evaluator's instrumentation and for the optimizer passes built on top of it.
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional

KEYWORDS = {"NULL", "TRUE", "FALSE", "ASC", "DESC", "NF", "NL", "NULLEQ"}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INT = re.compile(r"^-?\d+$")
_NUM = re.compile(r"^-?\d+\.\d+$|^-?\d+\.$|^-?\.\d+$")
_DATE = re.compile(r"^#\d{4}-\d{2}-\d{2}#$")
_COLREF = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")


class ParseError(Exception):
    pass


@dataclass
class Instr:
    op: str                      # upper-cased opcode
    args: List[str]              # raw operand text, stripped
    line: int = 0
    comment: str = ""
    extra: dict = field(default_factory=dict)

    def render(self) -> str:
        text = self.op if not self.args else f"{self.op} {', '.join(self.args)}"
        return text


def _strip_comment(line: str):
    if "'" not in line:                     # fast path: no string literal
        body, _, comment = line.partition(";")
        return body, comment
    in_str = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "'":
            if in_str and i + 1 < len(line) and line[i + 1] == "'":
                i += 2
                continue
            in_str = not in_str
        elif ch == ";" and not in_str:
            return line[:i], line[i + 1:]
        i += 1
    return line, ""


def _split_operands(text: str, lineno: int) -> List[str]:
    if "'" not in text:                     # fast path: no string literal
        out = [o.strip() for o in text.split(",")]
        if any(o == "" for o in out):
            raise ParseError(f"line {lineno}: empty operand")
        return out
    out, cur, in_str, i = [], [], False, 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            if in_str and i + 1 < len(text) and text[i + 1] == "'":
                cur.append("''")
                i += 2
                continue
            in_str = not in_str
        if ch == "," and not in_str:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    if in_str:
        raise ParseError(f"line {lineno}: unterminated string")
    out.append("".join(cur).strip())
    if any(o == "" for o in out):
        raise ParseError(f"line {lineno}: empty operand")
    return out


def parse(text: str) -> List[Instr]:
    prog = []
    for n, raw in enumerate(text.splitlines(), 1):
        body, comment = _strip_comment(raw)
        body = body.strip()
        if not body:
            continue
        parts = body.split(None, 1)
        op = parts[0].upper()
        args = _split_operands(parts[1], n) if len(parts) > 1 else []
        prog.append(Instr(op, args, n, comment.strip()))
    return prog


def render(prog: List[Instr]) -> str:
    return "\n".join(i.render() for i in prog) + "\n"


# ---- operand classification -------------------------------------------------

def is_register(tok: str) -> bool:
    return bool(_IDENT.match(tok)) and tok.upper() not in KEYWORDS


def is_colref(tok: str) -> bool:
    return bool(_COLREF.match(tok))


def literal_type(tok: str) -> Optional[str]:
    """Type of a literal operand, 'NULL' for NULL, or None if not a literal."""
    u = tok.upper()
    if tok.startswith("'"):
        return "STR"
    if _DATE.match(tok):
        return "DATE"
    if u == "NULL":
        return "NULL"
    if u in ("TRUE", "FALSE"):
        return "BOOL"
    if _INT.match(tok):
        return "INT"
    if _NUM.match(tok):
        return "NUM"
    return None


def sort_key(tok: str):
    """'r1 ASC NF' -> ('r1', 'ASC', 'NF')."""
    parts = tok.split()
    if len(parts) != 3:
        raise ParseError(f"bad sort key: {tok!r}")
    return parts[0], parts[1].upper(), parts[2].upper()


# ---- operand roles ----------------------------------------------------------

JOIN_OPS = {"NLJOIN", "HJOIN"}
SORT_OPS = {"SORT", "TOPK"}


def dests(ins: Instr) -> List[str]:
    if ins.op == "OUT":
        return []
    if ins.op in JOIN_OPS:
        return ins.args[:2]
    return ins.args[:1]


def sources(ins: Instr) -> List[str]:
    """Registers read by the instruction."""
    if ins.op == "OUT":
        cand = ins.args
    elif ins.op in JOIN_OPS:
        cand = ins.args[2:4]
    elif ins.op == "SORT":
        cand = [sort_key(a)[0] for a in ins.args[1:]]
    elif ins.op == "TOPK":
        cand = [sort_key(a)[0] for a in ins.args[2:]]
    elif ins.op == "LOAD":
        cand = []
    else:
        cand = ins.args[1:]
    return [c for c in cand if is_register(c)]
