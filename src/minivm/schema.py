"""Schema loader: tables, column types, constraints and stats."""
import json

class Schema:
    def __init__(self, path: str):
        with open(path) as f:
            raw = json.load(f)
        self.tables = {}
        for tname, tobj in raw.items():
            self.tables[tname.lower()] = Table(tname, tobj)

    def __getitem__(self, key):
        return self.tables[key.lower()]

    def __contains__(self, key):
        return key.lower() in self.tables


class Table:
    def __init__(self, name: str, obj: dict):
        self.name = name
        self.columns = {c["name"].lower(): c["type"].upper() for c in obj["columns"]}
        self.col_names = [c["name"].lower() for c in obj["columns"]]
        self.key = [k.lower() for k in obj.get("key", [])]
        self.not_null = [k.lower() for k in obj.get("not_null", [])]
        self.refs = {k.lower(): v for k, v in obj.get("refs", {}).items()}
        self.check = {k.lower(): v for k, v in obj.get("check", {}).items()}
        self.sorted = [k.lower() for k in obj.get("sorted", [])]
        self.stats = obj.get("stats", {})
