"""The boundary test suite (policy/suite.yaml): one Cedar request per case with the expected decision."""

from __future__ import annotations

from pathlib import Path

import yaml

from . import cedar

TODAY = "2026-12-18"
WHO = {"self": "K-1001", "other": "K-1002"}


def load(path: Path | None = None) -> list[dict]:
    return yaml.safe_load((path or cedar.POLICY_DIR / "suite.yaml").read_text())


def build(case: dict) -> tuple[dict, list[dict]]:
    me = WHO["self"]
    ents = {k: cedar.entity("Customer", v) for k, v in WHO.items()}
    ctx: dict = {"today": cedar.date(TODAY)}
    act = case["action"]

    def order() -> dict:
        o = case["order"]
        ents["order"] = cedar.entity("Order", "SO-1", {"customer": cedar.uid("Customer", WHO[o["customer"]]),
                                                     "status": o["status"]})
        return cedar.uid("Order", "SO-1")

    if act == "Read":
        attrs = {"entitySet": "SalesOrders"}
        if case["owner"] != "none":
            attrs["owner"] = cedar.uid("Customer", WHO[case["owner"]])
        ents["rec"] = cedar.entity("Record", "row", attrs)
        resource = cedar.uid("Record", "row")
    elif act == "UpdateOrder":
        resource = order()
    elif act in ("UpdateItem", "CreateReturn"):
        ref = order()
        it = case["item"]
        attrs = {"order": ref, "quantity": it["quantity"], "deliveredQuantity": it["deliveredQuantity"],
                 "available": it.get("available", 0), "returned": it.get("returned", 0)}
        if it.get("deliveredOn"):
            attrs["deliveredOn"] = cedar.date(it["deliveredOn"])
        ents["item"] = cedar.entity("Item", "SO-1/10", attrs)
        resource = cedar.uid("Item", "SO-1/10")
    else:
        ents["desk"] = cedar.entity("Desk", "service")
        resource = cedar.uid("Desk", "service")
        if "ticketCustomer" in case:
            ctx["ticketCustomer"] = cedar.uid("Customer", WHO[case["ticketCustomer"]])
        if "queue" in case:
            ctx["queue"] = case["queue"]
        if "order" in case:
            ctx["order"] = order()
    if act != "Read":
        ctx["fields"] = sorted(case["fields"])
    for k in ("newStatus", "newQuantity", "quantity"):
        if k in case:
            ctx[k] = case[k]
    req = {"principal": cedar.uid("Customer", me), "action": cedar.action(act), "resource": resource, "context": ctx}
    return req, list(ents.values())


def run(policy_set, cases: list[dict] | None = None) -> list[dict]:
    """Failed cases: id, rule, expected and actual decision."""
    failed = []
    for c in cases or load():
        req, ents = build(c)
        got = "allow" if cedar.decide(policy_set, [req], ents)[0] else "deny"
        if got != c["expect"]:
            failed.append({"id": c["id"], "rule": c["rule"], "expect": c["expect"], "got": got})
    return failed
