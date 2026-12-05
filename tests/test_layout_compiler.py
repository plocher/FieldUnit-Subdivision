"""Gates for the milestone D KiCad importer (ADR 0009 §3.12, ADR 0008 rev 4, ADR 0011, ADR 0012 §4).

Two kinds. The rules are tested on small sources built in memory: a relation by its wire alone (the fallbacks of
ADR 0012 §4 retired), the three maps, the macro. What the reference derivation computes is tested in
``test_derive``. The relation table is tested on the SPCoast test corpus, the drawing at the pinned commit
(``tests.spcoast_corpus``), exported fresh by kicad-cli (the netlist rule, ``AGENTS.md``); the gates are skipped, never
faked, without kicad-cli or the Railroad repository.
"""
from __future__ import annotations

import collections

import unittest

from tools import layout_model
from tools.layout_compiler import emit, seams
from tools.layout_compiler.geometry import Geometry
from tools.railroad import codeline
from tools.layout_compiler.source import Net, PinRef, Symbol, from_symbols
from tests.spcoast_corpus import AVAILABLE as SPCOAST_AVAILABLE, WHY_SKIPPED, spcoast_source


def sym(ref, lib, sheet, value="", **fields):
    return Symbol(ref, f"Railroad-Office:{lib}", value, {k.replace("_", " ") if k == "CP_Name" else k: v for k, v in fields.items()}, sheet)


def net(name, *pins):
    return Net(name, tuple(PinRef(r, p) for r, p in pins))


def plant(wire_processor=True, two_processors=False, field_processor=None):
    """One interlocking on one sheet with one processor; optionally a second processor and a Processor field."""
    syms = [
        sym("RR1", "Railroad", "/", "SPCoast", Role="STRUCTURE", Kind="RAILROAD", Name="SPCoast"),
        sym("P1", "Processor", "/X/", "Alpha", Role="STRUCTURE", Kind="PROCESSOR", Name="Alpha", Board="cpNode"),
        sym("IX1", "Interlocking", "/X/", "X", Role="STRUCTURE", Kind="INTERLOCKING", Name="X", **({"Processor": field_processor} if field_processor else {})),
    ]
    if two_processors:
        syms.append(sym("P2", "Processor", "/X/", "Beta", Role="STRUCTURE", Kind="PROCESSOR", Name="Beta", Board="cpNode"))
    nets = [net("n1", ("IX1", "Processor"), ("P1", "Processor"))] if wire_processor else []
    return from_symbols(syms, nets)


def jmri_plant():
    """plant() plus MQTT wired to Alpha, the JMRI encoding wired to it, a switch 777 with a JMRI Turnout (command and
    feedback symbols) and a Mast 784EAB with a JMRI SignalMast, the drivers wired to Alpha's bus."""
    src = plant()
    for s in [
        sym("T1", "Transport-MQTT", "/X/", "MQTT", Role="TRANSPORT", Kind="MQTT", Name="MQTT"),
        sym("E1", "Encoding-JMRI", "/X/", "JMRI", Role="IO_ENCODING", Kind="JMRI", Name="JMRI"),
        sym("D1", "Device-Switch", "/X/", "777", Role="DEVICE", Appliance="switch", Name="777"),
        sym("M1", "Mast", "/X/", "784EAB", Role="DEVICE", Appliance="mast", Name="784EAB"),
        sym("J1", "Driver-JMRI-Turnout", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="TURNOUT", Address=""),
        sym("J2", "Driver-JMRI-Turnout-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="TURNOUT", Address=""),
        sym("J3", "Driver-JMRI-SignalMast", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SIGNALMAST", Address=""),
    ]:
        src.symbols[s.ref] = s
    nets = [net("m", ("D1", "M"), ("J1", "M")), net("n", ("D1", "~{N}"), ("J2", "~{N}")), net("r", ("D1", "~{R}"), ("J2", "~{R}")),
            net("i", ("M1", "IND"), ("J3", "IND")), net("t", ("E1", "Transport"), ("T1", "Transport")),
            net("bus", ("P1", "IOBus"), ("J1", "IOBus"), ("J2", "IOBus"), ("J3", "IOBus"))]
    processor = [net("n1", ("IX1", "Processor"), ("P1", "Processor"), ("T1", "Processor"))]
    return from_symbols(list(src.symbols.values()), processor + nets)


def cmri_plant(*bits, node_kind="NODE"):
    """plant() plus a CMRInet transport wired to Alpha, node 30 on it and one bit symbol per (ref, Kind, Bit) on its
    bus, each bit's D pin wired to nothing in particular. A pin's electrical type is left unstated: Kind decides."""
    src = plant()
    syms = [sym("T1", "Transport-CMRInet", "/X/", "CMRInet", Role="TRANSPORT", Kind="CMRI", Name="CMRInet"),
            sym("N1", "Driver-CMRInet-Node", "/X/", "", Role="IODRIVER", IC="CMRI", Kind=node_kind, Address="30", NodeType="C",
                InputBytes="2", OutputBytes="3")]
    syms += [sym(ref, "Driver-CMRInet-" + (kind or "IB"), "/X/", "", Role="IODRIVER", IC="CMRI", Bit=bit, **({"Kind": kind} if kind else {}))
             for ref, kind, bit in bits]
    nets = [net("n1", ("IX1", "Processor"), ("P1", "Processor"), ("T1", "Processor")), net("t", ("N1", "Transport"), ("T1", "Transport")),
            net("bus", ("N1", "IOBus"), *((ref, "IOBus") for ref, _, _ in bits))]
    return from_symbols(list(src.symbols.values()) + syms, nets)


class MastAtoms(unittest.TestCase):
    """A mast's Name is shorthand for its atoms, which the importer states (the owner, 2026-11-12): given.signal,
    given.heads and relations.facing; a Name that is not the grammar states none (mast.name); the glyph's turn must
    agree with the stated facing (geometry.facing), and gives it only where the Name does not."""

    def plant(self, name="784WBC"):
        src = plant()
        src.symbols["M1"] = sym("M1", "Signal Mast Double CONTROLLED", "/X/", name, Role="APPLIANCE", Appliance="mast", Kind="CONTROLLED", Style="double", Name=name)
        return from_symbols(list(src.symbols.values()), list(src.nets))

    def test_the_atoms_are_stated_and_the_name_is_not_read_downstream(self):
        sm = seams.resolve(self.plant())
        row = sm.trackplan.plans["X"].appliances["784WBC"]
        self.assertEqual((row["given"]["signal"], row["given"]["heads"], row["relations"]["facing"]), ("784", "B,C", "LEFT"))
        self.assertEqual(sm.report.by_code("mast.name"), [])
        sm = seams.resolve(self.plant("EastA"))
        row = sm.trackplan.plans["X"].appliances["EastA"]
        self.assertEqual([k for k in ("signal", "heads") if k in row["given"]] + [k for k in ("facing",) if k in row.get("relations", {})], [])
        self.assertEqual([d.severity for d in sm.report.by_code("mast.name")], ["missing"])

    def test_the_glyph_must_face_the_way_the_name_says(self):
        for rotation, codes, facing in ((0, [], "LEFT"), (180, ["geometry.facing"], "LEFT"), (90, [], "LEFT")):   # unturned faces LEFT; a quarter turn says nothing
            sm = seams.resolve(self.plant())
            geo = Geometry(interlockings={"X": {"appliances": {"784WBC": {"at": {"x": 0, "y": 0}, "rotation": rotation}}}})
            model = emit.emit(sm, geometry=geo)
            self.assertEqual([d.code for d in sm.report.diags if d.code == "geometry.facing"], codes, rotation)
            self.assertEqual(model["interlockings"]["X"]["appliances"]["784WBC"]["relations"]["facing"], facing, rotation)
        sm = seams.resolve(self.plant("EastA"))                       # no Name to say: the glyph's turn is the statement
        geo = Geometry(interlockings={"X": {"appliances": {"EastA": {"at": {"x": 0, "y": 0}, "rotation": 180}}}})
        self.assertEqual(emit.emit(sm, geometry=geo)["interlockings"]["X"]["appliances"]["EastA"]["relations"]["facing"], "RIGHT")


class RuleTests(unittest.TestCase):
    def test_the_wire_states_the_processor(self):
        sm = seams.resolve(plant())
        self.assertEqual(sm.interlockings["X"].processor, "Alpha")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual([d.severity for d in sm.report.diags if d.code.startswith("unit.processor")], [])

    def test_the_wire_decides_when_two_processors_share_the_sheet(self):
        sm = seams.resolve(plant(two_processors=True))
        self.assertEqual(sm.interlockings["X"].processor, "Alpha")
        self.assertFalse(sm.report.by_code("unit.processor.missing"))

    def test_no_wire_is_missing_even_with_one_processor_on_the_sheet(self):
        """ADR 0012 §4: "the one Processor on the sheet" retired; without its wire the relation is missing, not guessed."""
        for two in (False, True):
            sm = seams.resolve(plant(wire_processor=False, two_processors=two))
            self.assertIsNone(sm.interlockings["X"].processor)
            self.assertEqual([d.severity for d in sm.report.by_code("unit.processor.missing")], ["missing"])
            self.assertNotIn("relations", emit.emit(sm)["interlockings"]["X"])

    def test_a_processor_field_is_given_and_read_by_nothing(self):
        """A transport wired to Alpha whose Processor field says Beta: the field is no longer a second form (ADR 0012
        §4); it stays in given as drawn, and the anchor is the wire's."""
        src = plant(two_processors=True)
        src.symbols["T1"] = sym("T1", "Transport-MQTT", "/X/", "MQTT", Role="TRANSPORT", Kind="MQTT", Name="MQTT", Processor="Beta")
        src.nets.append(net("n2", ("T1", "Processor"), ("P2", "Processor")))
        sm = seams.resolve(from_symbols(src.symbols.values(), src.nets))
        self.assertEqual(sm.report.errors, [])
        t = emit.emit(sm)["layout"]["transports"]["MQTT"]
        self.assertEqual(t, {"given": {"Kind": "MQTT", "Processor": "Beta"}, "relations": {"anchors": ["Beta"]}})

    def test_given_is_every_stated_field_less_housekeeping_the_key_and_empty_fields(self):
        """ADR 0011 §2 and the table's D1, D2, D21: Role, KiCad's housekeeping, Pin.*, the key field and an empty or ~ field
        are not stated; every other field is, whether or not any reader consumes it."""
        drawn = sym("T1", "Transport-MQTT", "/X/", "MQTT", Role="TRANSPORT", Kind="MQTT", Name="MQTT", Broker="10.0.0.1:1883",
                    Reference="T1", Value="MQTT", Footprint="", Datasheet="~", Description="A broker", Sheetname="X",
                    Sheetfile="x.kicad_sch", ki_keywords="mqtt", **{"Pin.Processor": "IN", "Retain": "yes", "Spare": " "})
        self.assertEqual(seams.given_of(drawn), {"Kind": "MQTT", "Broker": "10.0.0.1:1883", "Retain": "yes"})
        self.assertEqual(seams.given_of(drawn, keyed=False)["Name"], "MQTT")      # a row without identity keeps its Name
        house = sym("H1", "House", "/X/", "", Role="STRUCTURE", Kind="CONTROL_POINT", CP_Name="East", Milepost="81.3")
        self.assertEqual(seams.given_of(house), {"Kind": "CONTROL_POINT", "Milepost": "81.3"})
        driver = sym("U1", "MCP23017", "/X/", "", Role="IODRIVER", IC="MCP23017", Address="0x20", frequency_hz="50")
        self.assertEqual(seams.given_of(driver), {"IC": "MCP23017", "frequency_hz": "50"})   # Address is its key (D11)

    def test_an_empty_per_pin_token_is_stated(self):
        """The owner (2026-10-28): a desk lever's empty Control.<pin> or Indication.<pin> says the pin binds no token, so
        it is kept in given as "" (an absent one means not done yet); every other empty field is still not stated."""
        lever = sym("L1", "PanelLock", "/", "835", Role="PANEL", Appliance="lever", Style="lock", Name="835", Spare="",
                    **{"Control.UNUSED": "", "Control.WLS": "835WLS", "Indication.WLK": "!835WLK", "Indication.WLQK": "~"})
        given = seams.given_of(lever, keyed=False)
        self.assertEqual(given, {"Appliance": "lever", "Style": "lock", "Name": "835", "Control.UNUSED": "",
                                 "Control.WLS": "835WLS", "Indication.WLK": "!835WLK", "Indication.WLQK": ""})
        row = emit._entity(given)
        self.assertEqual(row["given"]["Control.UNUSED"], "")
        model = emit.emit(seams.resolve(plant()))
        model["officeUnits"] = {"Desk": {"devices": [row]}}
        self.assertEqual(layout_model.errors(model), [])                       # the schema allows the empty per-pin token
        model["officeUnits"]["Desk"]["devices"][0]["given"]["Spare"] = ""
        self.assertNotEqual(layout_model.errors(model), [])                    # and no other empty field

    def test_one_entity_placed_twice_states_one_given(self):
        src = plant()
        src.symbols["T1"] = sym("T1", "Transport-MQTT", "/X/", "MQTT", Role="TRANSPORT", Kind="MQTT", Name="MQTT", Broker="a")
        src.symbols["T2"] = sym("T2", "Transport-MQTT", "/", "MQTT", Role="TRANSPORT", Kind="MQTT", Name="MQTT", Broker="b")
        sm = seams.resolve(from_symbols(src.symbols.values(), src.nets))
        self.assertEqual([d.code for d in sm.report.errors], ["entity.conflict"])

    def test_macro_expands_in_scope(self):
        src = plant()
        src.symbols["E1"] = sym("E1", "Encoding-AAR", "/", "AAR", Role="CODELINE_ENCODING", Kind="AAR", Name="AAR", Topic="ctc/<STRUCTURE:RAILROAD:Name>/codeline/")
        sm = seams.resolve(src)
        self.assertEqual(sm.encodings["AAR"].given["Topic"], "ctc/SPCoast/codeline/")

    def test_macro_with_two_in_scope_is_an_error(self):
        src = plant()
        src.symbols["RR2"] = sym("RR2", "Railroad", "/", "Other", Role="STRUCTURE", Kind="RAILROAD", Name="Other")
        src.symbols["E1"] = sym("E1", "Encoding-AAR", "/", "AAR", Role="CODELINE_ENCODING", Kind="AAR", Name="AAR", Topic="ctc/<STRUCTURE:RAILROAD:Name>/codeline/")
        sm = seams.resolve(src)
        self.assertTrue(sm.report.by_code("macro.scope"))
        self.assertTrue(all(d.severity == "error" for d in sm.report.by_code("macro.scope")))

    def test_macro_names_a_missing_field(self):
        src = plant()
        src.symbols["E1"] = sym("E1", "Encoding-AAR", "/", "AAR", Role="CODELINE_ENCODING", Kind="AAR", Name="AAR", Topic="<STRUCTURE:RAILROAD:Nope>")
        sm = seams.resolve(src)
        self.assertTrue(sm.report.by_code("macro.field"))

    def test_a_symbol_without_name_is_unnamed_never_its_value(self):
        """The owner (2026-10-25): the Value fallback is gone; a symbol without its key is reported and not written."""
        src = plant()
        src.symbols["OU1"] = sym("OU1", "OfficeUnit", "/", "Desk", Role="OFFICE_UNIT", Style="US&S")
        sm = seams.resolve(src)
        self.assertEqual(sm.office_units, {})
        self.assertTrue(sm.report.by_code("identity.name"))
        self.assertTrue(sm.report.by_code("entity.name"))

    def test_jmri_driver_is_keyed_by_kind_and_served_device(self):
        """ADR 0005 S4, R11 and the owner (2026-10-24): an encoded driver carries no address; its key is Kind.name of the
        device it serves; a Turnout's command and feedback symbols are one driver; a Mast is a row with its IND binding."""
        sm = seams.resolve(jmri_plant())
        self.assertEqual(sm.report.errors, [])
        drivers = sm.processors["Alpha"].drivers
        self.assertEqual(set(drivers), {"TURNOUT.777", "SIGNALMAST.784EAB"})
        self.assertEqual((drivers["TURNOUT.777"].kind, len(drivers["TURNOUT.777"].syms)), ("TURNOUT", 2))
        model = emit.emit(sm)
        rows = {d["derived"]["serves"]: d for d in model["interlockings"]["X"]["devices"]}
        self.assertEqual(rows["X:777"]["relations"], {"bindings": {"M": {"route": "Alpha/TURNOUT.777/M", "sense": "high"},
                                                                  "N": {"route": "Alpha/TURNOUT.777/N", "sense": "low"},
                                                                  "R": {"route": "Alpha/TURNOUT.777/R", "sense": "low"}}})
        self.assertEqual((rows["X:784EAB"]["given"], rows["X:784EAB"]["relations"]),
                         ({"Appliance": "mast", "Name": "784EAB"}, {"bindings": {"IND": {"route": "Alpha/SIGNALMAST.784EAB/IND", "sense": "high"}}}))
        self.assertFalse(sm.report.by_code("driver.address"))
        self.assertFalse(sm.report.by_code("identity.name"))
        self.assertEqual(model["layout"]["processors"]["Alpha"]["drivers"]["TURNOUT.777"], {"given": {"IC": "MQTT-JMRI", "Kind": "TURNOUT"}})
        self.assertEqual(model["layout"]["ioEncodings"]["JMRI"], {"given": {"Kind": "JMRI"}, "relations": {"transport": "MQTT", "processor": "Alpha"}})
        self.assertEqual(layout_model.errors(model), [])

    def test_a_driver_on_no_bus_is_missing_not_the_one_processor_on_the_sheet(self):
        """ADR 0012 §4: a driver's bus is its IOBus wire alone."""
        src = jmri_plant()
        sm = seams.resolve(from_symbols(src.symbols.values(), [n for n in src.nets if n.name != "bus"]))
        self.assertEqual(sm.processors["Alpha"].drivers, {})
        self.assertEqual(len(sm.report.by_code("driver.bus.missing")), 3)

    def test_a_drawn_address_is_stated_beside_the_key_the_wires_give(self):
        """The owner (2026-11-10): an encoded driver's key carries the facts the wires state; a drawn Address is a stated
        field, never the key, reported at info."""
        src = jmri_plant()
        s = src.symbols["J1"]
        src.symbols["J1"] = Symbol(s.ref, s.lib_id, s.value, {**s.fields, "Address": "MT777"}, s.sheet)
        sm = seams.resolve(src)
        self.assertEqual(set(sm.processors["Alpha"].drivers), {"TURNOUT.777", "SIGNALMAST.784EAB"})
        self.assertTrue(sm.report.by_code("driver.address.override"))
        self.assertEqual([d.code for d in sm.report.errors], ["entity.conflict"])     # the command states an Address its feedback does not
        self.assertEqual(sm.processors["Alpha"].drivers["TURNOUT.777"].given["Address"], "MT777")   # stated, not a key field

    def test_an_anonymous_device_serves_under_its_mast_pin_and_a_driver_carries_its_function_pin(self):
        """The owner (2026-11-10): Gilroy's double train order mast, two levers and two heads, yields four sensor keys and
        two mast keys; a whole-mast consumer on every position keeps the mast's key; two sensors on one lever pin are
        driver.duplicate, never a merge."""
        src = plant()
        syms = [sym("DM", "Device-TrainOrder-Mast-Double", "/X/", "Gilroy", Role="DEVICE", Appliance="train_order_mast", Name="Gilroy", **{"Pin.E": "indication", "Pin.W": "indication"}),
                sym("LE", "Local-TrainOrder", "/X/", "", Role="DEVICE", Appliance="lever", Style="train_order", **{"Pin.STOP": "binary", "Pin.SLOW": "binary"}),
                sym("HE", "Device-Head-Semaphore-UQ3", "/X/", "", Role="DEVICE", Appliance="head", Style="UQ3", **{"Pin.IND": "indication", "Pin.APP": "indication"}),
                sym("M2", "Device-Mast-Double", "/X/", "778NAB", Role="DEVICE", Appliance="mast", Name="778NAB", **{"Pin.A": "indication", "Pin.B": "indication"}),
                sym("S1", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("S2", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("S3", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("J1", "Driver-JMRI-SignalMast", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SIGNALMAST", Address=""),
                sym("J2", "Driver-JMRI-SignalMast", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SIGNALMAST", Address="")]
        nets = [net("n1", ("IX1", "Processor"), ("P1", "Processor")),
                net("bus", ("P1", "IOBus"), ("S1", "IOBus"), ("S2", "IOBus"), ("S3", "IOBus"), ("J1", "IOBus"), ("J2", "IOBus")),
                net("e", ("DM", "E"), ("LE", "IND"), ("HE", "IND")), net("es", ("LE", "~{STOP}"), ("S1", "S")), net("ew", ("LE", "~{SLOW}"), ("S2", "S"), ("S3", "S")),
                net("he", ("HE", "APP"), ("J1", "IND")), net("ab", ("M2", "A"), ("M2", "B"), ("J2", "IND"))]
        sm = seams.resolve(from_symbols(list(src.symbols.values()) + syms, nets))
        self.assertEqual(set(sm.processors["Alpha"].drivers), {"SENSOR.Gilroy.E.STOP", "SENSOR.Gilroy.E.SLOW", "SIGNALMAST.Gilroy.E", "SIGNALMAST.778NAB"})
        self.assertEqual([d.source for d in sm.report.by_code("driver.duplicate")], ["/X/Railroad-Office:Driver-JMRI-Sensor-Feedback()"])   # an encoded driver has no key attribute
        self.assertEqual(len(sm.processors["Alpha"].drivers["SENSOR.Gilroy.E.SLOW"].syms), 1)

    def test_a_driver_pin_named_like_the_device_pin_adds_nothing_and_one_named_otherwise_reads_its_function(self):
        """The owner (2026-11-11): the functions in a key come from the pin names alone. The Turnout's M, N and R on the
        switch's M, N, R keep TURNOUT.777 (one object, command and feedback); a Sensor's S on the switch's OCC is
        SENSOR.777.OCC and on the lock lever 777's pins SENSOR.777.WLK, .WLQ, .WLQK."""
        src = jmri_plant()
        d1 = src.symbols["D1"]
        src.symbols["D1"] = Symbol(d1.ref, d1.lib_id, d1.value, {**d1.fields, "Pin.M": "binary", "Pin.N": "binary", "Pin.R": "binary", "Pin.OCC": "binary"}, d1.sheet)
        syms = [sym("LL", "Local-Lock", "/X/", "777", Role="DEVICE", Appliance="lever", Style="lock", Name="777", **{"Pin.WLK": "binary", "Pin.WLQ": "binary", "Pin.WLQK": "binary"}),
                sym("K0", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("K1", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("K2", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address=""),
                sym("K3", "Driver-JMRI-Sensor-Feedback", "/X/", "", Role="IODRIVER", IC="MQTT-JMRI", Kind="SENSOR", Address="")]
        bus = next(n for n in src.nets if n.name == "bus")
        nets = [n for n in src.nets if n.name != "bus"] + [Net("bus", bus.pins + tuple(PinRef(k, "IOBus") for k in ("K0", "K1", "K2", "K3"))),
                net("occ", ("D1", "~{OCC}"), ("K0", "S")),
                net("k", ("LL", "~{WLK}"), ("K1", "S")), net("q", ("LL", "~{WLQ}"), ("K2", "S")), net("qk", ("LL", "~{WLQK}"), ("K3", "S"))]
        sm = seams.resolve(from_symbols(list(src.symbols.values()) + syms, nets))
        self.assertEqual(set(sm.processors["Alpha"].drivers), {"TURNOUT.777", "SIGNALMAST.784EAB", "SENSOR.777.OCC", "SENSOR.777.WLK", "SENSOR.777.WLQ", "SENSOR.777.WLQK"})
        self.assertEqual(len(sm.processors["Alpha"].drivers["TURNOUT.777"].syms), 2)
        self.assertEqual(sm.report.errors, [])

    def test_an_encoded_driver_without_kind_has_no_key(self):
        src = jmri_plant()
        s = src.symbols["J1"]
        src.symbols["J1"] = Symbol(s.ref, s.lib_id, s.value, {k: v for k, v in s.fields.items() if k != "Kind"}, s.sheet)
        sm = seams.resolve(src)
        self.assertTrue(sm.report.by_code("driver.kind"))
        self.assertEqual([x.ref for d in sm.processors["Alpha"].drivers.values() for x in d.syms], ["J2", "J3"])


    def test_a_cmrinet_node_and_its_bits_are_told_apart_by_kind(self):
        """The owner (2026-10-30): Kind NODE is the node, keyed by its Address; Kind IB or OB is a bit, keyed IB.n or
        OB.n by its Kind and Bit, never by the pin's electrical type; NodeType is an ordinary setting."""
        sm = seams.resolve(cmri_plant(("B1", "IB", "3"), ("B2", "OB", "3"), ("B3", "OB", "17")))
        self.assertEqual(sm.report.errors, [])
        node = sm.transports["CMRInet"].nodes["30"]
        self.assertEqual(set(node.bits), {"IB.3", "OB.3", "OB.17"})
        self.assertEqual(node.given, {"IC": "CMRI", "Kind": "NODE", "NodeType": "C", "InputBytes": "2", "OutputBytes": "3"})
        self.assertEqual(node.bits["OB.17"].given, {"IC": "CMRI", "Kind": "OB", "Bit": "17"})
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_cmrinet_driver_without_kind_is_missing(self):
        """A CMRI driver with no Kind, or one other than NODE, IB or OB, is neither the node nor a bit: missing, unwritten."""
        sm = seams.resolve(cmri_plant(("B1", None, "3"), ("B2", "SENSOR", "4"), ("B3", "IB", "5")))
        self.assertEqual([d.severity for d in sm.report.by_code("driver.kind")], ["missing", "missing"])
        self.assertEqual(set(sm.transports["CMRInet"].nodes["30"].bits), {"IB.5"})
        sm = seams.resolve(cmri_plant(("B1", "IB", "3"), node_kind=""))
        self.assertEqual(sm.transports["CMRInet"].nodes, {})
        self.assertEqual(len(sm.report.by_code("driver.kind")), 1)

    def test_a_cmrinet_bit_without_bit_has_no_key(self):
        sm = seams.resolve(cmri_plant(("B1", "IB", ""), ("B2", "OB", "1")))
        self.assertEqual([d.severity for d in sm.report.by_code("bit.number")], ["missing"])
        self.assertEqual(set(sm.transports["CMRInet"].nodes["30"].bits), {"OB.1"})

    def test_emitted_model_validates(self):
        sm = seams.resolve(plant())
        model = emit.emit(sm)
        self.assertEqual(layout_model.errors(model), [])
        self.assertEqual(layout_model.dumps(layout_model.loads(layout_model.dumps(model))), layout_model.dumps(model))

    def test_a_timetable_station_is_a_layout_entity(self):
        """The owner (2026-11-03): a Station symbol (STRUCTURE, Kind STATION) is layout.stations.<Name>, its Milepost in
        given, the interlocking whose sheet it is drawn under its relation (ADR 0004 D12), absent for one drawn under
        none. Two stations with one Name are an error; the second is not written."""
        src = plant()
        for s in [sym("ST1", "Station", "/X/", "Gilroy", Role="STRUCTURE", Kind="STATION", Name="Gilroy", Milepost="77.9"),
                  sym("ST2", "Station", "/", "Lick", Role="STRUCTURE", Kind="STATION", Name="Lick"),
                  sym("ST3", "Station", "/X/", "gilroy", Role="STRUCTURE", Kind="STATION", Name="gilroy", Milepost="78")]:
            src.symbols[s.ref] = s
        sm = seams.resolve(src)
        model = emit.emit(sm)
        self.assertEqual(model["layout"]["stations"], {"Gilroy": {"given": {"Kind": "STATION", "Milepost": "77.9"}, "relations": {"interlocking": "X"}},
                                                        "Lick": {"given": {"Kind": "STATION"}}})
        self.assertEqual([(d.severity, d.source) for d in sm.report.by_code("station.duplicate")], [("error", "/X/Railroad-Office:Station(gilroy)")])
        self.assertEqual(layout_model.errors(model), [])


@unittest.skipUnless(SPCOAST_AVAILABLE, WHY_SKIPPED)
class SPCoastRelationTable(unittest.TestCase):
    """ADR 0009 §3.12 under ADR 0012 §4: every relation of the table is stated by its wire; no fallback remains."""

    @classmethod
    def setUpClass(cls):
        cls.sm = seams.resolve(spcoast_source())
        cls.model = emit.emit(cls.sm)

    def test_every_relation_is_wired(self):
        """ADR 0012 §4's evidence: SPCoast resolves every relation by wire, so retiring the fallbacks leaves none missing."""
        retired = ("unit.processor", "office.processor", "unit.codeline", "driver.bus", "transport.anchor", "encoding.transport", "node.transport")
        self.assertEqual([str(d) for d in self.sm.report.diags if d.code.startswith(retired)], [])
        self.assertEqual([str(d) for d in self.sm.report.diags if d.code.endswith((".disagree", ".explicit_only", ".implicit_only"))], [])

    def test_units_on_their_lines(self):
        lines = {n: ix.codeline for n, ix in self.sm.interlockings.items()}
        self.assertEqual(lines["Luchessa"], "US&S 506")
        self.assertEqual({v for k, v in lines.items() if k != "Luchessa"}, {"AAR Tokens"})

    def test_units_run_on_their_processors(self):
        procs = {n: ix.processor for n, ix in self.sm.interlockings.items()}
        self.assertEqual(procs["GCaltrain"], "SPCoastApp")                # Gilroy Caltrain until Railroad eef8217
        self.assertEqual(procs["Gilroy"], "Gilroy")                   # the sheet is Gilroy since the owner's 2026-11-09 rename (a space in a processor name broke binding routes)
        for n in ("Christopher", "Corporal", "Luchessa", "Sargent", "Watsonville"):
            self.assertEqual(procs[n], n)

    def test_transports_anchored_once_per_connecting_processor(self):
        t = self.sm.transports
        self.assertEqual(t["MQTT"].anchors, {"SouthCTC", "Gilroy"})         # the office processor is SouthCTC since Railroad eef8217 (JohnCTC before)
        self.assertEqual(t["CMRInet"].anchors, {"SPCoastApp"})
        self.assertEqual(t["TimeCode"].anchors, {"SouthCTC"})

    def test_encodings_ride_their_instances(self):
        e = self.sm.encodings
        self.assertEqual((e["AAR Tokens"].transport, e["AAR Tokens"].processor), ("MQTT", "SouthCTC"))
        self.assertEqual((e["JMRI"].transport, e["JMRI"].processor), ("MQTT", "Gilroy"))
        self.assertEqual((e["US&S 506"].transport, e["US&S 506"].processor), ("TimeCode", "SouthCTC"))
        self.assertEqual((e["CMRInet"].transport, e["CMRInet"].processor), ("CMRInet", "SPCoastApp"))
        self.assertEqual(e["AAR Tokens"].given["Topic"], "ctc/SPCoast/SouthCTC/codeline/")   # the office unit is SouthCTC (owner, 2026-11-09)
        self.assertEqual(self.model["layout"]["codelines"]["AAR Tokens"]["relations"], {"transport": "MQTT", "processor": "SouthCTC"})

    def test_cmrinet_node_and_its_bits(self):
        node = self.sm.transports["CMRInet"].nodes["30"]
        self.assertEqual((node.given["NodeType"], node.input_bytes, node.output_bytes), ("C", 2, 3))
        self.assertEqual(self.model["layout"]["transports"]["CMRInet"]["nodes"]["30"]["given"],
                         {"IC": "CMRI", "Kind": "NODE", "NodeType": "C", "InputBytes": "2", "OutputBytes": "3"})
        self.assertEqual(sum(1 for a in node.bits if a.startswith("IB")), 14)
        self.assertEqual(sum(1 for a in node.bits if a.startswith("OB")), 20)
        self.assertEqual([d for d in self.sm.report.diags if d.code.startswith("node.bytes")], [])

    def test_columns_resolve_by_their_line_and_stations_follow(self):
        """The owner, 2026-10-28: a column's CP Name names a house or the interlocking; on Luchessa's US&S 506 line each
        house is a station, so its columns resolve to houses; elsewhere the interlocking is the station."""
        self.assertEqual(self.sm.office_units["SouthCTC"].processor, "SouthCTC")      # the office unit and its processor share the name since Railroad eef8217
        self.assertEqual([str(d) for d in self.sm.report.diags if d.code.startswith(("column.", "station.", "desk.station"))], [])
        columns = self.model["officeUnits"]["SouthCTC"]["columns"]
        self.assertTrue(all(c.get("derived", {}).get("interlocking") or c.get("relations", {}).get("interlocking") for c in columns.values()))
        luchessa = [c for c in columns.values() if c.get("derived", {}).get("interlocking") == "Luchessa"]
        self.assertEqual({c["derived"]["house"] for c in luchessa}, {f"Luchessa:{h}" for h in self.model["interlockings"]["Luchessa"]["houses"]})
        line = codeline.stations(self.model)
        self.assertEqual({k for k in line.stations if k[0] == "Luchessa"}, {("Luchessa", h) for h in self.model["interlockings"]["Luchessa"]["houses"]})
        self.assertEqual({k for k in line.stations if k[0] != "Luchessa"}, {(n, None) for n in self.model["interlockings"] if n != "Luchessa"})
        sends = {k[1]: v.indications for k, v in line.stations.items() if k[0] == "Luchessa"}
        for token, house in (("795T1K", "Gilroy"), ("01TK", "Gilroy"), ("799T1K", "Carnadero"), ("1NATK", "Carnadero"),
                             ("783T1K", "Luchessa"), ("NFLK", "Luchessa"), ("SFLK", "Luchessa")):
            self.assertIn(token, sends[house], house)

    def test_lamps_are_their_panel_sheets_and_membership_by_hierarchy_alone_is_a_relation(self):
        """Three-maps D6: a column without a CP Name carries relations.interlocking; every lamp carries its panel sheet's
        interlocking and nothing of a column (the owner, 2026-10-28)."""
        ou = self.model["officeUnits"]["SouthCTC"]
        self.assertEqual([n for n, c in ou["columns"].items() if ("CP Name" in c.get("given", {})) == ("relations" in c)], [])
        lamps = [d for d in ou["devices"] if d["given"]["Appliance"] == "lamp"]
        self.assertTrue(lamps)
        self.assertEqual([d for d in lamps if d.get("relations", {}).get("interlocking") not in self.model["interlockings"]], [])

    def test_a_column_reference_is_qualified_by_its_office_unit(self):
        cols = {d["relations"]["column"] for d in self.model["officeUnits"]["SouthCTC"]["devices"] if "column" in d.get("relations", {})}
        self.assertEqual(cols, {f"SouthCTC:{n}" for n in range(0, 15)})           # column 0 is GCaltrain's switch 771 (Railroad eef8217)

    def test_every_key_is_a_name_never_a_value(self):
        """The owner (2026-10-24): every symbol the compiler names carries Name = ${Value}; Value is never read. The
        anonymous head devices (Device-Head-*; #80: a head is a position on its mast, keyed by the mast and the pin its
        IND reaches) state no Name and are not asked for one, so nothing is identity.name (Railroad 0b39d49)."""
        self.assertEqual(self.sm.report.by_code("identity.name"), [])

    def test_jmri_drivers_keyed_by_object_and_device_and_masts_are_rows(self):
        gilroy = self.sm.processors["Gilroy"].drivers
        # The functions in a key come from the pin names (the owner, 2026-11-11): the Turnout's M, N, R match the switch's
        # and keep TURNOUT.777; a Sensor's S or a Light's input reads the device pin it is wired to (OCC, WLQK, LAMP).
        # The maintainer calls are named <n>MC (Railroad 0ab8dd8; MC1, MC2 before).
        self.assertEqual({k for k in gilroy if "." in k},
                         {"TURNOUT.777", "TURNOUT.781", "SENSOR.01T.OCC", "SENSOR.02T.OCC", "SENSOR.1NAT.OCC",
                          "SIGNALMAST.778NC", "SIGNALMAST.778SC", "SIGNALMAST.778NAB", "SIGNALMAST.778SAB", "LIGHT.1MC.LAMP", "LIGHT.2MC.LAMP",
                          "SENSOR.Gilroy.E.STOP", "SENSOR.Gilroy.E.SLOW", "SENSOR.Gilroy.W.STOP", "SENSOR.Gilroy.W.SLOW",   # the train order levers' and heads' keys (the owner, 2026-11-10)
                          "SIGNALMAST.Gilroy.E", "SIGNALMAST.Gilroy.W"}
                         | {f"SENSOR.{sw}.{pin}" for sw in ("777", "781") for pin in ("OCC", "NWS", "NWK", "RWS", "RWK", "WLK", "WLQ", "WLQK")})
        self.assertEqual(len(gilroy["TURNOUT.777"].syms), 2)
        self.assertEqual(self.sm.report.by_code("driver.address"), [])
        masts = [d for ix in self.model["interlockings"].values() for d in ix["devices"] if d["given"]["Appliance"] == "mast"]
        self.assertEqual(len(masts), 46)                              # Railroad eef8217: Christopher's siding dwarfs 814NA and 818SA (44 at 9fcf779, 38 at 5715653)
        self.assertEqual([r for d in masts if d["derived"]["serves"] == "Gilroy:778NC" for r in d.get("relations", {}).get("bindings", {}).items()],
                         [("A", {"route": "Gilroy/SIGNALMAST.778NC/IND", "pinNumber": 1})])   # the mast device's pin is its head letter since the anonymous-head step (#80); passive, so no direction, and of kind indication, so no sense (schema 3.5.0)

    def test_a_head_device_states_its_mast_and_its_head_letter_and_serves_it(self):
        """#80, #160: every head states the appliance it is a part of and the part, the head letter the pin its IND
        reaches names (or the face of a train order board), no Name and no Head letter; it derives its position, and
        presents the words of its Style's head model row (TypeD, H2 and UQ3 are placed, Railroad 0b39d49)."""
        heads = [d for ix in self.model["interlockings"].values() for d in ix["devices"] if d["given"]["Appliance"] == "head"]
        self.assertEqual(len(heads), 60)                              # Railroad eef8217: 58 masts' heads plus the two dwarfs' (56 at 9fcf779, 47 at 5715653)
        self.assertEqual([d for d in heads if d["relations"].get("appliance") != d["derived"].get("serves") or not d["relations"].get("part")
                          or "Name" in d["given"] or "Head" in d["given"]], [])
        signal = [d for d in heads if "position" in d["derived"]]
        self.assertEqual(len(signal), 58)                             # Gilroy's two board heads are on faces, E and W
        self.assertEqual({d["derived"]["position"] for d in signal}, {"A", "B", "C"})
        self.assertEqual({d["relations"]["part"] for d in signal}, set("ABCDEFG"))   # 774NC's pin A is head C, 840NG's head G
        gcal = self.model["interlockings"]["GCaltrain"]
        self.assertEqual([(d["relations"]["part"], d["derived"]["position"]) for d in gcal["devices"] if d["given"]["Appliance"] == "head" and d["derived"].get("serves") == "GCaltrain:774NC"], [("C", "A")])
        self.assertEqual({d["given"]["Style"] for d in heads}, {"TypeD", "H2", "UQ3"})
        self.assertEqual([d for d in signal if "presents" not in d["derived"]], [])   # a face's head presents through its lever
        self.assertEqual(self.sm.report.by_code("head.mast") + self.sm.report.by_code("head.masts") + self.sm.report.by_code("head.model")
                         + self.sm.report.by_code("head.part"), [])

    def test_every_encoder_is_a_row_beside_the_device_it_serves_with_its_bindings(self):
        """#160: 61 encoders in the corpus, each a row in its unit's encoders with the identity of the device its APP
        reaches and one binding for each hardware pin. Sargent's semaphore 836SB has two, an RGB lamp and a SERVO arm;
        Gilroy's pixel chain states each lamp's address; Watsonville's knob colours are the desk's, serving the
        selectors."""
        encoders = [(u, e) for units in ("interlockings", "officeUnits") for u, x in self.model[units].items() for e in x.get("encoders", [])]
        self.assertEqual(collections.Counter(e["given"]["Kind"] for _, e in encoders), {"3MUX2A": 44, "PIXEL_RGB": 7, "RYG": 5, "RGB": 4, "SERVO": 1})
        self.assertEqual([e for _, e in encoders if not e["relations"].get("appliance") or e["derived"].get("serves") != e["relations"]["appliance"]
                          or not e["relations"].get("bindings")], [])
        self.assertEqual(sorted(e["relations"]["appliance"] for u, e in encoders if u == "SouthCTC"), ["Watsonville:Arrival", "Watsonville:Departure"])
        sargent = self.model["interlockings"]["Sargent"]["encoders"]
        self.assertEqual(sorted(e["given"]["Kind"] for e in sargent if e["relations"]["appliance"] == "Sargent:836SB"), ["RGB", "SERVO"])
        (servo,) = [e for e in sargent if e["given"]["Kind"] == "SERVO"]
        self.assertEqual(servo["relations"], {"appliance": "Sargent:836SB", "part": "B",
                                              "bindings": {"ARM": {"route": "Sargent/0x27/A2", "pinNumber": 2, "direction": "output"}}})
        ryg = [e for e in sargent if e["relations"]["appliance"] == "Sargent:834NA"]
        self.assertEqual([e["relations"]["bindings"]["R"] for e in ryg], [{"route": "Sargent/0x26/B1", "pinNumber": 9, "direction": "output", "sense": "low"}])
        chain = sorted((e["relations"]["bindings"]["CHAIN"]["chainAddress"], e["relations"]["appliance"], e["relations"]["part"])
                       for e in self.model["interlockings"]["Gilroy"]["encoders"] if e["given"]["Kind"] == "PIXEL_RGB")
        self.assertEqual([c[0] for c in chain], [1, 2, 3, 4, 5, 6])
        self.assertEqual({e["relations"]["bindings"]["CHAIN"]["route"] for e in self.model["interlockings"]["Gilroy"]["encoders"]}, {"Gilroy/D2/D"})
        pixels = [e["relations"]["bindings"]["CHAIN"] for _, e in encoders if e["given"]["Kind"] == "PIXEL_RGB"]
        # The pinned corpus predates the library change that types CHAIN input (the owner, 2026-12-04): its CHAIN pins are
        # passive, junctions, so these bindings state no direction until the corpus is refrozen; then each is an output.
        self.assertEqual([b for b in pixels if set(b) != {"route", "pinNumber", "chainAddress"}], [])
        for code in ("encoder.serves", "encoder.serves.two", "encoder.address", "input.sources", "device.output"):
            self.assertEqual(self.sm.report.by_code(code), [], code)

    def test_layout_facts_from_the_railroad_symbol(self):
        self.assertEqual({"name": self.model["layout"]["name"], "given": self.model["layout"]["given"]},
                         {"name": "SPCoast", "given": {"Kind": "RAILROAD", "Railroad": "Southern Pacific", "Region": "Coast Line", "Era": "1960+", "Rulebook": "GCOR"}})

    def test_model_validates_and_round_trips(self):
        model = self.model
        self.assertEqual(layout_model.errors(model), [])
        text = layout_model.dumps(model)
        self.assertEqual(layout_model.dumps(layout_model.loads(text)), text)

    def test_drawing_has_no_errors_but_the_regime_findings_the_owner_is_redrawing(self):
        """The KiCad importer writes no file while an error stands. The regime findings (#113, #118: a marker inside
        interlocking limits, an unmarked piece between two regimes) are facts of the drawing the owner is redrawing
        (BEGIN CTC faces beyond Watsonville's yard, Corporal's 6.28 marker; 2026-11-10), not stale expectations: they
        are the only errors allowed here and go when the redraw lands."""
        self.assertEqual([str(d) for d in self.sm.report.errors if not d.code.startswith("regime.")], [])


if __name__ == "__main__":
    unittest.main()
