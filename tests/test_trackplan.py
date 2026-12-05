"""Scenarios for the KiCad importer's trackplan piece (semantics handoff item 2; ADR 0010 §4.1, C6; ADR 0011's three maps).

Each scenario's Given is a netlist fragment in relational form: a table of symbols with their fields, a table of
nets with their member pins. Its Then is a table of what the Layout Data Model File says. No fixture file: the
tables are the scenario. What is tested here is the importer's part: pins translated to sides, wires to
``relations``, fields to ``given``, ids, and the diagnostics about the drawing as drawn. What the rules derive from
those (circuits, control points, links, NextCP pairing, references) is tested on files alone in ``test_derive``; the
scenarios here still read ``derived`` where it shows that the importer stated enough. The SPCoast project is the
integration gate, in ``SPCoastTrackplan`` below.
"""
from __future__ import annotations

import json
import shlex
import unittest
from collections import Counter
from dataclasses import replace

from tools import layout_model
from tools.layout_compiler import emit, seams
from tools.layout_compiler.source import Net, PinRef, Symbol, from_symbols
from tools.railroad import codeline
from tests.spcoast_corpus import AVAILABLE as SPCOAST_AVAILABLE, WHY_SKIPPED, spcoast_source

SHEET = "/X/"
# The interlocking every scenario stands in: its declaration, its processor and its houses are scaffolding.
SCAFFOLD = """
IX1  | Interlocking | STRUCTURE | Kind=INTERLOCKING Name=X
P1   | Processor    | STRUCTURE | Kind=PROCESSOR Name=Alpha Board=cpNode
"""


def symbols(table: str, sheet: str = SHEET) -> list[Symbol]:
    """Rows of ``ref | library symbol | Role | Field=value ...`` (a value with spaces in double quotes)."""
    out = []
    for line in filter(str.strip, table.splitlines()):
        ref, lib, role, fields = (c.strip() for c in line.split("|"))
        kv = {}
        for tok in shlex.split(fields):
            k, _, v = tok.partition("=")
            kv[k.replace("_", " ")] = v
        out.append(Symbol(ref, f"Railroad-Trackplan:{lib}", "", {"Role": role, **kv}, sheet))
    return out


def nets(table: str) -> list[Net]:
    """Rows of ``net | REF.pin REF.pin ...``; ``REF.UNIT.pin`` is a pin drawn in a named unit."""
    out = []
    for line in filter(str.strip, table.splitlines()):
        name, members = (c.strip() for c in line.split("|"))
        out.append(Net(name, tuple(_pin(m) for m in members.split())))
    return out


def _pin(text: str) -> PinRef:
    parts = text.split(".")
    return PinRef(parts[0], parts[2], unit=parts[1]) if len(parts) == 3 else PinRef(parts[0], parts[1])


def compile_(sym_table: str, net_table: str):
    sm = seams.resolve(from_symbols(symbols(SCAFFOLD + sym_table), nets("n0 | IX1.Processor P1.Processor\n" + net_table)))
    return sm, emit.emit(sm)["interlockings"]["X"]


def codes(sm, severity: str) -> list[str]:
    return sorted(d.code for d in sm.report.diags if d.severity == severity)


def rows(ix, kind: str) -> list[dict]:
    """A track list's rows without their ids: an id is an opaque identity, not a fact a scenario states."""
    return [{k: v for k, v in r.items() if k != "id"} for r in ix["track"].get(kind, [])]


def sorted_rows(rs) -> list[str]:
    return sorted(json.dumps(r, sort_keys=True) for r in rs)


def at(sm, ref: str, side: str) -> str:
    """How the model names an unnamed row's side: the row's id (its symbol's UUID) and the side (three-maps D5, D10)."""
    return f"{sm.source.symbols[ref].uuid}.{side}"


def track_relations(ix) -> dict[str, list[str]]:
    """Every track side's relation in the interlocking, keyed by the side as a peer names it: ``X:835.C``, ``<id>.approach``."""
    out: dict[str, list[str]] = {}
    for name, a in ix.get("appliances", {}).items():
        for side, v in a.get("relations", {}).items():
            if isinstance(v, list):
                out[f"X:{name}.{side}"] = v
    for kind in ("joints", "ends", "policies"):
        for r in ix["track"].get(kind, []):
            for side, v in r.get("relations", {}).items():
                if isinstance(v, list):
                    out[f"{r.get('name') or r['id']}.{side}"] = v
    return out


def handle(sm, d) -> str:
    """What a diagnostic is on: the last part of its model path (a Name, a row id, a device index) or, for an import
    diagnostic, the fixture's handle for the one symbol its ``source`` locates (``seams.loc``: sheet and
    library:symbol(Name), never a reference), else the location itself (an anonymous head, one of several joints)."""
    if d.where:
        return d.where.rsplit("/", 1)[-1]
    at = d.source.split("; ")[0]
    found = [ref for ref, s in sm.source.symbols.items() if seams.loc(s) == at or at.startswith(seams.loc(s) + ".")]
    return found[0] if len(found) == 1 else at.rsplit("/", 1)[-1]


def diags(sm, *prefixes: str) -> list[tuple[str, str]]:
    """The diagnostics as a table of (code, what it is on): structured fields, never the message text."""
    return sorted(((d.code, handle(sm, d)) for d in sm.report.diags if d.code.startswith(prefixes)))


# One switch inside three signal joints of house East: the Sargent shape.
ONE_SWITCH = """
H1   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
SW1  | Switch_Lock      | APPLIANCE | Appliance=switch Style=lock Name=835 TC=835T1 CP_Name=East
J1   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL CP_Name=East
J2   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL CP_Name=East
J3   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL CP_Name=East
M1   | Mast_Double      | APPLIANCE | Appliance=mast Style=double Kind=CONTROLLED Name=836NAB
M2   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Kind=CONTROLLED Name=836SA
M3   | Mast_Dwarf       | APPLIANCE | Appliance=mast Style=dwarf Kind=CONTROLLED Name=836SB
TC1  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=1NAT CP_Name=East
TC2  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=1SAT CP_Name=East
TC3  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=2SAT CP_Name=East
NX1  | NextCP           | TRACK     | Kind=NEXT_CP
R1   | GCOR Rule 9.14 DoT_Right | POLICY | Kind=GCOR_RULE_9_14 Direction=RIGHT
"""
ONE_SWITCH_NETS = """
c    | SW1.C J1.A
n    | SW1.N J2.A
r    | SW1.R J3.A
w    | J1.B TC1.TC NX1.To R1.To
e1   | J2.B TC2.TC
e2   | J3.B TC3.TC
s1   | J1.SIGNAL M1.SIGNAL
s2   | J2.SIGNAL M2.SIGNAL
s3   | J3.SIGNAL M3.SIGNAL
h1   | HA.M M1.H1
h2   | HB.M M1.H2
h3   | HC.M M2.H
h4   | HD.M M3.H
"""


class Circuits(unittest.TestCase):
    def test_a_switchs_legs_carry_its_os_circuit_and_each_joint_names_the_port_it_meets(self):
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        self.assertEqual(sm.report.errors, [])
        joints = sorted((j["relations"]["mast"], j["derived"]["circuits"]["governed"], j["derived"]["circuits"]["approach"],
                         j["relations"]["governed"]) for j in ix["track"]["joints"])
        self.assertEqual(joints, [
            ("X:836NAB", "X:835T1", "X:1NAT", ["X:835.C"]),
            ("X:836SA",  "X:835T1", "X:1SAT", ["X:835.N"]),
            ("X:836SB",  "X:835T1", "X:2SAT", ["X:835.R"]),
        ])
        self.assertEqual(rows(ix, "ends"), [{"given": {"Kind": "NEXT_CP"}, "derived": {"circuits": {"track": "X:1NAT"}},
                                             "relations": {"track": sorted([at(sm, "J1", "approach"), at(sm, "R1", "track"), "X:1NAT.TC"])}}])
        self.assertEqual(rows(ix, "policies"), [{"given": {"Kind": "GCOR_RULE_9_14", "Direction": "RIGHT"}, "derived": {"circuits": {"track": "X:1NAT"}},
                                                 "relations": {"track": sorted([at(sm, "J1", "approach"), at(sm, "NX1", "track"), "X:1NAT.TC"])}}])

    def test_a_signal_joints_sides_are_approach_and_governed(self):
        """ADR 0012 §8 and the table's D15: the governed side is the symbol's A pin, where the route it protects begins;
        the approach side its B pin. Its wires and its circuits use the same names; A and B appear nowhere."""
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        j = next(j for j in ix["track"]["joints"] if j["relations"]["mast"] == "X:836SA")
        self.assertEqual(j["relations"], {"governed": ["X:835.N"], "approach": ["X:1SAT.TC"], "mast": "X:836SA"})
        self.assertEqual(j["derived"], {"circuits": {"governed": "X:835T1", "approach": "X:1SAT"}, "controlPoint": "X:East"})
        self.assertEqual(j["given"], {"Kind": "IRJ_SIGNAL", "CP Name": "East"})

    def test_a_policy_signs_and_a_next_cps_pin_is_the_track_side(self):
        """Every sign and a NextCP draw their one pin as To; the model names the side track: one meaning, one side
        name (D15). A regime marker and the current-of-traffic sign are read alike."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=1NAT
R1   | GCOR Rule 6.13 Yard Limits | POLICY | Kind=GCOR_RULE_6_13
R2   | GCOR Rule 9.14 DoT_Right | POLICY | Kind=GCOR_RULE_9_14 Direction=RIGHT
NX1  | NextCP          | TRACK     | Kind=NEXT_CP Interlocking=Lick
"""
        sm, ix = compile_(given, "w | TC1.TC R1.To R2.To NX1.To\n")
        self.assertEqual({str(r["derived"]) for r in ix["track"]["policies"] + ix["track"]["ends"]}, {str({"circuits": {"track": "X:1NAT"}})})

    def test_every_track_row_carries_its_symbols_uuid_as_its_id(self):
        """The table's D10: a row's identity is opaque and stable, the KiCad per-instance UUID of its symbol."""
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        by_ref = {s.ref: s.uuid for s in sm.source.symbols.values()}
        ids = [r["id"] for kind in ("joints", "ends", "policies") for r in ix["track"][kind]]
        self.assertEqual(sorted(ids), sorted(by_ref[r] for r in ("J1", "J2", "J3", "NX1", "R1")))

    def test_dark_track_has_no_circuit_and_an_end_names_the_port_it_meets(self):
        """Track beyond a plain joint with nothing to name it has no circuit (ADR 0013 §7.1: a regime boundary is a
        plain IRJ; the END_CTC end is retired)."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
SW1  | Switch_Manual   | APPLIANCE | Appliance=switch Style=manual Name=1
J1   | IRJ             | TRACK     | Kind=IRJ
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=2SAT
I1   | Industry        | TRACK     | Kind=INDUSTRY
I2   | Industry        | TRACK     | Kind=INDUSTRY
"""
        sm, ix = compile_(given, """
ctc  | J1.B TC1.TC
dark | J1.A SW1.C
in   | I1.EoT SW1.N
ir   | I2.EoT SW1.R
""")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(rows(ix, "joints"), [{"given": {"Kind": "IRJ"}, "derived": {"circuits": {"B": "X:2SAT"}}, "relations": {"A": ["X:1.C"], "B": ["X:2SAT.TC"]}}])
        self.assertEqual(sorted_rows(rows(ix, "ends")), sorted_rows([
            {"given": {"Kind": "INDUSTRY"}, "relations": {"EoT": ["X:1.N"]}},
            {"given": {"Kind": "INDUSTRY"}, "relations": {"EoT": ["X:1.R"]}},
        ]))
        self.assertNotIn("osCircuit", ix["appliances"]["1"].get("derived", {}))

    def test_unnamed_rows_on_dark_track_name_each_other_by_id(self):
        """The owner, 2026-10-27: a track pin's relations name every row or port its wire reaches, unnamed rows by id.
        Two unnamed rows on dark track with nothing between them state their connection; nothing is reported."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ             | TRACK     | Kind=IRJ
B1   | Bumper          | TRACK     | Kind=BUMPER
"""
        sm, ix = compile_(given, "dark | J1.A B1.EoT\n")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(diags(sm, "track"), [])
        rel = track_relations(ix)
        self.assertEqual(rel[at(sm, "J1", "A")], [at(sm, "B1", "EoT")])
        self.assertEqual(rel[at(sm, "B1", "EoT")], [at(sm, "J1", "A")])

    def test_a_derail_joins_its_switchs_circuit_and_ports_that_meet_are_a_link(self):
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=Gilroy
SW1  | Switch_Lock     | APPLIANCE | Appliance=switch Style=lock Name=795 TC=795T1 CP_Name=Gilroy
D1   | Derail          | APPLIANCE | Appliance=switch Style=derail,powered Name=795D IndicationCeiling=STOP/RESTRICTING CP_Name=Gilroy
J1   | IRJ-Signal      | TRACK     | Kind=IRJ_SIGNAL CP_Name=Gilroy
"""
        sm, ix = compile_(given, """
rr   | SW1.R D1.R
dc   | D1.C J1.A
""")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(ix["track"]["links"], [{"derived": {"ports": ["X:795.R", "X:795D.R"], "circuit": "X:795T1"}}])
        self.assertEqual(ix["track"]["joints"][0]["derived"]["circuits"], {"governed": "X:795T1"})
        self.assertEqual(ix["appliances"]["795D"], {
            "given": {"Appliance": "switch", "Style": "derail,powered", "IndicationCeiling": "STOP/RESTRICTING", "CP Name": "Gilroy"},
            "relations": {"C": [at(sm, "J1", "governed")], "R": ["X:795.R"], "switch": "X:795"},     # its switch, stated from the gang id (ADR 0003 D8; the owner, 2026-11-13)
            "derived": {"track": "X:795T1", "circuits": {"track": "X:795T1"}, "controlPoint": "X:Gilroy"}})   # no OS circuit of its own: it lies in its switch's (the owner, 2026-11-09)
        self.assertEqual(ix["appliances"]["795"]["derived"]["derails"], ["X:795D"])

    def test_a_marker_named_for_another_interlockings_circuit_is_a_consumer_row_its_neighbours_name_by_id(self):
        """The owner, 2026-10-27: Sargent's Corporal:2NAT consumes Corporal's indication 2NATK; the K is added at ingest
        and the drawing is not edited. Its neighbours name it like any local row, by its id."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ             | TRACK     | Kind=IRJ
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=Corporal:2NAT CP_Name=Corporal
TC2  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=1SAT CP_Name=East
"""
        sm, ix = compile_(given, "a | J1.A TC1.TC\nb | J1.B TC2.TC\n")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(rows(ix, "joints"), [{"given": {"Kind": "IRJ"}, "derived": {"circuits": {"B": "X:1SAT"}},
                                               "relations": {"A": [at(sm, "TC1", "TC")], "B": ["X:1SAT.TC"]}}])
        self.assertEqual(rows(ix, "consumers"), [{"given": {"Appliance": "track_circuit", "Name": "Corporal:2NAT", "CP Name": "Corporal"},
                                                  "relations": {"TC": [at(sm, "J1", "A")], "indication": "Corporal:2NATK"}}])
        self.assertEqual(sorted(ix["appliances"]), ["1SAT"])
        self.assertEqual(diags(sm, "reference"), [("reference.interlocking", "{}".format(sm.source.symbols["TC1"].uuid))])
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])



class Adjacency(unittest.TestCase):
    """The owner, 2026-10-27: a track pin's relations name every row or port its wire reaches, unnamed rows by id, so a
    reader walks the track through ``relations`` alone, never through circuit names."""

    def test_an_unnamed_approach_side_names_every_neighbour_on_its_wire(self):
        """J1's approach wire reaches a NextCP, a Rule 261 sign and the 1NAT marker: all three, sorted, none by circuit."""
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        rel = track_relations(ix)
        self.assertEqual(rel[at(sm, "J1", "approach")], sorted([at(sm, "NX1", "track"), at(sm, "R1", "track"), "X:1NAT.TC"]))
        self.assertEqual(ix["appliances"]["1NAT"]["relations"]["TC"],
                         sorted([at(sm, "J1", "approach"), at(sm, "NX1", "track"), at(sm, "R1", "track")]))
        self.assertEqual(ix["appliances"]["835"]["relations"], {"C": [at(sm, "J1", "governed")], "N": [at(sm, "J2", "governed")],
                                                                "R": [at(sm, "J3", "governed")]})
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_relations_are_symmetric(self):
        for shape, wires in ((ONE_SWITCH, ONE_SWITCH_NETS), (TWO_HOUSES, TWO_HOUSES_NETS)):
            sm, ix = compile_(shape, wires)
            rel = track_relations(ix)
            self.assertEqual([(a, b) for a, bs in rel.items() for b in bs if a not in rel.get(b, [])], [])

    def test_a_pin_never_names_its_own_symbol(self):
        """A joint whose two sides share one wire is an error, and still neither side names the other."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ             | TRACK     | Kind=IRJ
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=1SAT
"""
        sm, ix = compile_(given, "a | J1.A J1.B TC1.TC\n")
        self.assertIn("joint.loop", codes(sm, "error"))
        self.assertEqual(ix["track"]["joints"][0]["relations"], {"A": ["X:1SAT.TC"], "B": ["X:1SAT.TC"]})

    def test_the_relations_do_not_depend_on_the_order_of_the_drawing(self):
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        reordered = "\n".join(reversed(ONE_SWITCH.strip().splitlines()))
        wires = "\n".join(" | ".join((n, " ".join(reversed(m.split())))) for n, m in
                          (line.split(" | ") for line in reversed(ONE_SWITCH_NETS.strip().splitlines())))
        sm2, ix2 = compile_(reordered, wires)
        self.assertEqual(json.dumps(track_relations(ix), sort_keys=True), json.dumps(track_relations(ix2), sort_keys=True))

# Two houses, the Christopher shape: switches 813 and 815 (with 815A in its gang) on North, 817 on South; siding 01T
# between 813's R and 817's R; 815's R meets 815A's R at a plain joint. Each signal states its house on the joint or on
# the mast (the designer's choice); approach circuit 1NAT states North though South's signal bounds it.
TWO_HOUSES = """
H1   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=North
H2   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=South
SW1  | Switch_Powered   | APPLIANCE | Appliance=switch Style=powered Name=813 TC=813T1 CP_Name=North
SW2  | Switch_Powered   | APPLIANCE | Appliance=switch Style=powered Name=815 TC=815T1 CP_Name=North
SW3  | Switch_Powered   | APPLIANCE | Appliance=switch Style=powered Name=815A TC=815AT1
SW4  | Switch_Powered   | APPLIANCE | Appliance=switch Style=powered Name=817 TC=817T1 CP_Name=South
J1   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL CP_Name=North
J2   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL
J3   | IRJ-Signal       | TRACK     | Kind=IRJ_SIGNAL CP_Name=South
M1   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Name=814SA
M2   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Name=816NA CP_Name=South
M3   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Name=818NA
Q1   | IRJ              | TRACK     | Kind=IRJ
Q2   | IRJ              | TRACK     | Kind=IRJ
Q3   | IRJ              | TRACK     | Kind=IRJ
Q4   | IRJ              | TRACK     | Kind=IRJ
TC1  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=1SAT
TC2  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=01T CP_Name=North
TC3  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=2NAT
TC4  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=1NAT CP_Name=North
"""
TWO_HOUSES_NETS = """
a    | J1.A SW1.C
b    | J1.B TC1.TC
c    | SW1.R Q1.A
d    | Q1.B TC2.TC Q2.A
e    | Q2.B SW4.R
f    | SW1.N Q4.A
g    | Q4.B SW2.C
h    | SW2.R Q3.A
i    | Q3.B SW3.R
j    | SW3.C J2.A
k    | J2.B TC3.TC
l    | SW4.C J3.A
m    | J3.B TC4.TC
s1   | J1.SIGNAL M1.SIGNAL
s2   | J2.SIGNAL M2.SIGNAL
s3   | J3.SIGNAL M3.SIGNAL
"""


def control_points(ix) -> dict[str, str]:
    return {n: a.get("derived", {}).get("controlPoint", "").removeprefix("X:") for n, a in ix["appliances"].items()}


class Membership(unittest.TestCase):
    """The facts control point propagation reads, as the importer states them (the rule itself: ``test_derive``)."""

    def test_the_one_house_is_every_appliances_control_point(self):
        """Approach circuits included: a control point is the house whose field unit wires the appliance, not the
        routes its signals protect."""
        sm, ix = compile_("\n".join(l if "| House" in l else l.replace(" CP_Name=East", "") for l in ONE_SWITCH.split("\n")), ONE_SWITCH_NETS)
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(control_points(ix), {n: "East" for n in ("835", "836NAB", "836SA", "836SB", "1NAT", "1SAT", "2SAT")})
        self.assertEqual({j["derived"]["controlPoint"] for j in ix["track"]["joints"]}, {"X:East"})
        self.assertNotIn("heads", ix["appliances"]["836NAB"])                   # a mast's head positions are its field mast device's pins (#80)
        self.assertNotIn("CP Name", ix["appliances"]["835"]["given"])          # stated nowhere: derived, never written as given

    def test_two_appliances_with_one_name_are_an_error(self):
        sm, _ = compile_(ONE_SWITCH.replace("Name=836SA", "Name=836NAB"), ONE_SWITCH_NETS)
        self.assertIn("appliance.duplicate", codes(sm, "error"))

    def test_a_maintainer_call_and_its_house_each_state_their_end_of_the_wire(self):
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
H2   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=West
MC1  | MaintainerCall  | APPLIANCE | Appliance=lamp Style=maintainer_call Name=1MC
"""
        sm, ix = compile_(given, "mc | H2.MC MC1.MC\n")
        self.assertEqual(control_points(ix), {"1MC": "West"})
        self.assertEqual(ix["appliances"]["1MC"]["relations"], {"house": "X:West"})          # each holder writes its end (D8)
        self.assertEqual(ix["houses"]["West"]["relations"], {"maintainerCall": "X:1MC"})

    def test_a_virtual_circuit_lists_its_members_and_follows_them(self):
        given = TWO_HOUSES + "V1 | Track Circuit_Virtual | APPLIANCE | Appliance=track_circuit Style=virtual Name=0100T Members=1SAT,01T\n"
        sm, ix = compile_(given, TWO_HOUSES_NETS)
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(ix["appliances"]["0100T"], {
            "given": {"Appliance": "track_circuit", "Style": "virtual", "Members": "1SAT,01T"},
            "derived": {"members": ["X:1SAT", "X:01T"], "controlPoint": "X:North"}})

    def test_the_output_validates(self):
        for given, nets_ in ((ONE_SWITCH, ONE_SWITCH_NETS), (TWO_HOUSES, TWO_HOUSES_NETS)):
            sm, _ = compile_(given, nets_)
            self.assertEqual(layout_model.errors(emit.emit(sm)), [])


class OnTheTrack(unittest.TestCase):
    """A lamp's, contact's or actuator's one pin (#82): the track pins on its wire, the piece of track the derivation
    then places it on, the maintainer-call wire, and the one pin that is an error. Track with no circuit is track like
    any other (the owner, 2026-11-09)."""

    def test_through_a_switch_port_the_piece_is_named_by_the_switchs_os_circuit(self):
        given = ONE_SWITCH + "K1 | Sensor | APPLIANCE | Appliance=contact Name=HTR\n"
        sm, ix = compile_(given, ONE_SWITCH_NETS.replace("r    | SW1.R J3.A", "r    | SW1.R J3.A K1.SENSOR"))
        htr = ix["appliances"]["HTR"]
        self.assertIn("X:835.R", htr["relations"]["track"])
        self.assertEqual((htr["derived"]["track"], htr["derived"]["circuits"]), ("X:835T1", {"track": "X:835T1"}))
        self.assertEqual(diags(sm, "appliance"), [])

    def test_the_three_appliances_read_alike_whatever_their_pin_is_called(self):
        given = ONE_SWITCH + """
K1   | Sensor   | APPLIANCE | Appliance=contact Name=HTR
L1   | Lamp     | APPLIANCE | Appliance=lamp Name=NFL
A1   | Actuator | APPLIANCE | Appliance=actuator Name=HTR2
"""
        sm, ix = compile_(given, ONE_SWITCH_NETS.replace("e1   | J2.B TC2.TC", "e1   | J2.B TC2.TC K1.SENSOR L1.LAMP A1.ACTUATOR"))
        on = {n: ix["appliances"][n] for n in ("HTR", "NFL", "HTR2")}
        self.assertEqual({n: a["derived"]["track"] for n, a in on.items()}, {"HTR": "X:1SAT", "NFL": "X:1SAT", "HTR2": "X:1SAT"})
        self.assertEqual(len({tuple(a["relations"]["track"]) for a in on.values()}), 1)            # the same track pins, none of them another appliance's pin
        self.assertIn("X:1SAT.TC", on["HTR"]["relations"]["track"])
        self.assertEqual(ix["appliances"]["1SAT"]["relations"]["TC"], compile_(ONE_SWITCH, ONE_SWITCH_NETS)[1]["appliances"]["1SAT"]["relations"]["TC"])   # one-sided: no track pin names them back
        self.assertEqual(on["HTR2"]["given"], {"Appliance": "actuator"})
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_track_with_no_circuit_is_track_and_the_piece_gets_a_name(self):
        given = ONE_SWITCH + """
L1   | Lamp          | APPLIANCE | Appliance=lamp Name=NFL
L2   | Lamp          | APPLIANCE | Appliance=lamp Name=SFL
J9   | IRJ           | TRACK     | Kind=IRJ
I9   | Industry      | TRACK     | Kind=INDUSTRY Name=BeetLoader
"""
        sm, ix = compile_(given, ONE_SWITCH_NETS + "dark | J9.A L1.LAMP\nspur | J9.B I9.EoT L2.LAMP\n")
        nfl, sfl = ix["appliances"]["NFL"], ix["appliances"]["SFL"]
        self.assertEqual(sfl["derived"], {**sfl["derived"], "track": "X:BeetLoader"})          # an industry end names its track
        self.assertTrue(nfl["derived"]["track"].startswith("track@"))                          # nobody named this piece
        self.assertNotIn("circuits", nfl["derived"])
        self.assertNotIn("circuits", sfl["derived"])
        self.assertEqual(diags(sm, "appliance"), [("appliance.track.unnamed", "NFL")])        # information; no import error
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_maintainer_call_on_its_house_is_no_error_and_a_lamp_on_a_signal_wire_or_a_houses_codeline_pin_is(self):
        given = ONE_SWITCH + """
MC1  | MaintainerCall | APPLIANCE | Appliance=lamp Style=maintainer_call Name=1MC
L1   | Lamp           | APPLIANCE | Appliance=lamp Name=NFL
L2   | Lamp           | APPLIANCE | Appliance=lamp Name=SFL
"""
        sm, ix = compile_(given, ONE_SWITCH_NETS.replace("s1   | J1.SIGNAL M1.SIGNAL", "s1   | J1.SIGNAL M1.SIGNAL L1.LAMP")
                          + "mc | H1.MC MC1.MC\ncl | H1.Codeline L2.LAMP\n")
        self.assertEqual(ix["appliances"]["1MC"]["relations"], {"house": "X:East"})
        self.assertEqual([ix["appliances"][n].get("relations") for n in ("NFL", "SFL")], [None, None])
        self.assertEqual(diags(sm, "appliance"), [("appliance.track_pin", "L1"), ("appliance.track_pin", "L2")])


class Attributes(unittest.TestCase):
    def test_an_appliance_states_its_milepost(self):
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
L1   | AUXILIARY       | APPLIANCE | Appliance=lamp Name=HBA Milepost=83.4
L2   | AUXILIARY       | APPLIANCE | Appliance=lamp Name=NFLK Milepost=north
"""
        sm, ix = compile_(given, "")
        self.assertEqual(ix["appliances"]["HBA"], {"given": {"Appliance": "lamp", "Milepost": "83.4"},
                                                   "derived": {"controlPoint": "X:East"}})
        self.assertEqual(diags(sm, "milepost"), [("milepost.number", "L2")])

    def test_every_stated_field_lands_in_given_as_drawn(self):
        """A field nothing reads is kept, never dropped (the owner, 2026-10-26; ADR 0011 §2)."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
L1   | AUXILIARY       | APPLIANCE | Appliance=lamp Name=NFLK Display="North flasher" Column=7
"""
        sm, ix = compile_(given, "")
        self.assertEqual(ix["appliances"]["NFLK"]["given"], {"Appliance": "lamp", "Display": "North flasher", "Column": "7"})

    def test_an_empty_indication_is_stated_and_any_other_empty_field_is_absent(self):
        """An empty token field says there is deliberately no token; an absent one is not done yet (ADR 0008 §4.7)."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
L1   | AUXILIARY       | APPLIANCE | Appliance=lamp Name=HBA Indication= Milepost=
L2   | AUXILIARY       | APPLIANCE | Appliance=lamp Name=NFL
"""
        sm, ix = compile_(given, "")
        self.assertEqual(ix["appliances"]["HBA"]["given"], {"Appliance": "lamp", "Indication": ""})
        self.assertEqual(ix["appliances"]["NFL"]["given"], {"Appliance": "lamp"})


class Ends(unittest.TestCase):
    def test_a_named_end_is_what_a_dark_pin_meets(self):
        """Luchessa's shape (Railroad 0ddd395): a regime boundary, a plain IRJ with END CTC on the circuit side and
        Rule 6.28 beyond, and the industry on the far side with no switch and no circuit between them."""
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ             | TRACK     | Kind=IRJ
R1   | GCOR Rule 10 END_CTC | POLICY | Kind=GCOR_RULE_10
R2   | GCOR Rule 6.28 RestrictedSpeed | POLICY | Kind=GCOR_RULE_6_28
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=02T
I1   | Industry        | TRACK     | Kind=INDUSTRY Name="Gilroy Industry"
"""
        sm, ix = compile_(given, "ctc | J1.B TC1.TC R1.To\ndark | J1.A R2.To I1.EoT\n")
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(rows(ix, "joints"), [{"given": {"Kind": "IRJ"}, "derived": {"circuits": {"B": "X:02T"}},
                                               "relations": {"A": sorted([at(sm, "R2", "track"), "X:Gilroy Industry.EoT"]), "B": sorted([at(sm, "R1", "track"), "X:02T.TC"])}}])
        self.assertEqual(rows(ix, "ends"), [{"name": "X:Gilroy Industry", "given": {"Kind": "INDUSTRY"}, "relations": {"EoT": sorted([at(sm, "J1", "A"), at(sm, "R2", "track")])}}])
        self.assertEqual(sorted_rows(rows(ix, "policies")), sorted_rows([
            {"given": {"Kind": "GCOR_RULE_10"}, "derived": {"circuits": {"track": "X:02T"}}, "relations": {"track": sorted([at(sm, "J1", "B"), "X:02T.TC"])}},
            {"given": {"Kind": "GCOR_RULE_6_28"}, "relations": {"track": sorted([at(sm, "J1", "A"), "X:Gilroy Industry.EoT"])}},
        ]))
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_name_used_twice_is_an_error(self):
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
I1   | Industry        | TRACK     | Kind=INDUSTRY Name=Cannery
I2   | Industry        | TRACK     | Kind=INDUSTRY Name=Cannery
"""
        sm, _ = compile_(given, "")
        self.assertEqual(diags(sm, "track.duplicate"), [("track.duplicate", "Railroad-Trackplan:Industry(Cannery)")])   # two symbols share the location

    def test_a_next_cp_names_where_it_leads(self):
        given = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
NX1  | NextCP          | TRACK     | Kind=NEXT_CP Interlocking=Lick
NX2  | NextCP          | TRACK     | Kind=NEXT_CP
NX3  | NextCP          | TRACK     | Kind=NEXT_CP Interlocking=Hollister Style=off_layout
"""
        sm, ix = compile_(given, "")
        self.assertEqual(sorted_rows(rows(ix, "ends")), sorted_rows([{"given": {"Kind": "NEXT_CP", "Interlocking": "Lick"}}, {"given": {"Kind": "NEXT_CP"}},
                                                                     {"given": {"Kind": "NEXT_CP", "Interlocking": "Hollister", "Style": "off_layout"}}]))
        self.assertEqual(diags(sm, "next_cp.off_layout", "next_cp.drawn_neighbour"), [("next_cp.off_layout", "X")])    # Lick unmarked; Hollister marked (ADR 0013 §21 gap 7)


# A signal location in a block (ADR 0013 §6): one double joint with a mast on each side, 832T on side A and 834T on B.
DOUBLE_JOINT = """
H1   | House                         | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
TC1  | Track Circuit                 | APPLIANCE | Appliance=track_circuit Name=832T
TC2  | Track Circuit                 | APPLIANCE | Appliance=track_circuit Name=834T
J1   | IRJ-Signals                   | TRACK     | Kind=IRJ_SIGNALS
M1   | Signal Mast Single PERMISSIVE | APPLIANCE | Appliance=mast Style=single Kind=PERMISSIVE Name=831NA
M2   | Signal Mast Single PERMISSIVE | APPLIANCE | Appliance=mast Style=single Kind=PERMISSIVE Name=832SA
"""
DOUBLE_JOINT_NETS = """
a    | J1.A TC1.TC
b    | J1.B TC2.TC
sa   | J1.SIGNAL_A M1.SIGNAL
sb   | J1.SIGNAL_B M2.SIGNAL
"""


class DoubleJoint(unittest.TestCase):
    """ADR 0013 §6: IRJ_SIGNALS joins the joints. Its sides keep their names A and B; SIGNAL_A and SIGNAL_B carry its
    masts, stated as relations.masts, and are no track pins. Nothing is read from rotation."""

    def test_a_double_joint_states_a_mast_on_each_side_and_its_sides_are_a_and_b(self):
        sm, ix = compile_(DOUBLE_JOINT, DOUBLE_JOINT_NETS)
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(rows(ix, "joints"), [{"given": {"Kind": "IRJ_SIGNALS"},
                                               "relations": {"A": ["X:832T.TC"], "B": ["X:834T.TC"], "masts": {"A": "X:831NA", "B": "X:832SA"}},
                                               "derived": {"circuits": {"A": "X:832T", "B": "X:834T"}}}])
        self.assertEqual(diags(sm, "joint", "track.kind", "mast"), [("mast.device", "831NA"), ("mast.device", "832SA")])   # no field devices drawn (#80)
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_each_mast_derives_its_governed_side_from_its_pin_and_its_approach_from_the_other(self):
        _, ix = compile_(DOUBLE_JOINT, DOUBLE_JOINT_NETS)
        self.assertEqual(ix["appliances"]["831NA"]["derived"]["circuits"], {"governed": "X:832T", "approach": "X:834T"})
        self.assertEqual(ix["appliances"]["832SA"]["derived"]["circuits"], {"governed": "X:834T", "approach": "X:832T"})

    def test_two_masts_on_one_signal_pin_are_an_error_and_a_side_with_none_is_absent(self):
        sm, ix = compile_(DOUBLE_JOINT, DOUBLE_JOINT_NETS.replace("sa   | J1.SIGNAL_A M1.SIGNAL", "sa   | J1.SIGNAL_A M1.SIGNAL M2.SIGNAL")
                          .replace("sb   | J1.SIGNAL_B M2.SIGNAL\n", ""))
        self.assertEqual(diags(sm, "joint"), [("joint.masts", "J1")])
        self.assertNotIn("masts", rows(ix, "joints")[0]["relations"])
        sm, ix = compile_(DOUBLE_JOINT, DOUBLE_JOINT_NETS.replace("sb   | J1.SIGNAL_B M2.SIGNAL\n", ""))
        self.assertEqual(diags(sm, "joint"), [])
        self.assertEqual(rows(ix, "joints")[0]["relations"]["masts"], {"A": "X:831NA"})


class AcrossSheets(unittest.TestCase):
    """ADR 0013 §7.1: block track is drawn from one control point to the next, across sheets; a hierarchical label
    continues the run and pairing comes from the netlist. A track net is read across sheets: each side names the other's
    pins by their own interlocking (a marker by qualified name, an unnamed row by its id). The Corporal to Sargent shape:
    834T is drawn on Y's sheet and reaches X's double joint through the label."""

    X = """
H1   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ-Signals      | TRACK     | Kind=IRJ_SIGNALS
M1   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Kind=PERMISSIVE Name=833NA
M2   | Mast_Single      | APPLIANCE | Appliance=mast Style=single Kind=PERMISSIVE Name=834SA
TC1  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=836T
"""
    Y = """
IX2  | Interlocking     | STRUCTURE | Kind=INTERLOCKING Name=Y
P2   | Processor        | STRUCTURE | Kind=PROCESSOR Name=Beta Board=cpNode
H2   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=West
J2   | IRJ              | TRACK     | Kind=IRJ
TC2  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=834T
"""
    NETS = """
ToX  | J1.A TC2.TC J2.B
b    | J1.B TC1.TC
s1   | J1.SIGNAL_A M1.SIGNAL
s2   | J1.SIGNAL_B M2.SIGNAL
n1   | IX2.Processor P2.Processor
"""

    def setUp(self):
        syms = symbols(SCAFFOLD + self.X) + symbols(self.Y, "/Y/")
        self.sm = seams.resolve(from_symbols(syms, nets("n0 | IX1.Processor P1.Processor\n" + self.NETS)))
        self.model = emit.emit(self.sm)
        self.x, self.y = self.model["interlockings"]["X"], self.model["interlockings"]["Y"]

    def test_each_side_names_the_other_sheets_pins_by_their_own_interlocking(self):
        (j1,) = self.x["track"]["joints"]
        (j2,) = self.y["track"]["joints"]
        self.assertEqual(j1["relations"]["A"], [at(self.sm, "J2", "B"), "Y:834T.TC"])
        self.assertEqual(j1["relations"]["B"], ["X:836T.TC"])
        self.assertEqual(self.y["appliances"]["834T"]["relations"]["TC"], sorted([at(self.sm, "J1", "A"), at(self.sm, "J2", "B")]))
        self.assertEqual(j2["relations"]["B"], sorted([at(self.sm, "J1", "A"), "Y:834T.TC"]))
        self.assertEqual(j1["relations"]["masts"], {"A": "X:833NA", "B": "X:834SA"})
        self.assertEqual(diags(self.sm, "track", "joint", "appliance"), [])

    def test_the_other_sheets_marker_names_the_circuit_on_this_side_and_no_reference_is_raised(self):
        """The reference derivation's part (ADR 0013 §7.1): plain track across sheets is block track, Y's 834T names X's
        side A, and 833NA governs over it."""
        (j1,) = self.x["track"]["joints"]
        self.assertEqual(j1["derived"]["circuits"], {"A": "Y:834T", "B": "X:836T"})
        self.assertEqual(self.x["appliances"]["833NA"]["derived"]["circuits"], {"governed": "Y:834T", "approach": "X:836T"})
        self.assertEqual(self.x["appliances"]["834SA"]["derived"]["circuits"], {"governed": "X:836T", "approach": "Y:834T"})
        self.assertEqual(self.y["track"]["joints"][0]["derived"]["circuits"], {"B": "Y:834T"})
        self.assertEqual(diags(self.sm, "reference", "circuit"), [])
        self.assertNotIn("consumers", self.x["track"])


class Boundary(unittest.TestCase):
    """ADR 0013 §10: a boundary track circuit is a detector at a joint, Appliance track_circuit with Style boundary, its
    A and B on the two nets there. It is an appliance with relations.A and .B; it names no circuit (the marker on each
    net does), and its derived circuits are what it counts toward, in A, B order."""

    BOUNDARY = "TC3  | Track Circuit IR Boundary | APPLIANCE | Appliance=track_circuit Style=boundary Name=833T Indication=833TK\n"
    NETS = DOUBLE_JOINT_NETS.replace("a    | J1.A TC1.TC", "a    | J1.A TC1.TC TC3.A").replace("b    | J1.B TC2.TC", "b    | J1.B TC2.TC TC3.B")

    def test_a_boundary_is_an_appliance_on_the_two_nets_at_its_joint_and_names_no_circuit(self):
        sm, ix = compile_(DOUBLE_JOINT + self.BOUNDARY, self.NETS)
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(ix["appliances"]["833T"], {
            "given": {"Appliance": "track_circuit", "Style": "boundary", "Indication": "833TK"},
            "relations": {"A": sorted([at(sm, "J1", "A"), "X:832T.TC"]), "B": sorted([at(sm, "J1", "B"), "X:834T.TC"])},
            "derived": {"circuits": {"A": "X:832T", "B": "X:834T"}, "controlPoint": "X:East"}})
        self.assertEqual(list(ix["appliances"]["833T"]["derived"]["circuits"]), ["A", "B"])
        self.assertEqual(rows(ix, "joints")[0]["derived"]["circuits"], {"A": "X:832T", "B": "X:834T"})   # the markers name them
        self.assertEqual(rows(ix, "joints")[0]["relations"]["A"], sorted([at(sm, "J1", "A").replace(at(sm, "J1", "A"), "X:832T.TC"), "X:833T.A"]))
        self.assertEqual(diags(sm, "circuit", "track"), [])
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_boundary_with_no_marker_on_a_side_leaves_that_side_dark_rather_than_naming_it(self):
        sm, ix = compile_(DOUBLE_JOINT.replace("TC2  | Track Circuit                 | APPLIANCE | Appliance=track_circuit Name=834T\n", "") + self.BOUNDARY,
                          self.NETS.replace(" TC2.TC", ""))
        self.assertEqual(ix["appliances"]["833T"]["derived"]["circuits"], {"A": "X:832T"})
        self.assertEqual(rows(ix, "joints")[0]["derived"]["circuits"], {"A": "X:832T"})
        self.assertEqual(diags(sm, "circuit"), [])

    def test_both_pins_on_one_wire_are_shorted(self):
        sm, _ = compile_(DOUBLE_JOINT + self.BOUNDARY, self.NETS.replace(" TC3.B", "").replace(" TC3.A", " TC3.A TC3.B"))
        self.assertEqual(diags(sm, "track.shorted"), [("track.shorted", "TC3")])


class Plates(unittest.TestCase):
    """ADR 0013 §5: a plate (RULE_290_G, RULE_290_R) is a POLICY whose To pin sits on a mast's SIGNAL net. Its row
    states the mast and no track side; that the mast is PERMISSIVE is the derivation's check."""

    PLATE = "PL1  | Signal Mast Plate-G | POLICY | Kind=RULE_290_G\n"

    def test_a_plate_states_the_mast_on_its_net_and_no_track(self):
        sm, ix = compile_(DOUBLE_JOINT + self.PLATE, DOUBLE_JOINT_NETS.replace("sb   | J1.SIGNAL_B M2.SIGNAL", "sb   | J1.SIGNAL_B M2.SIGNAL PL1.To"))
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(rows(ix, "policies"), [{"given": {"Kind": "RULE_290_G"}, "relations": {"mast": "X:832SA"}}])
        self.assertEqual(diags(sm, "plate", "joint", "track"), [])
        self.assertNotIn("PL1.To", str(track_relations(ix)))
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_plate_on_no_mast_or_on_a_controlled_mast_is_an_error(self):
        sm, ix = compile_(DOUBLE_JOINT + self.PLATE, DOUBLE_JOINT_NETS + "x    | PL1.To TC2.TC\n")
        plate = sm.source.symbols["PL1"].uuid                               # a rule check names the row by its id
        self.assertEqual(diags(sm, "plate"), [("plate.mast", plate)])
        self.assertNotIn("relations", rows(ix, "policies")[0])
        sm, _ = compile_(DOUBLE_JOINT.replace("Kind=PERMISSIVE Name=832SA", "Kind=CONTROLLED Name=832SA") + self.PLATE,
                         DOUBLE_JOINT_NETS.replace("sb   | J1.SIGNAL_B M2.SIGNAL", "sb   | J1.SIGNAL_B M2.SIGNAL PL1.To"))
        self.assertEqual(diags(sm, "plate"), [("plate.mast", plate)])
        self.assertEqual([d.severity for d in sm.report.by_code("plate.mast")], ["error"])


class Checks(unittest.TestCase):
    """What only the drawing shows, as one scenario: (code, the symbol it names)."""

    def check(self, sym_table: str, net_table: str, want: list[tuple[str, str]]):
        sm, _ = compile_(sym_table, net_table)
        self.assertEqual([x for x in diags(sm, *{c for c, _ in want}) if x[0] in {c for c, _ in want}], want)

    def test_two_masts_on_one_signal_joint(self):
        self.check(ONE_SWITCH, ONE_SWITCH_NETS.replace("s2   | J2.SIGNAL M2.SIGNAL", "s2   | J2.SIGNAL M2.SIGNAL M3.SIGNAL")
                   .replace("s3   | J3.SIGNAL M3.SIGNAL\n", ""), [("joint.masts", "Railroad-Trackplan:IRJ-Signal()")])   # one of three unnamed joints: located by symbol

class References(unittest.TestCase):
    """A qualified name for another interlocking's thing is one-sided (the owner, 2026-10-27): the importer writes no
    appliance for it. A marker is a consumer row (``Circuits``); a switch is named by its port. ``test_derive`` checks
    that each resolves."""

    def test_a_switch_reference_is_named_by_its_port_is_an_error_and_an_unwired_one_is_reported(self):
        """The owner, 2026-10-28: track wired to another interlocking's switch is an error (``reference.track``)."""
        given = """
H1   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ              | TRACK     | Kind=IRJ
SW1  | Switch_Lock      | APPLIANCE | Appliance=switch Style=lock Name=Y:5
L1   | AUXILIARY        | APPLIANCE | Appliance=lamp Name=Y:SFLK
"""
        sm, ix = compile_(given, "a | J1.A SW1.R\n")
        self.assertEqual(ix["track"]["joints"][0]["relations"], {"A": ["Y:5.R"]})
        self.assertNotIn("appliances", ix)
        self.assertEqual(diags(sm, "reference"), [("reference.track", "X"), ("reference.unwritten", "L1")])
        self.assertEqual([d.severity for d in sm.report.by_code("reference.unwritten")], ["warning"])

    CONSUMER = """
H1   | House           | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
J1   | IRJ             | TRACK     | Kind=IRJ
TC1  | Track Circuit   | APPLIANCE | Appliance=track_circuit Name=Corporal:2NAT {}
"""

    def test_a_consumer_reads_its_indication_field_and_falls_back_to_its_name_at_info(self):
        """The owner, 2026-10-28: a remote consumer marker's token is its Indication field (``${Name}K`` to be a library
        macro), qualified in the scope its Name names; without one, its Name and K, reported so the unconverted show."""
        for field, token, legacy in (("Indication=2NATXK", "Corporal:2NATXK", []), ("Indication=Corporal:2NATK", "Corporal:2NATK", []),
                                     ("", "Corporal:2NATK", [("consumer.legacy_token", "TC1")])):
            sm, ix = compile_(self.CONSUMER.format(field), "a | J1.A TC1.TC\n")
            self.assertEqual(ix["track"]["consumers"][0]["relations"]["indication"], token, field)
            self.assertEqual(diags(sm, "consumer"), legacy, field)
            self.assertEqual([d.severity for d in sm.report.by_code("consumer.legacy_token")], ["info"] if legacy else [])


class Shorted(unittest.TestCase):
    def test_two_track_pins_of_one_symbol_on_one_wire_are_an_error(self):
        """The owner, 2026-10-28: a switch's N and R wired to each other with nothing between; a correct drawing has
        insulated joints between them. The relations cannot state it, since a pin never names its own symbol."""
        sm, ix = compile_(ONE_SWITCH, ONE_SWITCH_NETS.replace("n    | SW1.N J2.A\nr    | SW1.R J3.A", "n    | SW1.N SW1.R J2.A J3.A"))
        self.assertEqual(diags(sm, "track.shorted"), [("track.shorted", "SW1")])
        self.assertNotIn("X:835.N", ix["appliances"]["835"]["relations"]["R"])
        sm, _ = compile_(ONE_SWITCH, ONE_SWITCH_NETS)
        self.assertEqual(diags(sm, "track.shorted"), [])


class TrainOrder(unittest.TestCase):
    """A train order board (Appliance train_order; the owner, 2026-11-03, 2026-11-08): an operator-controlled non-vital
    indicator at a timetable station, Style single or double as drawn, with no pins. Its faces are the pins of its
    field mast device (Appliance train_order_mast): a head or a fascia lever (Appliance lever, Style train_order) whose
    IND wire reaches a face pin is that face's. The importer's part: the appliance row with its station relation, each
    head's and lever's mast and face, the lever's bindings, and the diagnostics about the drawing."""

    STATION = """
ST1  | Station          | STRUCTURE | Kind=STATION Name=Gilroy Milepost=77.9
H1   | House            | STRUCTURE | Kind=CONTROL_POINT CP_Name=East
TC1  | Track Circuit    | APPLIANCE | Appliance=track_circuit Name=1NAT
NX1  | NextCP           | TRACK     | Kind=NEXT_CP Interlocking=Lick
"""
    SIGNAL = "TO1  | Train Order Mast Double | APPLIANCE | Appliance=train_order Style=double Name=Gilroy Station=Gilroy\n"
    TRACK = "w | TC1.TC NX1.To\n"
    FIELD = """
DM1  | Device-TrainOrder-Mast-Double | DEVICE   | Appliance=train_order_mast Name=Gilroy
HE   | Device-Head-Semaphore-UQ      | DEVICE   | Appliance=head Style=UQ
HW   | Device-Head-Semaphore-UQ      | DEVICE   | Appliance=head Style=UQ
LE   | Local-TrainOrder              | DEVICE   | Appliance=lever Style=train_order
LW   | Local-TrainOrder              | DEVICE   | Appliance=lever Style=train_order
X1   | Driver-I2C-MAX7311            | IODRIVER | IC=MAX7311 Address=0x20
"""
    BUS = "bus | P1.IOBus X1.IOBus\n"
    FACES = "e | DM1.E HE.IND LE.IND\nw | DM1.W HW.IND LW.IND\nes | LE.STOP X1.A0\nel | LE.SLOW X1.A1\nws | LW.STOP X1.A2\n"

    @staticmethod
    def by_ref(sm, ix) -> dict[str, dict]:
        return {d.sym.ref: row for d, row in zip(sm.interlockings["X"].devices, ix["devices"])}

    def test_the_board_is_an_appliance_with_its_station_and_no_heads(self):
        sm, ix = compile_(self.STATION + self.SIGNAL, self.TRACK)
        self.assertEqual(sm.report.errors, [])
        to = ix["appliances"]["Gilroy"]
        self.assertEqual(to["given"], {"Appliance": "train_order", "Style": "double", "Station": "Gilroy"})
        self.assertEqual(to["relations"], {"station": "Gilroy"})                            # facing is the geometry's; none in a fragment
        self.assertNotIn("heads", to)                                                        # the trackplan symbol has no pins
        self.assertEqual(emit.emit(sm)["layout"]["stations"]["Gilroy"], {"given": {"Kind": "STATION", "Milepost": "77.9"}, "relations": {"interlocking": "X"}})
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_its_faces_are_its_field_masts_pins_each_with_its_head_and_its_lever(self):
        """The owner, 2026-11-08: a head's or a lever's IND wire reaches a face pin of the train order mast device; the
        lever's STOP and SLOW bind to the driver pins their wires reach; the mast device itself binds nothing."""
        sm, ix = compile_(self.STATION + self.SIGNAL + self.FIELD, self.TRACK + self.BUS + self.FACES)
        self.assertEqual(sm.report.errors, [])
        self.assertEqual(diags(sm, "train_order.", "head.", "lever."), [])
        devs = self.by_ref(sm, ix)
        self.assertEqual(devs["DM1"], {"given": {"Appliance": "train_order_mast", "Name": "Gilroy"}, "derived": {"serves": "X:Gilroy"}})
        self.assertEqual(devs["HE"]["relations"], {"appliance": "X:Gilroy", "part": "E"})
        self.assertEqual(devs["HW"]["relations"], {"appliance": "X:Gilroy", "part": "W"})
        self.assertEqual(devs["LE"]["relations"], {"appliance": "X:Gilroy", "part": "E", "bindings": {"SLOW": {"route": "Alpha/0x20/A1", "sense": "high"},
                                                                                       "STOP": {"route": "Alpha/0x20/A0", "sense": "high"}}})
        self.assertEqual(devs["LW"]["relations"], {"appliance": "X:Gilroy", "part": "W", "bindings": {"STOP": {"route": "Alpha/0x20/A2", "sense": "high"}}})
        self.assertEqual({r: d["derived"] for r, d in devs.items() if r != "X1"}, {r: {"serves": "X:Gilroy"} for r in ("DM1", "HE", "HW", "LE", "LW")})
        self.assertEqual(layout_model.errors(emit.emit(sm)), [])

    def test_a_lever_wired_to_no_face_is_missing_and_to_two_faces_an_error(self):
        """Not yet drawn, then wrong (the owner, 2026-11-08). A head on two face pins is head.masts, as on two masts."""
        sm, ix = compile_(self.STATION + self.SIGNAL + self.FIELD, self.TRACK + self.BUS + "es | LE.STOP X1.A0\n")
        self.assertEqual(diags(sm, "lever."), [("lever.face", "Railroad-Trackplan:Local-TrainOrder()")] * 2)   # anonymous levers: located by symbol
        self.assertEqual(sm.report.by_code("lever.face")[0].severity, "missing")
        self.assertNotIn("mast", self.by_ref(sm, ix)["LE"].get("relations", {}))
        sm, ix = compile_(self.STATION + self.SIGNAL + self.FIELD, self.TRACK + self.BUS + "ew | DM1.E DM1.W LE.IND\n")
        self.assertEqual(diags(sm, "lever.faces"), [("lever.faces", "Railroad-Trackplan:Local-TrainOrder()")])   # anonymous: located by symbol
        (d,) = sm.report.by_code("lever.faces")
        self.assertEqual(d.severity, "error")
        self.assertIn("2 faces of train order mast 'Gilroy' (E, W)", d.text)
        sm, _ = compile_(self.STATION + self.SIGNAL + self.FIELD, self.TRACK + "ew | DM1.E DM1.W HE.IND\n")
        self.assertEqual(diags(sm, "head.masts"), [("head.masts", "Railroad-Trackplan:Device-Head-Semaphore-UQ()")])   # anonymous: located by symbol
        self.assertEqual(diags(sm, "head.letter", "identity.name"), [])                            # a head is anonymous (#80)

    def test_a_pin_on_the_track_is_an_error(self):
        sm, ix = compile_(self.STATION + self.SIGNAL, "w | TC1.TC NX1.To TO1.H\n")
        self.assertEqual(diags(sm, "train_order.track"), [("train_order.track", "TO1")])
        self.assertEqual(ix["track"]["ends"][0]["relations"]["track"], ["X:1NAT.TC"])     # the H pin is no track pin


class Locations(unittest.TestCase):
    def test_a_derived_diagnostic_keeps_its_model_path_and_the_importer_adds_the_symbol(self):
        """10c: derive names the model path; the importer appends the sheet and library:symbol(Name), never a KiCad
        reference (the owner, 2026-11-13)."""
        sm, _ = compile_(ONE_SWITCH, ONE_SWITCH_NETS.replace("s3   | J3.SIGNAL M3.SIGNAL\n", ""))
        (d,) = sm.report.by_code("mast.joint")
        self.assertEqual(d.where, "interlockings/X/appliances/836SB")
        self.assertEqual(d.source, "/X/Railroad-Trackplan:Mast_Dwarf(836SB)")
        self.assertTrue(str(d).endswith("at /X/Railroad-Trackplan:Mast_Dwarf(836SB)"))
        (d,) = [d for d in sm.report.by_code("next_cp.interlocking")]
        self.assertTrue(d.where.startswith("interlockings/X/track/ends/") and d.source == "/X/Railroad-Trackplan:NextCP()")   # a row has no Name: its id is in where

    def test_an_import_diagnostic_is_located_in_the_drawing_not_the_model(self):
        """ADR 0012 §3.3: an import diagnostic's location is in KiCad terms, in ``source``; it has no model path."""
        sm, _ = compile_(ONE_SWITCH, ONE_SWITCH_NETS.replace("n    | SW1.N J2.A\nr    | SW1.R J3.A", "n    | SW1.N SW1.R J2.A J3.A"))
        (d,) = sm.report.by_code("track.shorted")
        self.assertEqual((d.where, d.entities), ("", ()))
        self.assertEqual(d.source, "/X/Railroad-Trackplan:Switch_Lock(835)")

    def test_the_importer_locates_every_party_of_a_relationship(self):
        """ADR 0012 §3.3: a rule check names every entity it is about; the importer locates each in the drawing."""
        sm, _ = compile_(ONE_SWITCH.replace("Name=836SB", "Name=836SAB"), ONE_SWITCH_NETS)
        (d,) = sm.report.by_code("mast.letters")
        self.assertEqual(d.entities, ("interlockings/X/appliances/836SAB", "interlockings/X/appliances/836SA"))
        self.assertEqual(d.source, "/X/Railroad-Trackplan:Mast_Dwarf(836SAB); /X/Railroad-Trackplan:Mast_Single(836SA)")
        self.assertTrue(str(d).endswith("[interlockings/X/appliances/836SAB]  at /X/Railroad-Trackplan:Mast_Dwarf(836SAB); "
                                        "/X/Railroad-Trackplan:Mast_Single(836SA)"))


def trackplan_ref(sm, interlocking: str) -> str:
    """The reference of the one NextCP whose Interlocking field names ``interlocking``."""
    refs = [s.ref for s in sm.source.symbols.values() if s.kind == "NEXT_CP" and s.get("Interlocking") == interlocking]
    assert len(refs) == 1, refs
    return refs[0]


@unittest.skipUnless(SPCOAST_AVAILABLE, WHY_SKIPPED)
class SPCoastTrackplan(unittest.TestCase):
    """The integration gate: the trackplan of the corpus project, as the relation table's trackplan rows read it."""

    @classmethod
    def setUpClass(cls):
        cls.sm = seams.resolve(spcoast_source())
        cls.model = emit.emit(cls.sm)

    def ix(self, name):
        return self.model["interlockings"][name]

    def test_with_the_kind_its_symbol_will_state_each_pca9685_carries_only_what_suits_its_board(self):
        """Issue #159: the corpus predates Kind on the two PCA9685 symbols. Stated as the library will state it (SERVO on
        Driver-I2C-PCA9685-Servo, PWM on Driver-I2C-PCA9685-PWM), Sargent's 0x27 carries switch 1's motor and a
        semaphore's servo encoder (ARM), 0x26 the lamps of its masts behind encoders, and nothing is on the wrong board;
        Kind is written beside IC."""
        kinds = {"Railroad-HardwareIO:Driver-I2C-PCA9685-Servo": "SERVO", "Railroad-HardwareIO:Driver-I2C-PCA9685-PWM": "PWM"}
        src = self.sm.source
        syms = [replace(s, fields={**s.fields, "Kind": kinds[s.lib_id]}) if s.lib_id in kinds else s for s in src.symbols.values()]
        sm = seams.resolve(from_symbols(syms, src.nets))
        self.assertEqual([str(d) for d in sm.report.by_code("driver.flavor") + sm.report.by_code("driver.kind")], [])
        drivers = emit.emit(sm)["layout"]["processors"]["Sargent"]["drivers"]
        self.assertEqual({a: drivers[a]["given"] for a in ("0x26", "0x27")},
                         {"0x26": {"IC": "PCA9685", "Kind": "PWM"}, "0x27": {"IC": "PCA9685", "Kind": "SERVO"}})
        wired = {(kinds[src.symbols[p.ref].lib_id], src.symbols[q.ref].role)                     # (board, what is on it)
                 for net in src.nets for p in net.pins if src.symbols[p.ref].lib_id in kinds and p.pin != "IOBus"
                 for q in net.others(p.ref) if src.symbols[q.ref].role in ("DEVICE", "ENCODER")}
        self.assertEqual(wired, {("SERVO", "DEVICE"), ("SERVO", "ENCODER"), ("PWM", "ENCODER")})  # the check had something to check

    def test_every_mast_stands_on_one_signal_joint_and_has_its_control_point(self):
        masts = [(i, n, a) for i, ix in self.model["interlockings"].items() for n, a in ix.get("appliances", {}).items() if a["given"]["Appliance"] == "mast"]
        automatic = sorted((i, n) for i, n, a in masts if a["given"].get("Kind") in ("ABSOLUTE", "PERMISSIVE"))
        self.assertEqual(automatic, [("Corporal", "832NA"), ("Corporal", "832SA"), ("Sargent", "834NA"), ("Sargent", "834SA")])
        self.assertEqual([(i, n) for i, n, a in masts if ("controlPoint" in a.get("derived", {})) == ((i, n) in automatic)], [])   # ADR 0013 §5
        joints = [j for ix in self.model["interlockings"].values() for j in ix.get("track", {}).get("joints", []) if j["given"]["Kind"] == "IRJ_SIGNAL"]
        self.assertEqual(len(joints), 38)                                   # Railroad eef8217: Christopher's siding dwarfs 814NA and 818SA (36 at 9fcf779)
        self.assertEqual([j for j in joints if "mast" not in j.get("relations", {}) or "controlPoint" not in j["derived"]], [])
        self.assertEqual([j for j in joints if set(j["derived"].get("circuits", {})) - {"approach", "governed"}], [])

    def test_every_track_row_has_its_own_id(self):
        ids = [r["id"] for ix in self.model["interlockings"].values() for k in ("joints", "ends", "policies") for r in ix.get("track", {}).get(k, [])]
        # IRJ, IRJ_SIGNAL, IRJ_SIGNALS; NEXT_CP, BUMPER, INDUSTRY; policies by Kind with the one plate. Railroad eef8217:
        # the interlockings share their block circuits by hierarchical nets, so of the 16 NextCPs only the two off-layout
        # ends remain, Luchessa's to Hollister and GCaltrain's to Lick (drawn on the South-cTc sheet, placed by its
        # track net NMT, the owner 2026-11-11); Christopher's siding is a controlled siding (two dwarf signal joints in place
        # of two plain IRJs, its 6.28 marker gone); Gilroy's and Corporal's 6.28 markers are gone; GCaltrain keeps one
        # yard-limits marker behind its RegimeBoundary joint (a plain IRJ by Kind). The CTC boundaries are plain IRJs
        # with a marker each side (Railroad 0ddd395). Railroad 0ab8dd8: Watsonville's two LADDER markers (#145) and its
        # staging tracks under GCOR 6.13 yard limits; GCaltrain's yard limits on 01T to 03T only, its switches under CTC.
        kinds = Counter(r["given"]["Kind"] for ix in self.model["interlockings"].values() for k in ("joints", "ends", "policies") for r in ix.get("track", {}).get(k, []))
        self.assertEqual({k: v for k, v in kinds.items() if not k.startswith("GCOR_")}, {"IRJ": 55, "IRJ_SIGNAL": 38, "IRJ_SIGNALS": 2, "NEXT_CP": 2, "BUMPER": 3, "INDUSTRY": 5, "RULE_290_G": 1, "LADDER": 2})
        self.assertEqual({k: v for k, v in kinds.items() if k.startswith("GCOR_")}, {"GCOR_RULE_9_14": 10, "GCOR_RULE_10": 21, "GCOR_RULE_14": 2, "GCOR_RULE_6_13": 10, "GCOR_RULE_6_28": 1})
        self.assertEqual(len(ids), sum(kinds.values()))
        self.assertEqual(len(set(ids)), len(ids))

    def test_every_appliance_has_its_control_point_and_no_chain_is_broken(self):
        self.assertEqual([d for d in self.sm.report.diags if d.code.startswith("control_point")], [])
        self.assertEqual([(i, n) for i, ix in self.model["interlockings"].items() for n, a in ix.get("appliances", {}).items()
                          if "controlPoint" not in a.get("derived", {}) and a["given"].get("Kind") not in ("ABSOLUTE", "PERMISSIVE")
                          and a["given"]["Appliance"] != "train_order"], [])                # never in a control point (the owner, 2026-11-03)

    def test_the_blocks_are_shared_nets_and_the_next_cps_left_lead_off_the_layout(self):
        """Railroad eef8217: the interlockings share their block circuits through hierarchical nets, one circuit per shared
        net named by the station whose processor reads it, so a neighbour's joint stands on it; the two NextCPs left
        lead off the layout, Luchessa's to Hollister on its own sheet and GCaltrain's to Lick, drawn on the South-cTc
        sheet above every interlocking and placed by its track net NMT (``trackplan.placements``, the owner 2026-11-11)."""
        ends = {i: (e["given"], e["derived"]["circuits"]) for i, ix in self.model["interlockings"].items() for e in ix["track"].get("ends", []) if e["given"]["Kind"] == "NEXT_CP"}
        self.assertEqual(ends, {"GCaltrain": ({"Kind": "NEXT_CP", "Interlocking": "Lick", "Style": "off_layout"}, {"track": "GCaltrain:1SAT"}),
                                "Luchessa": ({"Kind": "NEXT_CP", "Interlocking": "Hollister", "Style": "off_layout"}, {"track": "Luchessa:3NAT"})})
        self.assertEqual(self.sm.source.symbols[trackplan_ref(self.sm, "Lick")].sheet, "/South-cTc/")
        self.assertEqual(self.sm.report.by_code("next_cp.pair") + self.sm.report.by_code("next_cp.off_layout") + self.sm.report.by_code("trackplan.unit"), [])
        shared = {n: sorted({c for j in ix["track"]["joints"] for c in j["derived"].get("circuits", {}).values() if not c.startswith(n + ":")})
                  for n, ix in self.model["interlockings"].items()}
        self.assertEqual(shared, {"Christopher": ["Luchessa:1NAT", "Luchessa:2NAT"], "Corporal": ["Christopher:1NAT", "Christopher:2NAT"],
                                  "GCaltrain": [], "Gilroy": ["GCaltrain:1NAT"], "Luchessa": ["Gilroy:1NAT"],
                                  "Sargent": ["Corporal:834T"], "Watsonville": ["Sargent:1NAT"]})

    def test_a_desk_lamp_consumes_the_neighbours_circuit_as_a_remote_indication(self):
        """Railroad eef8217: the station that does not read a shared circuit shows it from the other's indication; four
        lamps were retargeted with the shared nets, beside the six of the Corporal to Sargent block and Luchessa's traffic."""
        lamps = sorted((d["given"]["Indication"], d["relations"]["interlocking"]) for d in self.model["officeUnits"]["SouthCTC"]["devices"]
                       if d["given"]["Appliance"] == "lamp" and ":" in d["given"].get("Indication", ""))
        self.assertEqual(lamps, [("Christopher:1NATK", "Corporal"), ("GCaltrain:1NATK", "Gilroy"), ("Luchessa:1NATK", "Christopher"), ("Luchessa:2NATK", "Christopher"),
                                 ("Luchessa:NFLK", "Gilroy"), ("Luchessa:SFLK", "Gilroy"), ("Watsonville:02TK", "Corporal"), ("Watsonville:837T1K", "Sargent"),
                                 ("Watsonville:NFLK", "Corporal"), ("Watsonville:SFLK", "Corporal")])
        self.assertEqual(self.sm.report.by_code("reference.indication"), [])

    def test_luchessas_industry_lead_is_beyond_a_regime_boundary(self):
        """Railroad 0ddd395: a plain IRJ with END CTC on the circuit side (02T) and Rule 6.28 beyond, where the one-ended
        lead to Gilroy Industry lies under its own regime (ADR 0013 §7.1)."""
        ix = self.ix("Luchessa")
        industry = next(e for e in ix["track"]["ends"] if e.get("name") == "Luchessa:Gilroy Industry")
        joint = next(j for j in ix["track"]["joints"] if f"{j['id']}.A" in industry["relations"]["EoT"])
        self.assertEqual((joint["given"], joint["derived"]), ({"Kind": "IRJ"}, {"circuits": {"B": "Luchessa:02T"}}))
        signs = {p["given"]["Kind"]: p for p in ix["track"]["policies"] if p["given"]["Kind"].startswith("GCOR_RULE_") and p["given"]["Kind"] != "GCOR_RULE_9_14"}
        self.assertEqual(signs["GCOR_RULE_6_28"]["relations"]["track"], sorted([f"{joint['id']}.A", "Luchessa:Gilroy Industry.EoT"]))
        self.assertIn(f"{joint['id']}.B", signs["GCOR_RULE_10"]["relations"]["track"])
        pieces = {p["derived"]["name"]: p["derived"] for p in ix["track"]["pieces"]}
        self.assertEqual(pieces["Luchessa:Gilroy Industry"], {"name": "Luchessa:Gilroy Industry", "regime": "GCOR_RULE_6_28", "by": "marker"})
        self.assertEqual(pieces["Luchessa:02T"], {"name": "Luchessa:02T", "circuit": "Luchessa:02T", "regime": "GCOR_RULE_10", "by": "marker"})

    def test_the_beet_loader_and_gcaltrains_yard_carry_their_regimes(self):
        """Railroad 0ddd395: TWC beyond Corporal's and Sargent's boundaries, where the Beet Loader tracks rejoin the two
        sheets. Railroad 0ab8dd8: GCaltrain's yard limits are marked on the three bumper tracks 01T to 03T alone; its
        switches' circuits 773T1 and 775T1 carry CTC markers, and 771T1 and the mains inherit CTC (ADR 0013 §7.1). Railroad
        c3309a5: the joint between 771T1 and 773T1 is a plain IRJ, RegimeBoundary "no" (both sides are CTC), and no
        joint of GCaltrain states a regime boundary."""
        for name in ("Corporal", "Sargent"):
            pieces = {p["derived"]["name"]: p["derived"] for p in self.ix(name)["track"]["pieces"]}
            self.assertEqual(pieces[f"{name}:1T1"], {"name": f"{name}:1T1", "circuit": f"{name}:1T1", "regime": "GCOR_RULE_14", "by": "marker"}, name)
        gc = self.ix("GCaltrain")
        self.assertEqual({p["derived"]["name"][10:]: (p["derived"]["regime"][10:], p["derived"]["by"]) for p in gc["track"]["pieces"]},
                         {"773T1": ("10", "marker"), "775T1": ("10", "marker"), "01T": ("6_13", "marker"), "02T": ("6_13", "marker"), "03T": ("6_13", "marker"),
                          "771T1": ("10", "inherited"), "1NAT": ("10", "inherited"), "1SAT": ("10", "inherited")})
        self.assertEqual([j for j in gc["track"]["joints"] if j["given"].get("RegimeBoundary") == "yes"], [])
        irj = [j for j in gc["track"]["joints"] if j["derived"].get("circuits") == {"A": "GCaltrain:771T1", "B": "GCaltrain:773T1"}]
        self.assertEqual([(j["given"]["Kind"], j["given"].get("RegimeBoundary")) for j in irj], [("IRJ", "no")])

    def test_sargents_hot_box_alarm_states_its_milepost(self):
        self.assertEqual(self.ix("Sargent")["appliances"]["HBA"]["given"]["Milepost"], "83.5")      # moved in Railroad 0ddd395

    def test_sargents_os_circuit_is_on_its_three_signal_joints(self):
        joints = [j for j in self.ix("Sargent")["track"]["joints"] if j["given"]["Kind"] == "IRJ_SIGNAL"]
        self.assertEqual(sorted((j["derived"]["circuits"]["governed"], j["relations"]["governed"][0]) for j in joints),
                         [("Sargent:835T1", "Sargent:835.C"), ("Sargent:835T1", "Sargent:835.N"), ("Sargent:835T1", "Sargent:835.R")])

    def test_luchessa_houses_and_its_derail(self):
        a = self.ix("Luchessa")["appliances"]
        self.assertEqual({n: a[n]["derived"]["controlPoint"] for n in ("783", "795", "795D", "799")},
                         {"783": "Luchessa:Luchessa", "795": "Luchessa:Gilroy", "795D": "Luchessa:Gilroy", "799": "Luchessa:Carnadero"})
        self.assertEqual(self.ix("Luchessa")["track"]["links"], [{"derived": {"ports": ["Luchessa:795.R", "Luchessa:795D.R"], "circuit": "Luchessa:795T1"}}])

    def test_every_track_relation_is_named_back_across_the_file(self):
        """The owner, 2026-10-27: symmetric adjacency on the drawing, consumer rows included; since the block POC a track net
        is read across sheets (ADR 0013 §7.1, Railroad 31954c5), so a pin another interlocking names (Sargent's 834 joint
        names Corporal:834T.TC) names it back from its own interlocking, and every pin named is a pin of the file."""
        rel = {}
        for name, ix in self.model["interlockings"].items():
            for n, a in ix.get("appliances", {}).items():
                rel.update({f"{name}:{n}.{side}": v for side, v in a.get("relations", {}).items() if isinstance(v, list)})
            for kind in ("joints", "ends", "policies", "consumers"):
                for r in ix.get("track", {}).get(kind, []):
                    rel.update({f"{r.get('name') or r['id']}.{side}": v for side, v in r.get("relations", {}).items() if isinstance(v, list)})
        self.assertEqual([(a, b) for a, bs in rel.items() for b in bs if b not in rel], [])
        self.assertEqual([(a, b) for a, bs in rel.items() for b in bs if a not in rel[b]], [])
        self.assertEqual([a for a, bs in rel.items() if any(b.rsplit(".", 1)[0] == a.rsplit(".", 1)[0] for b in bs)], [])
        across = sorted({(a.partition(":")[0], b.partition(":")[0]) for a, bs in rel.items() for b in bs
                         if ":" in a and ":" in b and a.partition(":")[0] != b.partition(":")[0]})
        self.assertEqual(across, [("Corporal", "Sargent"), ("Sargent", "Corporal")])      # the one block drawn across sheets

    def test_no_cross_interlocking_consumer_is_drawn_today(self):
        """Sargent's consumer of Corporal:2NATK went with the block POC (Railroad 56ff2e1, 2a1696e): the track between
        Corporal and Sargent is drawn, not paired, so no interlocking draws a marker named for another's circuit, no
        reference is raised, and no track relation names a thing outside the file's interlockings."""
        refs = {n: ix["track"].get("consumers", []) for n, ix in self.model["interlockings"].items()}
        self.assertEqual({n: cs for n, cs in refs.items() if cs}, {})
        self.assertNotIn("2NATK", codeline.stations(self.model).stations[("Corporal", None)].indications)
        # No reference finding: Corporal's and Sargent's switch 1 share their N and R legs through the Beet Loader labels,
        # two crew-worked switches on one spur, which no interlocking claims (the owner, 2026-11-13).
        self.assertEqual([(d.code, d.severity, d.where) for d in self.sm.report.diags if d.code.startswith("reference")], [])
        foreign = [b for ix in self.model["interlockings"].values() for k in ("joints", "ends", "policies")
                   for r in ix["track"].get(k, []) for v in r.get("relations", {}).values() if isinstance(v, list) for b in v
                   if ":" in b and not b.startswith(tuple(f"{n}:" for n in self.model["interlockings"]))]
        self.assertEqual(foreign, [])

    def test_the_poc_signal_locations_are_double_joints_with_a_mast_on_each_side(self):
        """ADR 0013 §2 and §6 (Railroad 2a1696e, 31954c5): 832 on Corporal's sheet, 834 on Sargent's; each mast's governed
        side is the side its pin names. 834T is drawn on Corporal's sheet and reaches Sargent's 834 joint through the
        ToSargentMT / ToCorporalMT labels (§7.1; ``test_the_block_track_is_read_across_sheets``)."""
        double = {n: [j for j in self.ix(n)["track"]["joints"] if j["given"]["Kind"] == "IRJ_SIGNALS"] for n in ("Corporal", "Sargent")}
        self.assertEqual({n: [j["relations"]["masts"] for j in js] for n, js in double.items()},
                         {"Corporal": [{"A": "Corporal:832NA", "B": "Corporal:832SA"}], "Sargent": [{"A": "Sargent:834NA", "B": "Sargent:834SA"}]})
        self.assertEqual(double["Corporal"][0]["derived"]["circuits"], {"A": "Corporal:832T", "B": "Corporal:834T"})
        self.assertEqual(self.ix("Corporal")["appliances"]["832NA"]["derived"]["circuits"], {"governed": "Corporal:832T", "approach": "Corporal:834T"})
        self.assertEqual(self.ix("Corporal")["appliances"]["832SA"]["derived"]["circuits"], {"governed": "Corporal:834T", "approach": "Corporal:832T"})
        self.assertEqual(self.ix("Sargent")["appliances"]["834SA"]["derived"]["circuits"]["governed"], "Sargent:836T")
        plates = [(n, p["given"]["Kind"], p["relations"].get("mast")) for n, ix in self.model["interlockings"].items()
                  for p in ix["track"].get("policies", []) if p["given"]["Kind"].startswith("RULE_290")]
        self.assertEqual(plates, [("Sargent", "RULE_290_G", "Sargent:834SA")])      # the one plate drawn: on a PERMISSIVE mast
        self.assertEqual(self.sm.report.by_code("plate.mast"), [])
        boundary = self.ix("Corporal")["appliances"]["833T"]                   # the detector at 832, on 832T and 834T
        self.assertEqual((boundary["given"]["Style"], boundary["derived"]["circuits"]), ("boundary", {"A": "Corporal:832T", "B": "Corporal:834T"}))
        self.assertIn("Corporal:833T.A", double["Corporal"][0]["relations"]["A"])
        self.assertEqual(self.sm.report.by_code("circuit.names"), [])             # the boundary names no circuit
        self.assertEqual(self.sm.report.by_code("mast.joint") + self.sm.report.by_code("track.kind"), [])

    def test_the_block_track_is_read_across_sheets(self):
        """ADR 0013 §7.1 (Railroad 31954c5): Corporal's 834T runs through ToSargentMT to Sargent's 834 double joint, whose
        side A names Corporal:834T.TC and Corporal's 833T boundary, derives Corporal:834T, and 834NA governs over it;
        Corporal's 834T names the joint's pin by its id. Plain track across sheets is block track: no reference.track,
        no consumer, no token. No NextCP stands on drawn block track (next_cp.drawn) and no PERMISSIVE mast governs
        over a powered switch (mast.powered): both counts are zero on this drawing."""
        s, c = self.ix("Sargent"), self.ix("Corporal")
        joint = next(j for j in s["track"]["joints"] if j["given"]["Kind"] == "IRJ_SIGNALS")
        self.assertEqual(sorted(x for x in joint["relations"]["A"] if ":" in x), ["Corporal:833T.B", "Corporal:834T.TC"])
        self.assertEqual(joint["derived"]["circuits"], {"A": "Corporal:834T", "B": "Sargent:836T"})
        self.assertEqual(s["appliances"]["834NA"]["derived"]["circuits"], {"governed": "Corporal:834T", "approach": "Sargent:836T"})
        self.assertIn(f"{joint['id']}.A", c["appliances"]["834T"]["relations"]["TC"])
        self.assertEqual(c["appliances"]["833T"]["derived"]["circuits"], {"A": "Corporal:832T", "B": "Corporal:834T"})
        self.assertEqual(self.sm.report.by_code("reference.track") + self.sm.report.by_code("reference.marker"), [])
        self.assertEqual(len(self.sm.report.by_code("next_cp.drawn")), 0)
        self.assertEqual(len(self.sm.report.by_code("mast.powered")), 0)
        # Railroad eef8217: switch.lever on Watsonville's twelve powered switches 3 to 25 only (GCaltrain's 771 has its
        # lever on column 0, Gilroy's locks 777 and 781 their Local-Lock levers, so no switch.lock.local). Railroad
        # 0b39d49: Gilroy's JMRI encoding states JMRI.SignalSystem = SPTCO-1969, so its six SIGNALMAST drivers derive
        # jmriSignalSystem and no driver.jmri.signal_system is left (six at eef8217, #85). Every piece has a regime. No
        # warning: Hollister is marked off_layout and no mast lacks its Kind. #80 (2026-11-12): the heads are anonymous
        # positions, so the 60 identity.name and 58 head.letter are retired; every mast has a field mast device with
        # its heads wired (no mast.device), no pin carries two heads (no head.position) and no mast states Indications
        # (no mast.presents); the drawing is 0b39d49's (Railroad 97be8aa moved only symbols/manual.html and the README).
        # Railroad 87f6aa4, the drawing of 520c509 (2026-11-13): mast.lever on the fifteen CONTROLLED masts whose signal
        # number has no desk lever (Gilroy's 778, Sargent's 836, Watsonville's 840; Corporal's 828 has its lever on
        # column 11 since the renumber); no lever.masts; no warning (reference.switches retired 2026-11-13). Railroad
        # 0ab8dd8: Sargent's 836 has its lever on column 13, so twelve are left (Gilroy's 778, Watsonville's 840).
        # Issue #145: Watsonville's twelve switches are those of its Arrival and Departure ladders, which their
        # selectors work, so no switch.lever is left.
        missing = Counter(d.code for d in self.sm.report.diags if d.severity == "missing")
        self.assertEqual({k: v for k, v in missing.items() if k.startswith("switch.")}, {})
        # Railroad c3309a5 (issue #145): Watsonville has one CODE button,
        # on column 14, and the PanelSelectors are in no column (no Column pin), so no device.column is left. Both
        # selectors' choices go to station Watsonville, sent by column 14's CODE button. ADR 0017 decision 2: they are
        # bound to SouthCTC/0x50 and 0x51, the office unit's processor, so they are SouthCTC's devices, drawn on
        # Watsonville's panel sheet (relations.interlocking), and nothing says the sheet disagrees.
        # Issue #159 (2026-12-04): a PCA9685 states which board it is in Kind, SERVO or PWM, and the corpus drawing
        # predates it, so Sargent's two boards, 0x26 and 0x27, report driver.kind until the corpus is refrozen past
        # the Railroad edit that adds Kind. Nothing wired to either is on the wrong board.
        self.assertEqual(set(missing), {"mast.lever", "driver.kind"})
        self.assertEqual(sorted(d.text.split(":")[0] for d in self.sm.report.by_code("driver.kind")),
                         ["driver PCA9685 0x26 on Sargent", "driver PCA9685 0x27 on Sargent"])
        self.assertEqual(self.sm.report.by_code("driver.flavor"), [])
        # Schema 3.5.0: a binding states its direction from the device pin's type. A signal mast device's position pins are
        # passive, junctions and not boundaries (the owner, 2026-11-14), so the six bound to Gilroy's JMRI SIGNALMAST
        # drivers state none, and that is no finding.
        self.assertEqual(self.sm.report.by_code("binding.direction") + self.sm.report.by_code("device.invert.kind"), [])
        # The owner, 2026-11-14: a selector's controls are functions, not tokens. Station Watsonville
        # receives the control functions NORMAL and REVERSE of each ladder switch, 3 to 25; its lever controls are its levers' alone.
        watsonville = codeline.stations(self.model).stations[("Watsonville", None)]
        self.assertEqual(sorted(watsonville.functions, key=lambda f: (int(f.appliance), f.word)),
                         [codeline.Function(str(n), p, "control") for n in range(3, 26, 2) for p in ("NORMAL", "REVERSE")])
        self.assertEqual(sorted(watsonville.controls), ["837NWS", "837RWS", "838HS", "838NGS", "838SGS"])
        self.assertEqual(self.sm.report.by_code("device.column"), [])
        desk = self.model["officeUnits"]["SouthCTC"]["devices"]
        self.assertEqual([d for d in self.ix("Watsonville")["devices"] if d["given"].get("Appliance") == "selector"], [])
        self.assertEqual(self.sm.report.by_code("device.side.sheet"), [])
        selectors = {d["given"]["Name"]: d["derived"] for d in desk if d["given"].get("Appliance") == "selector"}
        self.assertEqual({d["given"]["Name"]: d["relations"].get("interlocking") for d in desk if d["given"].get("Appliance") == "selector"},
                         {"Arrival": "Watsonville", "Departure": "Watsonville"})
        self.assertEqual({n: (d["station"], d["code"], d["inputs"]["send"]) for n, d in selectors.items()},
                         {n: ("Watsonville", "SouthCTC:14", "SouthCTC/0x2D/B5") for n in ("Arrival", "Departure")})
        self.assertEqual({n: (d["inputs"]["value"], d["inputs"]["lock"]) for n, d in selectors.items()},
                         {n: (f"SouthCTC/{a}/VALUE", f"SouthCTC/{a}/BUTTON") for n, a in (("Arrival", "0x50"), ("Departure", "0x51"))})
        # Deferred past MVP (the owner, 2026-11-14): the knob lamps, each PanelSelector's COLOR pin and its Encoder-RGB,
        # are drawn unbound. Railroad c3309a5 binds only VALUE and BUTTON, and the unbound lamps raise no finding.
        self.assertEqual({d["given"]["Name"]: sorted(d["relations"]["bindings"]) for d in desk
                          if d["given"].get("Appliance") == "selector"}, {n: ["BUTTON", "VALUE"] for n in ("Arrival", "Departure")})
        self.assertEqual(sorted(d.where.rsplit("/", 1)[-1] for d in self.sm.report.by_code("mast.lever")),
                         sorted(["778NAB", "778NC", "778SAB", "778SC"] + [f"840N{c}" for c in "ABCDEFG"] + ["840SA"]))
        self.assertEqual(self.sm.report.by_code("lever.masts"), [])
        self.assertEqual(self.sm.report.by_code("mast.device") + self.sm.report.by_code("head.position") + self.sm.report.by_code("mast.presents"), [])
        self.assertEqual(self.model["layout"]["ioEncodings"]["JMRI"]["given"]["JMRI.SignalSystem"], "SPTCO-1969")
        jmri_masts = {k: v["derived"]["jmriSignalSystem"] for k, v in self.model["layout"]["processors"]["Gilroy"]["drivers"].items() if v["given"].get("Kind") == "SIGNALMAST"}
        self.assertEqual(jmri_masts, {f"SIGNALMAST.{m}": "SPTCO-1969" for m in ["778NAB", "778NC", "778SAB", "778SC", "Gilroy.E", "Gilroy.W"]})
        self.assertEqual(self.sm.report.counts(), {"error": 0, "warning": 0, "info": 7, "missing": 14})   # 12 before #159's driver.kind on Sargent's two PCA9685 boards; 130 before #80; 12 missing before mast.lever; 29 before the Corporal renumber; 26 before #145's ladders and the live drawing's one CODE
        self.assertEqual(sorted(d.entities[0] for d in self.sm.report.by_code("regime.limits")), [f"interlockings/{n}" for n in sorted(self.model["interlockings"])])

    def test_a_mast_states_its_kind_or_is_reported_missing(self):
        """ADR 0013 §5. The library's mast symbols carry a fixed Kind (Railroad 1695d48), but that commit touched no placed
        field: a placement states its Kind only once it is updated from the library, which the owner's edits and the
        edits/add_mast_kind.py sweep of 2026-11-03 did for every placement. As of Railroad eef8217 all 42 masts state
        theirs: the four PERMISSIVE automatics of the Corporal to Sargent block and 38 CONTROLLED, Christopher's siding
        dwarfs 814NA and 818SA among them. Nothing is reported, and nothing is inferred: a mast with no Kind would be
        ``mast.kind`` at missing."""
        masts = {(i, n): a["given"].get("Kind") for i, ix in self.model["interlockings"].items() for n, a in ix.get("appliances", {}).items()
                 if a["given"]["Appliance"] == "mast"}
        self.assertEqual(len(masts), 42)
        self.assertEqual({(i, a["given"].get("Style")) for (i, n), a in ((k, self.ix(k[0])["appliances"][k[1]]) for k in masts) if n in ("814NA", "818SA")}, {("Christopher", "dwarf")})
        self.assertEqual(sorted(v for v in masts.values() if v == "PERMISSIVE"), ["PERMISSIVE"] * 4)
        self.assertEqual({v for v in masts.values()}, {"CONTROLLED", "PERMISSIVE"})
        self.assertEqual(self.sm.report.by_code("mast.kind"), [])

    def test_no_circuit_carries_two_names(self):
        self.assertEqual(self.sm.report.by_code("circuit.names") + self.sm.report.by_code("circuit.name.disagree"), [])


if __name__ == "__main__":
    unittest.main()
