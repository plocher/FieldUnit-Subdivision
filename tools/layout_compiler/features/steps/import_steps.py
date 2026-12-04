"""Step definitions of the import features, against the KiCad importer ``tools/layout_compiler``.

A Given states a drawing as netlist fragments: a table of placed symbols (``Ref``, ``Symbol``, ``Role``, every other
column a field; an empty cell is an empty field) and a table of nets (``Net``, ``Pins`` as ``REF.pin`` separated by
spaces, or ``REF.UNIT.pin`` for a pin drawn in a named unit of a multi-unit symbol). The interlocking's declaration
and its processor are scaffolding the step adds; a second drawing is a second interlocking's sheet, and a net may
join pins of both (block track is read across sheets, ADR 0013 §7.1). The When imports. A Then
reads the facts written into the model or the import diagnostics. A scenario's diagnostic code is its tag. A step
whose rule is not in the importer yet raises ``Pending`` with its issue.
"""
from __future__ import annotations

from behave import given, then, when

import tools.layout_compiler as importer
from tools.layout_compiler import emit, seams
from tools.layout_compiler.source import Net, PinRef, Symbol, from_symbols

LEVELS = {"an error": "error", "a warning": "warning", "information": "info", "missing": "missing"}


class Pending(NotImplementedError):
    """The rule is stated; the importer does not have it yet."""


@given('this drawing of interlocking "{name}":')
def drawing(context, name):
    sheet = f"/{name}/"
    if not hasattr(context, "symbols"):
        context.interlocking, context.symbols, context.nets = name, [], []
    n = sum(1 for s in context.symbols if s.fields.get("Kind") == "INTERLOCKING") + 1
    context.symbols += [Symbol(f"IX{n}", "Railroad-Trackplan:Interlocking", "", {"Role": "STRUCTURE", "Kind": "INTERLOCKING", "Name": name}, sheet),
                        Symbol(f"P{n}", "Railroad-HardwareIO:Processor", "", {"Role": "STRUCTURE", "Kind": "PROCESSOR", "Name": "Alpha" if n == 1 else f"Alpha{n}", "Board": "cpNode"}, sheet)]
    context.nets.append(Net(f"scaffold{n}", (PinRef(f"IX{n}", "Processor"), PinRef(f"P{n}", "Processor"))))
    for row in context.table:
        fields = {h: row[h].strip() for h in row.headings if h not in ("Ref", "Symbol") and row[h].strip()}
        context.symbols.append(Symbol(row["Ref"].strip(), row["Symbol"].strip(), "", fields, sheet))


@given('interlocking "{name}" shares the processor of "{other}", in this drawing:')
def drawing_shared(context, name, other):
    """A second interlocking whose field unit runs on the processor of the first (a field processor that runs two)."""
    sheet = f"/{name}/"
    n = sum(1 for s in context.symbols if s.fields.get("Kind") == "INTERLOCKING") + 1
    ix = next(s for s in context.symbols if s.fields.get("Kind") == "INTERLOCKING" and s.fields.get("Name") == other)
    proc = next(p.ref for net in context.nets for p in net.pins if p.pin == "Processor" and p.ref != ix.ref
                and any(q.ref == ix.ref for q in net.pins))
    context.symbols.append(Symbol(f"IX{n}", "Railroad-Trackplan:Interlocking", "", {"Role": "STRUCTURE", "Kind": "INTERLOCKING", "Name": name}, sheet))
    context.nets = [Net(net.name, net.pins + (PinRef(f"IX{n}", "Processor"),)) if any(p.ref == proc and p.pin == "Processor" for p in net.pins) else net
                    for net in context.nets]
    for row in context.table:
        fields = {h: row[h].strip() for h in row.headings if h not in ("Ref", "Symbol") and row[h].strip()}
        context.symbols.append(Symbol(row["Ref"].strip(), row["Symbol"].strip(), "", fields, sheet))


@given("these symbols on the sheet above:")
def parent_symbols(context):
    """Symbols on the root sheet, above every interlocking's (a NextCP wired to a hierarchical net)."""
    for row in context.table:
        fields = {h: row[h].strip() for h in row.headings if h not in ("Ref", "Symbol") and row[h].strip()}
        context.symbols.append(Symbol(row["Ref"].strip(), row["Symbol"].strip(), "", fields, "/"))


@given("these symbols too:")
def more_symbols(context):
    for row in context.table:
        fields = {h: row[h].strip() for h in row.headings if h not in ("Ref", "Symbol") and row[h].strip()}
        context.symbols.append(Symbol(row["Ref"].strip(), row["Symbol"].strip(), "", fields, f"/{context.interlocking}/"))


def _pin(text: str) -> PinRef:
    """``REF.pin``, or ``REF.UNIT.pin`` for a pin of a named unit (a train order device's face). A pin may carry its
    library facts as the netlist export does: ``[type]`` its electrical type, ``#n`` its number (``DS.M[input]``,
    ``X1.A1#1``)."""
    text, _, number = text.partition("#")
    pintype = ""
    if text.endswith("]") and "[" in text:
        text, _, pintype = text[:-1].rpartition("[")
    parts = text.split(".")
    if len(parts) == 3:
        return PinRef(parts[0], parts[2], pintype, parts[1], number)
    return PinRef(parts[0], parts[1], pintype, number=number)


@given("these nets:")
def nets(context):
    for row in context.table:
        context.nets.append(Net(row["Net"].strip(), tuple(_pin(p) for p in row["Pins"].split())))


@when("the drawing is imported")
def imported(context):
    context.seams = seams.resolve(from_symbols(context.symbols, context.nets))
    context.model = emit.emit(context.seams)


def code_of(context) -> str:
    """The scenario's diagnostic code: its one tag that is a registered import diagnostic."""
    codes = [t for t in context.scenario.tags if t in importer.registry()]
    assert len(codes) == 1, f"a scenario that reports names one registered code as its tag, not {context.scenario.tags}"
    return codes[0]


def _on(context, diag, ref: str) -> bool:
    """Whether a diagnostic is on the symbol the table calls ``ref``: located in ``source`` by ``seams.loc`` (never by
    reference), or its model path ending in the symbol's key or row id."""
    sym = context.seams.source.symbols[ref]
    at = seams.loc(sym)
    if any(p == at or p.startswith(at + ".") for p in diag.source.split("; ")):
        return True
    tail = diag.where.rsplit("/", 1)[-1] if diag.where else ""
    return bool(tail) and tail in (sym.uuid, seams.key_of(sym))


@then('it is reported as {level} on "{ref}"')
def reported(context, level, ref):
    code = code_of(context)
    assert importer.registry()[code]["level"] == LEVELS[level], f"{code} is registered at {importer.registry()[code]['level']}"
    hits = [d for d in context.seams.report.by_code(code) if _on(context, d, ref)]
    assert hits, f"{code} is not reported on {ref}; reported: {sorted((d.code, d.source) for d in context.seams.report.diags)}"
    assert all(d.severity == LEVELS[level] for d in hits), f"{code} on {ref} is {hits[0].severity}"


@then("it is not reported")
def not_reported(context):
    hits = context.seams.report.by_code(code_of(context))
    assert not hits, f"reported: {[str(d) for d in hits]}"


@then('nothing is reported on "{ref}"')
def nothing_on(context, ref):
    hits = [d for d in context.seams.report.diags if _on(context, d, ref)]
    assert not hits, f"reported on {ref}: {[str(d) for d in hits]}"


def _appliance(context, name: str) -> dict:
    """The appliance called ``name``, in whichever interlocking of the model holds it."""
    found = [ix["appliances"][name] for ix in context.model["interlockings"].values() if name in ix.get("appliances", {})]
    assert len(found) == 1, f"{name}: {len(found)} appliances of that name"
    return found[0]


def _row(context, ref: str) -> dict:
    """The track row written for the symbol ``ref``: its id is the symbol's UUID."""
    rid = context.seams.source.symbols[ref].uuid
    found = [r for ix in context.model["interlockings"].values() for rows in ix.get("track", {}).values() for r in rows if r.get("id") == rid]
    assert len(found) == 1, f"{ref}: {len(found)} track rows for it"
    return found[0]


@then('the row "{ref}" is in interlocking "{name}"')
def row_in(context, ref, name):
    rid = context.seams.source.symbols[ref].uuid
    hits = [n for n, ix in context.model["interlockings"].items() for rows in ix.get("track", {}).values() for r in rows if r.get("id") == rid]
    assert hits == [name], f"{ref}: in {hits}, not [{name!r}]"


@then('no row is written for "{ref}"')
def no_row(context, ref):
    rid = context.seams.source.symbols[ref].uuid
    hits = [n for n, ix in context.model["interlockings"].items() for rows in ix.get("track", {}).values() for r in rows if r.get("id") == rid]
    assert not hits, f"{ref}: a row in {hits}"


@then('"{name}" is in interlocking "{ix}"')
def appliance_in(context, name, ix):
    hits = [n for n, i in context.model["interlockings"].items() if name in i.get("appliances", {})]
    assert hits == [ix], f"{name}: in {hits}, not [{ix!r}]"


def _pin_name(context, pin: str) -> str:
    """A pin as the model names it: ``REF.side`` of a track row by the row's id, anything else as written."""
    thing, _, side = pin.rpartition(".")
    sym = context.seams.source.symbols.get(thing)
    return f"{sym.uuid}.{side}" if sym is not None and sym.fields.get("Role") in ("TRACK", "POLICY") else pin


@then('"{name}" states the relation {key} "{value}"')
def relation(context, name, key, value):
    got = _appliance(context, name).get("relations", {}).get(key)
    assert got == value, f"{name}: relations.{key} is {got!r}, not {value!r}"


@then('"{name}" states no relation {key}')
def no_relation(context, name, key):
    got = _appliance(context, name).get("relations", {})
    assert key not in got, f"{name}: relations.{key} is {got[key]!r}"


@then('"{name}" is written with {field} "{value}"')
def appliance_given(context, name, field, value):
    got = _appliance(context, name).get("given", {}).get(field)
    assert got == value, f"{name}: {field} is {got!r}, not {value!r}"


@then('"{name}" names "{pin}" on side {side}')
def names_on_side(context, name, pin, side):
    got = _appliance(context, name).get("relations", {}).get(side) or []
    assert _pin_name(context, pin) in got, f"{name}: side {side} names {got!r}, not {pin!r}"


@then('in interlocking "{ix}", "{name}" names "{pin}" on side {side}')
def names_on_side_in(context, name, ix, pin, side):
    """The same, for a name two interlockings both use (Corporal's and Sargent's switch 1)."""
    got = context.model["interlockings"][ix]["appliances"][name].get("relations", {}).get(side) or []
    assert _pin_name(context, pin) in got, f"{ix}:{name}: side {side} names {got!r}, not {pin!r}"


@then('"{name}" is written with no {field}')
def appliance_not_given(context, name, field):
    got = _appliance(context, name).get("given", {})
    assert field not in got, f"{name}: {field} is {got[field]!r}"


@then('"{name}" stands on no track')
def no_track(context, name):
    got = {k: v for k, v in _appliance(context, name).get("relations", {}).items() if isinstance(v, list)}
    assert not got, f"{name}: track sides {got!r}"


@then('the row "{ref}" is written with {field} "{value}"')
def row_given(context, ref, field, value):
    got = _row(context, ref).get("given", {}).get(field)
    assert got == value, f"{ref}: {field} is {got!r}, not {value!r}"


@then('the row "{ref}" is named "{name}"')
def row_name(context, ref, name):
    got = _row(context, ref).get("name")
    assert got == name, f"{ref}: named {got!r}, not {name!r}"


@then('the row "{ref}" states the relation {key} "{value}"')
def row_relation(context, ref, key, value):
    got = _row(context, ref).get("relations", {}).get(key)
    assert got == value, f"{ref}: relations.{key} is {got!r}, not {value!r}"


@then('the row "{ref}" states no relation {key}')
def row_no_relation(context, ref, key):
    got = _row(context, ref).get("relations", {})
    assert key not in got, f"{ref}: relations.{key} is {got[key]!r}"


@then('the row "{ref}" names "{pin}" on side {side}')
def row_names_on_side(context, ref, pin, side):
    got = _row(context, ref).get("relations", {}).get(side) or []
    assert _pin_name(context, pin) in got, f"{ref}: side {side} names {got!r}, not {pin!r}"


@then('the joint "{ref}" states the mast "{mast}" on side {side}')
def joint_mast(context, ref, mast, side):
    got = _row(context, ref).get("relations", {}).get("masts", {}).get(side)
    assert got == mast, f"{ref}: the mast on side {side} is {got!r}, not {mast!r}"


@then('the joint "{ref}" states no mast on side {side}')
def joint_no_mast(context, ref, side):
    got = _row(context, ref).get("relations", {}).get("masts", {})
    assert side not in got, f"{ref}: the mast on side {side} is {got[side]!r}"


# ----------------------------------------------------------------------- rules stated before the importer has them

def _device(context, ref: str):
    """The importer's device for the symbol ``ref``, in the scenario's interlocking."""
    devs = [d for d in context.seams.interlockings[context.interlocking].devices if d.sym.ref == ref]
    assert len(devs) == 1, f"{ref}: {len(devs)} devices"
    return devs[0]


@then('the {kind} "{ref}" is on face "{face}" of "{mast}"')
def on_face(context, kind, ref, face, mast):
    """A head's or a train order lever's IND wire reaches a face pin of the train order mast device (the owner, 2026-11-08)."""
    d = _device(context, ref)
    assert d.served == f"{context.interlocking}:{mast}", f"{ref}: it serves {d.served!r}, not {mast!r}"
    assert d.part == face, f"{ref}: its part is {d.part!r}, not the face {face!r}"


@then('the lever "{ref}" binds "{pin}" to "{route}"')
def binds(context, ref, pin, route):
    got = {b.function: b.route for b in _device(context, ref).bindings}.get(pin)
    assert got == route, f"{ref}: {pin} binds {got!r}, not {route!r}"


# ----------------------------------------------------------------------- a head is a part of its mast (issue #80, #160)

@then('the head "{ref}" is head "{letter}" of "{mast}"')
def head_of(context, ref, letter, mast):
    """A head's IND wire reaches a position pin of its signal mast device, and the head is the letter that pin names
    (issue #80; ADR 0018 decision 5, approved in #160)."""
    d = _device(context, ref)
    assert d.served == f"{context.interlocking}:{mast}", f"{ref}: it serves {d.served!r}, not {mast!r}"
    assert d.part == letter, f"{ref}: it is head {d.part!r}, not {letter!r}"


@then('the head "{ref}" names no head of "{mast}"')
def head_of_none(context, ref, mast):
    d = _device(context, ref)
    assert d.served == f"{context.interlocking}:{mast}", f"{ref}: it serves {d.served!r}, not {mast!r}"
    assert d.part is None, f"{ref}: it is head {d.part!r}"


# ----------------------------------------------------------------------- encoders (issue #160)

def _encoders(context, ref: str) -> list[tuple[str, dict]]:
    """Where the encoder ``ref`` is written, and its row: ``interlocking <name>`` or ``office unit <name>``."""
    out = [(f"interlocking {n}", emit._device(e)) for n, ix in context.seams.interlockings.items() for e in ix.encoders if e.sym.ref == ref]
    return out + [(f"office unit {n}", emit._device(e)) for n, ou in context.seams.office_units.items() for e in ou.encoders if e.sym.ref == ref]


def _encoder(context, ref: str) -> dict:
    found = _encoders(context, ref)
    assert len(found) == 1, f"{ref}: written {len(found)} times"
    return found[0][1]


@then('the encoder "{ref}" is an encoder of {kind} "{name}"')
def encoder_of(context, ref, kind, name):
    got = [where for where, _ in _encoders(context, ref)]
    assert got == [f"{kind} {name}"], f"{ref}: written under {got}, not {kind} {name}"


@then('the encoder "{ref}" serves head "{letter}" of "{mast}"')
def encoder_serves_head(context, ref, letter, mast):
    rel = _encoder(context, ref).get("relations", {})
    assert (rel.get("appliance"), rel.get("part")) == (f"{context.interlocking}:{mast}", letter), f"{ref}: serves {rel.get('appliance')!r} part {rel.get('part')!r}"


@then('the encoder "{ref}" serves "{appliance}" as a whole')
def encoder_serves_whole(context, ref, appliance):
    rel = _encoder(context, ref).get("relations", {})
    assert (rel.get("appliance"), rel.get("part")) == (appliance, None), f"{ref}: serves {rel.get('appliance')!r} part {rel.get('part')!r}"


@then('the encoder "{ref}" is written with {field} "{value}"')
def encoder_given(context, ref, field, value):
    got = _encoder(context, ref).get("given", {}).get(field)
    assert got == value, f"{ref}: {field} is {got!r}, not {value!r}"


@then('the encoder "{ref}" binds "{pin}" to "{route}" on driver pin {number}, {direction}, asserted {sense}')
def encoder_binds(context, ref, pin, route, number, direction, sense):
    got = _encoder(context, ref)["relations"]["bindings"][pin]
    want = {"route": route, "pinNumber": int(number), "sense": sense, **({} if direction == "no direction" else {"direction": direction})}
    assert got == want, f"{ref}.{pin}: {got!r}, not {want!r}"


@then('the encoder "{ref}" binds "{pin}" to "{route}" on driver pin {number}, {direction}, with no sense')
def encoder_binds_no_sense(context, ref, pin, route, number, direction):
    got = _encoder(context, ref)["relations"]["bindings"][pin]
    want = {"route": route, "pinNumber": int(number), **({} if direction == "no direction" else {"direction": direction})}
    assert got == want, f"{ref}.{pin}: {got!r}, not {want!r}"


@then('the encoder "{ref}" is lamp {address} of the chain on "{route}"')
def encoder_chain(context, ref, address, route):
    got = _encoder(context, ref)["relations"]["bindings"]["CHAIN"]
    assert got.get("route") == route and got.get("chainAddress") == int(address), f"{ref}: CHAIN {got!r}"
    assert "sense" not in got and got.get("direction") == "output", f"{ref}: a chain binding is an output and states no sense: {got!r}"


@then('the encoder "{ref}" binds nothing')
def encoder_binds_nothing(context, ref):
    got = _encoder(context, ref).get("relations", {}).get("bindings")
    assert not got, f"{ref}: binds {got!r}"


@then('no encoder is written for "{ref}"')
def encoder_not_written(context, ref):
    got = _encoders(context, ref)
    assert not got, f"{ref}: written under {[w for w, _ in got]}"


# ----------------------------------------------------------------------- encoded drivers (the owner, 2026-11-10)

def _driver_keys(context) -> dict[str, str]:
    """Each driver symbol's key on its processor: ref -> address, every symbol that draws a driver included."""
    return {x.ref: a for p in context.seams.processors.values() for a, d in p.drivers.items() for x in d.syms}


@then('processor "{name}" has the drivers "{keys}"')
def has_drivers(context, name, keys):
    got = set(context.seams.processors[name].drivers)
    want = {k.strip() for k in keys.split(",")}
    assert got == want, f"{name}: drivers {sorted(got)}, not {sorted(want)}"


@then('the driver "{ref}" is keyed "{key}"')
def keyed(context, ref, key):
    got = _driver_keys(context).get(ref)
    assert got == key, f"{ref}: keyed {got!r}, not {key!r}; drivers: {sorted(set(_driver_keys(context).values()))}"


@then('the driver "{key}" on "{name}" is drawn by "{refs}"')
def drawn_by(context, key, name, refs):
    d = context.seams.processors[name].drivers[key]
    got = sorted(x.ref for x in d.syms)
    assert got == sorted(r.strip() for r in refs.split(",")), f"{key}: drawn by {got}"


@then("no driver is written with an Address")
def no_address(context):
    written = [(p, a) for p, proc in context.model["layout"]["processors"].items() for a, d in proc.get("drivers", {}).items()
               if "Address" in d.get("given", {})]
    assert not written, f"an Address is written on {written}"


# ----------------------------------------------------------------------- the side of a device (ADR 0017)

def _filed(context, ref: str) -> list[str]:
    """Where the importer filed the device ``ref``: ``office unit <name>`` or ``interlocking <name>``, once each."""
    out = [f"office unit {ou.name}" for ou in context.seams.office_units.values() for d in ou.devices if d.sym.ref == ref]
    return out + [f"interlocking {ix.name}" for ix in context.seams.interlockings.values() for d in ix.devices if d.sym.ref == ref]


@then('the device "{ref}" is a device of {kind} "{name}"')
def device_of(context, ref, kind, name):
    got = _filed(context, ref)
    assert got == [f"{kind} {name}"], f"{ref}: filed under {got}, not {kind} {name}"


def _desk_device(context, ref: str):
    devs = [d for ou in context.seams.office_units.values() for d in ou.devices if d.sym.ref == ref]
    assert len(devs) == 1, f"{ref}: {len(devs)} desk devices"
    return devs[0]


@then('the device "{ref}" is in column "{column}"')
def in_column(context, ref, column):
    got = _desk_device(context, ref).column
    assert got == column, f"{ref}: its column is {got!r}, not {column!r}"


@then('the device "{ref}" is in no column')
def in_no_column(context, ref):
    got = _desk_device(context, ref).column
    assert got is None, f"{ref}: its column is {got!r}"


# ----------------------------------------------------------------------- what a binding states (schema 3.5.0)

def _device_row(context, ref: str) -> dict:
    """The row the file states for the device symbol ``ref``, on whichever side it is filed."""
    devs = [d for u in (*context.seams.interlockings.values(), *context.seams.office_units.values()) for d in u.devices if d.sym.ref == ref]
    assert len(devs) == 1, f"{ref}: {len(devs)} devices"
    return emit._device(devs[0])


def _binding_is(context, ref, pin, route, number, direction, sense):
    got = _device_row(context, ref)["relations"]["bindings"][pin]
    want = {"route": route, "pinNumber": int(number), **({} if sense is None else {"sense": sense}),
            **({} if direction == "no direction" else {"direction": direction})}
    assert got == want, f"{ref}.{pin}: {got!r}, not {want!r}"


@then('the device "{ref}" binds "{pin}" to "{route}" on driver pin {number}, {direction}, asserted {sense}')
def binding_facts(context, ref, pin, route, number, direction, sense):
    """A binding as the file states it: the route, the driver pin's number, the logic's side and a boolean pin's
    asserted level."""
    _binding_is(context, ref, pin, route, number, direction, sense)


@then('the device "{ref}" binds "{pin}" to "{route}" on driver pin {number}, {direction}, with no sense')
def binding_facts_no_sense(context, ref, pin, route, number, direction):
    """The same, for a pin that is not boolean: no sense is stated."""
    _binding_is(context, ref, pin, route, number, direction, None)


@then('the device "{ref}" is written with {field} "{value}"')
def device_given(context, ref, field, value):
    got = _device_row(context, ref).get("given", {}).get(field)
    assert got == value, f"{ref}: {field} is {got!r}, not {value!r}"


# ----------------------------------------------------------------------- a driver's board (issue #159)

def _driver_given(context, key: str, name: str) -> dict:
    drivers = context.model["layout"]["processors"][name].get("drivers", {})
    assert key in drivers, f"{name}: no driver {key}; drivers: {sorted(drivers)}"
    return drivers[key].get("given", {})


@then('the driver "{key}" on "{name}" is written with {field} "{value}"')
def driver_given(context, key, name, field, value):
    got = _driver_given(context, key, name).get(field)
    assert got == value, f"{key} on {name}: {field} is {got!r}, not {value!r}"


@then('the driver "{key}" on "{name}" is written with no {field}')
def driver_not_given(context, key, name, field):
    got = _driver_given(context, key, name)
    assert field not in got, f"{key} on {name}: {field} is {got[field]!r}"
