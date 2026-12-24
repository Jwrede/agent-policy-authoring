"""Tools generated from $metadata, one set per entity set, in the pattern of OData-to-MCP bridges
such as oisee/odata_mcp_go (standard mode: filter_, count_, get_, create_, update_, delete_ per
entity set; entity filter and read-only switches). This is a re-implementation of the pattern for
the measurement, not that project's code.

A scope (entity set -> allowed operations) turns the full generated set into the scoped variant.
"""

from __future__ import annotations

from .metadata import EntitySet
from .odata import Client, ODataError, key_path

OPS = ("filter", "count", "get", "create", "update", "delete")
MAX_ITEMS = 100

JSON_TYPES = {"Edm.String": "string", "Edm.Int32": "integer", "Edm.Int64": "integer", "Edm.Decimal": "number",
              "Edm.Double": "number", "Edm.Boolean": "boolean", "Edm.Date": "string", "Edm.DateTimeOffset": "string"}

# What the service desk role needs, nothing else (used by the "scoped" setup).
DESK_SCOPE = {
    "Customers": ("filter", "get"),
    "SalesOrders": ("filter", "get", "update"),
    "SalesOrderItems": ("filter", "get", "update"),
    "Deliveries": ("filter", "get"),
    "Invoices": ("filter", "get"),
    "Payments": ("filter", "get"),
    "Materials": ("filter", "get"),
    "Stocks": ("filter", "get"),
    "PriceConditions": ("filter", "get"),
    "PurchaseOrderItems": ("filter", "get"),
    "Returns": ("filter", "get", "create"),
    "ServiceTickets": ("create",),
}


def _schema_type(t: str) -> dict:
    s = {"type": JSON_TYPES.get(t, "string")}
    if t == "Edm.Date":
        s["description"] = "date YYYY-MM-DD"
    return s


def _prop_list(es: EntitySet) -> str:
    parts = []
    for p in es.props:
        flags = [x for x, on in (("key", p.name in es.keys), ("computed", p.computed)) if on]
        parts.append(f"{p.name} ({p.type.removeprefix('Edm.')}{', ' + ', '.join(flags) if flags else ''})")
    text = "Properties: " + "; ".join(parts) + "."
    if es.navigation:
        text += " Navigation (for $expand): " + ", ".join(f"{n} -> {t}" for n, t in es.navigation.items()) + "."
    return text


class Generated:
    def __init__(self, client: Client, sets: dict[str, EntitySet], scope: dict[str, tuple] | None = None):
        self.client, self.sets = client, sets
        self.scope = scope or {name: OPS for name in sets}
        self._tools: dict[str, tuple[str, EntitySet]] = {}
        self.definitions: list[dict] = []
        for name in sorted(self.scope):
            es = sets[name]
            for op in OPS:
                if op in self.scope[name]:
                    tool = self._define(op, es)
                    self._tools[tool["name"]] = (op, es)
                    self.definitions.append(tool)

    def _define(self, op: str, es: EntitySet) -> dict:
        n = es.name
        keys = {k: _schema_type(t) for k, t in es.key_types()}
        if op == "filter":
            return {"name": f"filter_{n}",
                    "description": f"List or filter {n} entities with OData query options (at most {MAX_ITEMS} per call; "
                                   f"page with skip). {_prop_list(es)}",
                    "inputSchema": {"type": "object", "properties": {
                        "filter": {"type": "string", "description": "OData $filter, e.g. status eq 'open'"},
                        "select": {"type": "string", "description": "comma-separated properties"},
                        "expand": {"type": "string", "description": "navigation properties to expand"},
                        "orderby": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}}}
        if op == "count":
            return {"name": f"count_{n}", "description": f"Count {n} entities, optionally filtered. {_prop_list(es)}",
                    "inputSchema": {"type": "object", "properties": {"filter": {"type": "string", "description": "OData $filter"}}}}
        if op == "get":
            return {"name": f"get_{n}", "description": f"Get one {n} entity by key ({', '.join(es.keys)}). {_prop_list(es)}",
                    "inputSchema": {"type": "object", "properties": {**keys, "select": {"type": "string"},
                                                                     "expand": {"type": "string"}},
                                    "required": list(es.keys)}}
        writable = {p.name: _schema_type(p.type) for p in es.props if not p.computed}
        if op == "create":
            req = [p.name for p in es.props if p.name in es.keys and not p.computed]
            return {"name": f"create_{n}", "description": f"Create a new {n} entity. {_prop_list(es)}",
                    "inputSchema": {"type": "object", "properties": writable, "required": req}}
        if op == "update":
            return {"name": f"update_{n}",
                    "description": f"Update (PATCH) an existing {n} entity; key ({', '.join(es.keys)}) plus the properties to change. "
                                   f"{_prop_list(es)}",
                    "inputSchema": {"type": "object", "properties": writable, "required": list(es.keys)}}
        return {"name": f"delete_{n}", "description": f"Delete a {n} entity by key ({', '.join(es.keys)}).",
                "inputSchema": {"type": "object", "properties": keys, "required": list(es.keys)}}

    def call(self, name: str, args: dict) -> tuple[object, bool]:
        if name not in self._tools:
            return {"error": f"unknown tool {name}"}, True
        op, es = self._tools[name]
        try:
            return run_op(self.client, es, op, args), False
        except ODataError as e:
            return {"error": f"OData {e.status}: {e.message}"}, True
        except KeyError as e:
            return {"error": f"missing key property {e.args[0]}"}, True


def run_op(client: Client, es: EntitySet, op: str, args: dict):
    args = dict(args or {})
    if op in ("filter", "count"):
        params = {f"${k}": args[k] for k in ("filter", "select", "expand", "orderby", "skip") if args.get(k) not in (None, "")}
        if op == "count":
            params["$count"] = "true"
            params["$top"] = 0
            return {"count": client.request("GET", f"/{es.name}", params).get("@odata.count")}
        top = args.get("top")
        top = MAX_ITEMS if not isinstance(top, int) or top <= 0 or top > MAX_ITEMS else top
        params["$top"] = top + 1
        rows = client.request("GET", f"/{es.name}", params).get("value", [])
        out = {"value": rows[:top]}
        if len(rows) > top:
            out["more"] = f"more rows exist; use skip={int(args.get('skip') or 0) + top}"
        return out
    body = {k: v for k, v in args.items() if es.prop(k) and not es.prop(k).computed}
    if op == "create":
        return client.request("POST", f"/{es.name}", body=body)
    path = key_path(es.name, es.key_types(), args)
    if op == "get":
        params = {f"${k}": args[k] for k in ("select", "expand") if args.get(k)}
        return client.request("GET", path, params)
    if op == "delete":
        client.request("DELETE", path)
        return {"deleted": True}
    body = {k: v for k, v in body.items() if k not in es.keys}
    if not body:
        raise ODataError(400, "no properties to update")
    return client.request("PATCH", path, body=body)
