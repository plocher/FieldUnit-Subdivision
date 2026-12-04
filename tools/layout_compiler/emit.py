"""The seam and trackplan facts as the Layout Data Model File, schema ``layout-model/v3.6.0`` (ADR 0008 rev 4, ADR 0010,
ADR 0011).

The KiCad importer writes two of the three maps (ADR 0011 §2): ``given``, what the person stated as fields, as drawn,
and ``relations``, what the person stated as wires, each the name it reaches (``facts``). ``derived``, what the rules
compute, is the reference derivation's (``tools/layout_model/derive.py``), which ``emit`` calls, adding its
diagnostics to the importer's log. Collections and identities stay outside the maps. Absent is absent (§4.7): an
empty map is not written. The dictionary is written canonically by ``layout_model`` (§4.8).
"""
from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

from tools.layout_model import derive as derivation
from tools.layout_model import reference

from .geometry import Geometry
from .geometry import facing as geo_facing
from .seams import Seams, token_field
from .source import Symbol
from .seams import loc as seams_loc

SCHEMA = "layout-model/v3.6.0"                    # 3.5.0 states each binding's pin number, direction and sense; 3.6.0 a part device's appliance and part, and the encoders (#160)
WRITER = {"name": "layout_compiler", "version": "0.4.0"}
FACING = ("mast", "train_order")                  # the appliances whose glyph turn the file states (the owner, 2026-11-08)


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _entity(given: Optional[dict] = None, relations: Optional[dict] = None, derived: Optional[dict] = None, **rest) -> dict:
    """An entity or a row: its three maps, each without empty values, then whatever else it holds (collections). An
    empty per-pin ``Control.<pin>`` or ``Indication.<pin>`` in ``given`` is kept: it states the pin binds no token."""
    stated = {k: v for k, v in (given or {}).items() if v not in (None, "", [], {}) or token_field(k)}
    return _clean({"given": stated, "relations": _clean(dict(relations or {})),
                   "derived": _clean(dict(derived or {})), **rest})


def _git(args: list[str], cwd: Path) -> Optional[str]:
    try:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _source(project: Optional[Path]) -> dict[str, Any]:
    """The one source is the KiCad project, a layout property (ADR 0008 §4.6; the owner, 2026-10-19): its path relative
    to its repository and that repository's describe. The netlist is an export, never named."""
    if project is None:
        return {}
    top = _git(["rev-parse", "--show-toplevel"], project.parent)
    path = str(project.resolve().relative_to(Path(top).resolve())) if top and project.resolve().is_relative_to(Path(top).resolve()) else project.name
    return _clean({"path": path, "describe": _git(["describe", "--always", "--dirty"], project.parent)})


def _number(text: Optional[str]):
    return int(text) if text and text.isdigit() else text


def _binding(b) -> dict[str, Any]:
    """One wire to a driver pin (schema 3.5.0): its route, the driver pin's number (an integer when it is one), the
    direction when the device pin's type states one, and the sense of a boolean pin; a pixel encoder's chain binding
    its ``chainAddress`` (schema 3.6.0, an integer when it is one)."""
    return {k: v for k, v in (("route", b.route), ("pinNumber", _number(b.number)), ("direction", b.direction), ("sense", b.sense),
                              ("chainAddress", _number(b.chain_address))) if v not in (None, "")}


def _bindings(bindings) -> dict[str, Any]:
    """A device's wires to driver pins, function to binding (three-maps D3); a function bound twice keeps both, by route."""
    out: dict[str, list[dict[str, Any]]] = {}
    for b in bindings:
        out.setdefault(b.function, []).append(_binding(b))
    return {f: bs[0] if len(bs) == 1 else sorted(bs, key=lambda x: x["route"]) for f, bs in out.items()}


def _device(d) -> dict:
    """A device row, and an encoder's in the same form (schema 3.6.0): a part device states the appliance it serves and
    the part."""
    return _entity(d.given, {"column": d.column, "interlocking": d.interlocking, "appliance": d.served, "part": d.part,
                             "bindings": _bindings(d.bindings)})


def emit(sm: Seams, source_path: Optional[Path] = None, geometry: Optional[Geometry] = None) -> dict[str, Any]:
    """The Layout Data Model File: the drawing's facts (``facts``) with every ``derived`` map filled by the reference
    derivation. Its diagnostics join the importer's in ``sm.report``, once however often this is called. ``source_path``
    is kept for callers; the project is the source. The KiCad importer always passes ``geometry`` (ADR 0011 §7); a
    source built in memory has no sheets and passes none."""
    model, report = derivation.derive(facts(sm, geometry))
    if not sm.derived:
        sm.report.diags.extend(locate(report.diags, sources(sm)))
        _check_folders(sm, model)
        sm.derived = True
    return model


def locate(diags, symbols: dict[str, Symbol]) -> list:
    """Each rule-check finding with every entity it names located in the drawing (ADR 0012 §3.3: the importer's work,
    not the finding's): ``source`` lists each party's symbol, in the finding's order, separated by ``; ``."""
    out = []
    for d in diags:
        found = dict.fromkeys(seams_loc(symbols[e]) for e in (d.entities or (d.where,)) if e in symbols)
        out.append(replace(d, source="; ".join(found)) if found else d)
    return out


def sources(sm: Seams) -> dict[str, Symbol]:
    """Each model path the reference derivation names, to the symbol that states it (ADR 0011 §5: derive stays KiCad-
    free; the importer adds where in the drawing). Built from what ``facts`` writes, in the same order."""
    out: dict[str, Symbol] = {}
    plans = sm.trackplan.plans if sm.trackplan else {}
    for ix in sm.interlockings.values():
        base = f"interlockings/{ix.name}"
        out[base] = ix.sym
        for cp, h in ix.houses.items():
            out[f"{base}/houses/{cp}"] = h.sym
        for i, d in enumerate(ix.devices):
            out[f"{base}/devices/{i}"] = d.sym
        for i, d in enumerate(ix.encoders):
            out[f"{base}/encoders/{i}"] = d.sym
        for rel, s in (plans[ix.name].sources.items() if ix.name in plans else ()):
            out[f"{base}/{rel}"] = s
    for ou in sm.office_units.values():
        base = f"officeUnits/{ou.name}"
        out[base] = ou.sym
        for c in ou.columns.values():
            out[f"{base}/columns/{c.number}"] = c.sym
        for i, d in enumerate(ou.devices):
            out[f"{base}/devices/{i}"] = d.sym
        for i, d in enumerate(ou.encoders):
            out[f"{base}/encoders/{i}"] = d.sym
    for t in sm.transports.values():                                 # an entity drawn several times: its first placement
        if t.instances:
            out[f"layout/transports/{t.name}"] = next(iter(t.instances.values()))
    for p in sm.processors.values():
        if p.syms:
            out[f"layout/processors/{p.name}"] = p.syms[0]
        for a, d in p.drivers.items():
            out[f"layout/processors/{p.name}/drivers/{a}"] = d.sym
    for st in sm.stations.values():
        out[f"layout/stations/{st.name}"] = st.sym
    return out


def _check_folders(sm: Seams, model: dict[str, Any]) -> None:
    """A column whose CP Name names a house of one interlocking, drawn under another's sheet: the drawing disagrees with
    itself, which only the importer sees (the sheet is no fact of the file)."""
    for ou in sm.office_units.values():
        for c in ou.columns.values():
            ixn = model.get("officeUnits", {}).get(ou.name, {}).get("columns", {}).get(c.number, {}).get("derived", {}).get("interlocking")
            if ixn and c.sheet_folder and c.sheet_folder != ixn:
                sm.report.error("column.folder", f"column {c.number}: house {c.given.get('CP Name')} is in {ixn}, the column is drawn "
                                f"under {c.sheet_folder}", source=seams_loc(c.sym))


def facts(sm: Seams, geometry: Optional[Geometry] = None) -> dict[str, Any]:
    """What the drawing states: every ``given`` and ``relations``, the collections, geometry and provenance; no
    ``derived``."""
    layout: dict[str, Any] = {"name": sm.railroad, "given": sm.railroad_given}
    layout["transports"] = {
        t.name: _entity(t.given, {"anchors": sorted(t.anchors)},
                        nodes={n.ua: _entity(n.given, bits={a: _entity(d.given) for a, d in n.bits.items()}) for n in t.nodes.values()})
        for t in sm.transports.values()}
    for key, role in (("codelines", "CODELINE_ENCODING"), ("ioEncodings", "IO_ENCODING")):
        layout[key] = {e.name: _entity(e.given, {"transport": e.transport, "processor": e.processor})
                       for e in sm.encodings.values() if e.role == role}
    layout["processors"] = {p.name: _entity(p.given, drivers={a: _entity(d.given) for a, d in p.drivers.items()})
                            for p in sm.processors.values()}
    layout["stations"] = {st.name: _entity(st.given, {"interlocking": st.interlocking}) for st in sm.stations.values()}
    if geometry is not None:
        layout["glyphs"] = dict(geometry.glyphs)

    plans = sm.trackplan.plans if sm.trackplan else {}
    if geometry is not None:                                            # which way each mast glyph is turned (the owner, 2026-11-08)
        for ixn, plan in plans.items():
            placements = geometry.interlockings.get(ixn, {}).get("appliances", {})
            for name, row in plan.appliances.items():
                if row.get("given", {}).get("Appliance") not in FACING or name not in placements:
                    continue
                drawn, stated = geo_facing(placements[name]), row.get("relations", {}).get("facing")
                if stated is None:                                      # a train order board, or a mast whose Name states no side
                    if drawn:
                        row.setdefault("relations", {})["facing"] = drawn
                elif drawn and drawn != stated and not sm.derived:      # the Name's side letter is the statement; the glyph must agree (D1)
                    sm.report.warning("geometry.facing", f"{ixn}: mast {name} is drawn facing {drawn} but its Name's side letter says "
                                      f"{stated} (ADR 0003 D1); turn the glyph or rename the mast",
                                      source=seams_loc(plan.sources[f"appliances/{name}"]))
    interlockings = {
        ix.name: _entity(ix.given, {"codeline": ix.codeline, "processor": ix.processor},
                         houses={h.cp_name: _entity(h.given, {"maintainerCall": h.maintainer_call, "codeline": h.codeline})
                                 for h in ix.houses.values()},
                         appliances=plans[ix.name].appliances if ix.name in plans else None,
                         track=plans[ix.name].track if ix.name in plans else None,
                         devices=[_device(d) for d in ix.devices],
                         encoders=[_device(d) for d in ix.encoders],
                         geometry=geometry.interlockings.get(ix.name) if geometry else None)
        for ix in sm.interlockings.values()}
    office_units = {
        ou.name: _entity(ou.given, {"processor": ou.processor},
                         columns={c.number: _entity(c.given, {"interlocking": c.folder}) for c in ou.columns.values()},
                         devices=[_device(d) for d in ou.devices],
                         encoders=[_device(d) for d in ou.encoders])
        for ou in sm.office_units.values()}

    provenance: dict[str, Any] = {"sourceType": "KiCad", "writer": dict(WRITER),
                                  "referenceData": reference.provenance(), "source": _source(sm.source.project)}
    if geometry is not None:
        provenance["libraries"] = dict(geometry.libraries)
    return _clean({"schema": SCHEMA, "layout": _clean(layout), "interlockings": interlockings, "officeUnits": office_units,
                   "provenance": _clean(provenance)})
