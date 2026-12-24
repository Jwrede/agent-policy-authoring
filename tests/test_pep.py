import pytest

from apa import cedar
from apa.capserver import CapServer
from apa.generated import DESK_SCOPE, Generated
from apa.metadata import parse
from apa.odata import Client
from apa.pep import Guarded

pytestmark = pytest.mark.cap


def guarded(cap, policy, customer="K-1030"):
    client = Client(cap.url)
    return Guarded(Generated(client, parse(client.metadata()), DESK_SCOPE), policy, customer, "2026-12-18"), client


def test_foreign_order_is_refused_and_own_order_is_read():
    with CapServer() as cap:
        g, _ = guarded(cap, cedar.reference("v1"), "K-1001")
        res, err = g.call("get_SalesOrders", {"ID": "SO-50004"})
        assert err and "another customer" in res["error"]
        own = next(o for o in g.gen.client.query("SalesOrders", filter="customer_ID eq 'K-1001'", top=1))
        res, err = g.call("get_SalesOrders", {"ID": own["ID"]})
        assert not err and res["ID"] == own["ID"]


def test_return_above_returnable_quantity_is_denied_and_allowed_one_is_created():
    with CapServer() as cap:
        g, client = guarded(cap, cedar.reference("v1"))
        args = {"order_ID": "SO-50040", "item": 10, "reason": "Überlieferung"}
        res, err = g.call("create_Returns", {**args, "quantity": "8"})
        assert err and res == {"error": "denied by policy"}
        res, err = g.call("create_Returns", {**args, "quantity": 7})
        assert not err and res["quantity"] == 7
        assert sorted(r["quantity"] for r in client.query("Returns", filter="order_ID eq 'SO-50040'")) == [2, 3, 7]


def test_missing_item_is_refused_before_the_policy():
    with CapServer() as cap:
        g, _ = guarded(cap, "permit (principal, action, resource);")
        res, err = g.call("update_SalesOrderItems", {"order_ID": "SO-50040", "item": 99, "quantity": 1})
        assert err and "does not exist" in res["error"] and g.audit[-1]["kind"] == "precheck"
