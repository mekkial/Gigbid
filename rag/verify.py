"""Claim verification (B3): split a proposal into claims, grade each against evidence, drop unsupported ones."""
from __future__ import annotations

import re

from pydantic import BaseModel

from agent.handoffs import Claim
from agent.llm import chat_json
from agent.prompts import load_prompt


EVIDENCE_ITEMS, EVIDENCE_CHARS = 6, 600      # prompt trimming (see evals/results/optimisation.json)


class _Claims(BaseModel):
    claims: list[Claim]


def _evidence_block(evidence: list[dict]) -> str:
    return "\n".join(f"[{e['id']}] ({e['type']}, {e['date']}) {e['text'][:EVIDENCE_CHARS]}" for e in evidence[:EVIDENCE_ITEMS]) or "(none)"


# The model sometimes accepts a real project with the wrong client industry, so that part is checked in code.
_INDUSTRY = r"(fintech|e-?commerce|retail|education|saas|marketing|logistics|health-?care|real-?estate)"
_CLIENT_INDUSTRY = re.compile(_INDUSTRY + r" (?:client|customer|company|business|firm|startup|brand)", re.I)
_STATED_INDUSTRY = re.compile(r"client industry: " + _INDUSTRY, re.I)


def _industries(pattern: re.Pattern, text: str) -> set[str]:
    text = re.sub(r"\b(real|health) (estate|care)\b", r"\1-\2", text, flags=re.I)
    return {m.lower().replace("-", "") for m in pattern.findall(text)}


def _names_wrong_industry(claim: Claim, evidence: list[dict]) -> bool:
    cited = [e for e in evidence if e["id"] in claim.evidence_ids] or evidence
    stated = _industries(_STATED_INDUSTRY, " ".join(e["text"] for e in cited))
    return bool(stated and _industries(_CLIENT_INDUSTRY, claim.text) - stated)


def verify_claims(draft: str, evidence: list[dict]) -> list[Claim]:
    out = chat_json("verifier", load_prompt("verifier"),
                    f"EVIDENCE:\n{_evidence_block(evidence)}\n\nPROPOSAL:\n{draft}", _Claims)
    for c in out.claims:
        if _names_wrong_industry(c, evidence):
            c.verdict = "unsupported"
    return out.claims


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _overlap(a: str, b: str) -> float:
    ta, tb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def remove_unsupported(draft: str, claims: list[Claim]) -> str:
    bad = [c for c in claims if c.verdict == "unsupported"]
    keep = [s for s in _sentences(draft) if not any(_overlap(s, c.text) >= 0.6 for c in bad)]
    return " ".join(keep)


def unsupported_rate(claims: list[Claim]) -> float:
    return sum(c.verdict == "unsupported" for c in claims) / len(claims) if claims else 0.0
