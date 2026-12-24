"""Read entity sets, keys, properties and navigation properties from an OData V4 $metadata
document (EDMX), the way an OData-to-MCP bridge does before it generates tools."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

EDM = "{http://docs.oasis-open.org/odata/ns/edm}"


@dataclass
class Prop:
    name: str
    type: str
    nullable: bool = True
    computed: bool = False
    max_length: int | None = None


@dataclass
class EntitySet:
    name: str
    type: str
    keys: list[str]
    props: list[Prop]
    navigation: dict[str, str] = field(default_factory=dict)  # nav property -> target entity set

    def key_types(self) -> list[tuple[str, str]]:
        by = {p.name: p.type for p in self.props}
        return [(k, by[k]) for k in self.keys]

    def prop(self, name: str) -> Prop | None:
        return next((p for p in self.props if p.name == name), None)


def parse(xml: str) -> dict[str, EntitySet]:
    root = ET.fromstring(xml)
    types: dict[str, ET.Element] = {}
    computed: set[str] = set()
    sets: list[ET.Element] = []
    for schema in root.iter(f"{EDM}Schema"):
        ns = schema.get("Namespace")
        for et in schema.findall(f"{EDM}EntityType"):
            types[f"{ns}.{et.get('Name')}"] = et
        for ann in schema.findall(f"{EDM}Annotations"):
            for a in ann.findall(f"{EDM}Annotation"):
                if a.get("Term") in ("Core.Computed", "Org.OData.Core.V1.Computed") and a.get("Bool", "true") == "true":
                    computed.add(ann.get("Target"))
        for c in schema.findall(f"{EDM}EntityContainer"):
            sets += c.findall(f"{EDM}EntitySet")
    out: dict[str, EntitySet] = {}
    for es in sets:
        tname = es.get("EntityType")
        et = types[tname]
        keys = [r.get("Name") for r in et.find(f"{EDM}Key").findall(f"{EDM}PropertyRef")]
        props = []
        for p in et.findall(f"{EDM}Property"):
            ml = p.get("MaxLength")
            props.append(Prop(p.get("Name"), p.get("Type"), p.get("Nullable", "true") != "false",
                              f"{tname}/{p.get('Name')}" in computed, int(ml) if ml and ml.isdigit() else None))
        nav = {b.get("Path"): b.get("Target") for b in es.findall(f"{EDM}NavigationPropertyBinding")}
        out[es.get("Name")] = EntitySet(es.get("Name"), tname, keys, props, nav)
    return out
