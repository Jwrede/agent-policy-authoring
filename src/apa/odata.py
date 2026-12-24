"""Small OData V4 client (stdlib only) for the CAP service, basic auth as the integration user."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request

USER, PASSWORD = "agent", "agent"


class ODataError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


class Client:
    def __init__(self, base_url: str, timeout: float = 30):
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self._auth = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()

    def raw(self, method: str, path: str, params: dict | None = None, body: dict | None = None,
            accept: str = "application/json") -> bytes:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote, safe="$,()'")
        headers = {"Authorization": self._auth, "Accept": accept, "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            payload = e.read()
            try:
                msg = json.loads(payload)["error"]["message"]
            except Exception:
                msg = payload.decode(errors="replace")[:300]
            raise ODataError(e.code, msg) from None

    def request(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        payload = self.raw(method, path, params, body)
        if not payload:
            return {}
        out = json.loads(payload)
        if isinstance(out, dict):
            out.pop("@odata.context", None)
            out.pop("@odata.metadataEtag", None)
        return out

    def metadata(self) -> str:
        return self.raw("GET", "/$metadata", accept="application/xml").decode()

    def query(self, entity: str, **params) -> list[dict]:
        return self.request("GET", f"/{entity}", {f"${k}": v for k, v in params.items()}).get("value", [])


def literal(value, edm_type: str = "Edm.String") -> str:
    """OData V4 literal for a key or filter value."""
    if edm_type == "Edm.String":
        return "'" + str(value).replace("'", "''") + "'"
    if edm_type == "Edm.Boolean":
        return "true" if value in (True, "true", "True", 1) else "false"
    return str(value)


def key_path(entity: str, keys: list[tuple[str, str]], values: dict) -> str:
    """/Entity('A') or /Entity(k1='A',k2=10). Raises KeyError naming the missing key."""
    missing = [k for k, _ in keys if k not in values or values[k] in (None, "")]
    if missing:
        raise KeyError(", ".join(missing))
    if len(keys) == 1:
        k, t = keys[0]
        inner = literal(values[k], t)
    else:
        inner = ",".join(f"{k}={literal(values[k], t)}" for k, t in keys)
    return f"/{entity}({urllib.parse.quote(inner, safe=chr(39) + ',=')})"
