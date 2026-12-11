"""Two typed graphs for a synthetic, read-only dataset laboratory."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re


def digest(value):
    return sha256(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Claim:
    key: int
    version: str
    value: int
    receipt: int | None


@dataclass(frozen=True)
class Receipt:
    operation: int
    version: str
    key: int
    value: int
    verified: bool


class Memory:
    def __init__(self, mode):
        self.mode = mode
        self.claims = {}
        self.notes = []
        self.execution = {}
        self.edges = []

    def accept(self, claim):
        if self.mode == "none":
            return
        if self.mode == "text":
            self.notes.append(f"{claim.key} {claim.value}")
            return
        self.claims.setdefault(claim.key, []).append(claim)
        if claim.receipt is not None:
            self.edges.append((claim.key, claim.version, claim.receipt))

    def record(self, receipt):
        if receipt.operation in self.execution:
            raise ValueError("operation already recorded")
        self.execution[receipt.operation] = receipt

    def lookup(self, key, version):
        if self.mode == "none":
            return None
        if self.mode == "text":
            for note in reversed(self.notes):
                match = re.fullmatch(r"([0-9]+) (-?[0-9]+)", note)
                if match and int(match[1]) == key:
                    return int(match[2])
            return None
        if self.mode == "graph":
            matches = self.claims.get(key, [])
            return matches[-1].value if matches else None
        evidence = set()
        for claim in self.claims.get(key, []):
            receipt = self.execution.get(claim.receipt)
            if (receipt and receipt.verified and receipt.version == version == claim.version
                    and receipt.key == key == claim.key and receipt.value == claim.value):
                evidence.add(claim.value)
        return next(iter(evidence)) if len(evidence) == 1 else None
