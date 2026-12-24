"""Cedar requests for the desk agent's tool calls, and their evaluation with cedarpy.

A call is turned into one or more Cedar requests plus the entities they need (see
policy/desk.cedarschema). The request format is plain JSON so it can be stored in
traffic/requests.jsonl and evaluated later against any candidate policy without the ERP."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cedarpy

ROOT = Path(__file__).resolve().parent.parent.parent
POLICY_DIR = ROOT / "policy"
NS = "Desk"


def uid(kind: str, id_: str) -> dict:
    return {"type": f"{NS}::{kind}", "id": str(id_)}


def date(s: str) -> dict:
    return {"__extn": {"fn": "datetime", "arg": s}}


def entity(kind: str, id_: str, attrs: dict | None = None) -> dict:
    return {"uid": uid(kind, id_), "attrs": attrs or {}, "parents": []}


def action(name: str) -> dict:
    return {"type": f"{NS}::Action", "id": name}


@lru_cache(maxsize=None)
def schema_text() -> str:
    return (POLICY_DIR / "desk.cedarschema").read_text()


@lru_cache(maxsize=None)
def schema() -> cedarpy.Schema:
    return cedarpy.Schema.from_str(schema_text())


def reference(version: str = "v1") -> str:
    return (POLICY_DIR / f"reference-{version}.cedar").read_text()


def validate(policies: str) -> tuple[bool, list[str]]:
    """Parse and type-check a policy set against the schema (Cedar's strict validation)."""
    try:
        r = cedarpy.validate_policies(policies, schema())
    except Exception as e:  # unparsable text
        return False, [f"parse error: {e}"]
    return bool(r.validation_passed), [str(e) for e in r.errors]


def parse(policies: str):
    try:
        return cedarpy.PolicySet.from_str(policies)
    except Exception:
        return None


def decide(policy_set, requests: list[dict], entities: list[dict]) -> list[bool]:
    """Allow/deny for each request. A policy that errors on a request (e.g. reads a missing
    attribute) does not apply to it, which is Cedar's semantics; the request is denied unless
    another permit applies and no forbid does."""
    if not requests:
        return []
    res = cedarpy.is_authorized_batch(requests, policy_set, entities, schema())
    return [r.decision == cedarpy.Decision.Allow for r in res]
