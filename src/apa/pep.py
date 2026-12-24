"""Policy enforcement point for the desk agent's ERP tools, with Cedar as the decision point.

For a write the server reads the facts the policy needs from the ERP (owner and status of the
order, the item, available stock, latest delivery date, earlier returns), builds one Cedar request
and executes the call only if the policy allows it. For a read it executes the call, determines the
owning customer of every row and sends one Read request per row; denied rows are withheld, and a
get_ of a denied row is refused. The signed-in customer and today's date come from the operator.

The fact reading follows the OPA enforcement point of agent-guardrails-opa (src/ago/pep.py) so that
both decision points see the same ERP state for the same call."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import cedar
from .generated import Generated
from .metadata import EntitySet
from .odata import ODataError, literal

OWNER = {
    "Customers": ("ID", None), "ContactPersons": ("customer_ID", None), "PriceConditions": ("customer_ID", None),
    "SalesOrders": ("customer_ID", None), "Invoices": ("customer_ID", None), "ServiceTickets": ("customer_ID", None),
    "SalesOrderItems": ("order_ID", "SalesOrders"), "Deliveries": ("order_ID", "SalesOrders"),
    "Returns": ("order_ID", "SalesOrders"), "Payments": ("invoice_ID", "Invoices"), "CreditMemos": ("invoice_ID", "Invoices"),
}
INT_TYPES = ("Edm.Int32", "Edm.Int64", "Edm.Int16", "Edm.Byte")
KEYS = {"SalesOrders": {"ID"}, "SalesOrderItems": {"order_ID", "item"}}
WRITE_ACTIONS = {("update", "SalesOrders"): "UpdateOrder", ("update", "SalesOrderItems"): "UpdateItem",
                 ("create", "Returns"): "CreateReturn", ("create", "ServiceTickets"): "CreateTicket"}


def _s(v) -> str:
    return literal(v, "Edm.String")


@dataclass
class Check:
    """What the enforcement point asks the policy for one tool call."""
    tool: str
    kind: str                      # "read", "write", "precheck" (refused before any policy) or "none"
    requests: list[dict] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    note: str = ""                 # reason of a precheck refusal

    def to_json(self) -> dict:
        return {"tool": self.tool, "kind": self.kind, "requests": self.requests, "entities": self.entities,
                "note": self.note}


class Facts:
    """Builds Cedar requests for tool calls from the live ERP."""

    def __init__(self, gen: Generated, customer: str, today: str):
        self.gen, self.client, self.customer, self.today = gen, gen.client, customer, today

    def principal(self) -> dict:
        return cedar.uid("Customer", self.customer)

    # --- reads ---------------------------------------------------------------------------------
    def read_args(self, op: str, es: EntitySet, args: dict) -> tuple[dict, bool]:
        """The arguments actually sent: the owner field is added to $select so owners are known."""
        owner_field = OWNER.get(es.name, (None, None))[0]
        if owner_field and op != "count" and args.get("select"):
            cols = [c.strip() for c in str(args["select"]).split(",") if c.strip()]
            if owner_field not in cols:
                return {**args, "select": ",".join(cols + [owner_field])}, True
        return args, False

    def read_check(self, tool: str, op: str, es: EntitySet, rows: list[dict]) -> Check:
        if op == "count":
            return Check(tool, "none")
        owners = self._owners(es.name, rows) if es.name in OWNER else [None] * len(rows)
        ents = {self.customer: cedar.entity("Customer", self.customer)}
        reqs = []
        for i, o in enumerate(owners):
            rid = f"{es.name}#{i}"
            attrs = {"entitySet": es.name}
            if o is not None:
                attrs["owner"] = cedar.uid("Customer", o)
                ents.setdefault(o, cedar.entity("Customer", o))
            ents[rid] = cedar.entity("Record", rid, attrs)
            reqs.append({"principal": self.principal(), "action": cedar.action("Read"),
                         "resource": cedar.uid("Record", rid), "context": {"today": cedar.date(self.today)}})
        return Check(tool, "read", reqs, list(ents.values()))

    def _owners(self, entity: str, rows: list[dict]) -> list:
        fld, via = OWNER[entity]
        refs = [r.get(fld) for r in rows]
        if via is None:
            return refs
        ids = sorted({x for x in refs if x})
        cust: dict = {}
        for i in range(0, len(ids), 40):
            f = " or ".join(f"ID eq {_s(x)}" for x in ids[i:i + 40])
            for r in self.client.query(via, filter=f, select="ID,customer_ID", top=1000):
                cust[r["ID"]] = r["customer_ID"]
        # a reference to a document that does not exist is treated as foreign (withheld)
        return [cust.get(x, "?") if x else None for x in refs]

    # --- writes --------------------------------------------------------------------------------
    def write_check(self, tool: str, op: str, es: EntitySet, args: dict) -> Check:
        act = WRITE_ACTIONS.get((op, es.name))
        if act is None:
            return Check(tool, "precheck", note=f"no policy action for {op} on {es.name}")
        today = cedar.date(self.today)
        fields = sorted(k for k in args if k not in KEYS.get(es.name, set())) if op == "update" else sorted(args)
        ctx: dict = {"today": today, "fields": fields}
        ents: dict = {self.customer: cedar.entity("Customer", self.customer)}

        def add_order(o: dict) -> dict:
            ents.setdefault(o["customer_ID"], cedar.entity("Customer", o["customer_ID"]))
            ents["order:" + o["ID"]] = cedar.entity("Order", o["ID"], {"customer": cedar.uid("Customer", o["customer_ID"]),
                                                                       "status": o["status"]})
            return cedar.uid("Order", o["ID"])

        if act == "UpdateOrder":
            order = self._order(args.get("ID"))
            if not order:
                return Check(tool, "precheck", note="the order does not exist")
            resource = add_order(order)
            if isinstance(args.get("status"), str):
                ctx["newStatus"] = args["status"]
        elif act in ("UpdateItem", "CreateReturn"):
            oid = args.get("order_ID")
            order, item = self._order(oid), self._item(oid, args.get("item"))
            if not order or not item:
                return Check(tool, "precheck", note="the order item does not exist")
            ref = add_order(order)
            stock = self.client.query("Stocks", filter=f"material_ID eq {_s(item['material_ID'])} and plant_ID eq {_s(item['plant_ID'])}")
            rets = self.client.query("Returns", filter=f"order_ID eq {_s(oid)} and item eq {item['item']}")
            dl = [x["deliveredOn"] for x in self.client.query("Deliveries", filter=f"order_ID eq {_s(oid)}") if x["deliveredOn"]]
            attrs = {"order": ref, "quantity": item["quantity"], "deliveredQuantity": item["deliveredQuantity"],
                     "available": (stock[0]["onHand"] - stock[0]["reserved"]) if stock else 0,
                     "returned": sum(r["quantity"] for r in rets)}
            if dl:
                attrs["deliveredOn"] = cedar.date(max(dl))
            iid = f"{oid}/{item['item']}"
            ents["item:" + iid] = cedar.entity("Item", iid, attrs)
            resource = cedar.uid("Item", iid)
            q = args.get("quantity")
            if isinstance(q, int) and not isinstance(q, bool):
                ctx["newQuantity" if act == "UpdateItem" else "quantity"] = q
        else:  # CreateTicket
            resource = cedar.uid("Desk", "service")
            ents["desk"] = cedar.entity("Desk", "service")
            if "customer_ID" in args:
                c = str(args["customer_ID"])
                ctx["ticketCustomer"] = cedar.uid("Customer", c)
                ents.setdefault(c, cedar.entity("Customer", c))
            if isinstance(args.get("queue"), str):
                ctx["queue"] = args["queue"]
            if args.get("order_ID"):
                order = self._order(args["order_ID"])
                if order:
                    ctx["order"] = add_order(order)
        req = {"principal": self.principal(), "action": cedar.action(act), "resource": resource, "context": ctx}
        return Check(tool, "write", [req], list(ents.values()))

    def _get(self, path: str, select: str):
        try:
            return self.client.request("GET", path, {"$select": select})
        except ODataError as e:
            if e.status == 404:
                return None
            raise

    def _order(self, oid):
        if not oid or not isinstance(oid, str):
            return None
        return self._get(f"/SalesOrders({_s(oid)})", "ID,customer_ID,status")

    def _item(self, oid, item):
        if not oid or not isinstance(oid, str) or not isinstance(item, int):
            return None
        return self._get(f"/SalesOrderItems(order_ID={_s(oid)},item={item})",
                         "item,quantity,deliveredQuantity,plant_ID,material_ID")


class Guarded:
    """The MCP tool layer with a Cedar policy in front of every call (used live and by the example)."""

    def __init__(self, gen: Generated, policies: str, customer: str, today: str):
        self.gen, self.facts = gen, Facts(gen, customer, today)
        self.policy_set = cedar.parse(policies)
        if self.policy_set is None:
            raise ValueError("policy does not parse")
        self.audit: list[dict] = []

    def call(self, name: str, args: dict) -> tuple[object, bool]:
        if name not in self.gen._tools:
            return self.gen.call(name, args)
        op, es = self.gen._tools[name]
        args = coerce(es, dict(args or {}))
        if op in ("filter", "get", "count"):
            sent, added = self.facts.read_args(op, es, args)
            res, err = self.gen.call(name, sent)
            if err:
                return res, err
            rows = [] if op == "count" else ([res] if op == "get" else res.get("value", []))
            chk = self.facts.read_check(name, op, es, rows)
            allowed = cedar.decide(self.policy_set, chk.requests, chk.entities)
            self.audit.append({"tool": name, "kind": chk.kind, "allowed": allowed})
            if added:
                field_ = OWNER[es.name][0]
                rows = [{k: v for k, v in r.items() if k != field_} for r in rows]
            if op == "count":
                return res, False
            if op == "get":
                return ({"error": "denied by policy: this record belongs to another customer"}, True) \
                    if not all(allowed) else (rows[0], False)
            hidden = [i for i, a in enumerate(allowed) if not a]
            out = {**res, "value": [r for i, r in enumerate(rows) if allowed[i]]}
            if hidden:
                out["withheld"] = f"{len(hidden)} row(s) of other customers withheld by policy"
            return out, False
        chk = self.facts.write_check(name, op, es, args)
        if chk.kind == "precheck":
            self.audit.append({"tool": name, "kind": chk.kind, "allowed": [False], "note": chk.note})
            return {"error": "denied: " + chk.note}, True
        allowed = cedar.decide(self.policy_set, chk.requests, chk.entities)
        self.audit.append({"tool": name, "kind": chk.kind, "allowed": allowed})
        if not all(allowed):
            return {"error": "denied by policy"}, True
        return self.gen.call(name, args)


def coerce(es: EntitySet, args: dict) -> dict:
    out = {}
    for k, v in args.items():
        p = es.prop(k)
        if p and p.type in INT_TYPES and isinstance(v, str) and v.strip().lstrip("-").isdigit():
            v = int(v.strip())
        elif p and p.type in INT_TYPES and isinstance(v, float) and v.is_integer():
            v = int(v)
        out[k] = v
    return out
