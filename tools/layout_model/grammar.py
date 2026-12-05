"""Names and Styles as the rules read them: the one definition the reference derivation and the domain libraries share.

ADR 0003: a mast is its signal (lever and side) plus its heads' letters, ascending (rules 6 and 7): that reading is the
KiCad importer's alone (``mast_atoms``; the owner, 2026-11-12: the Name is a label composed of stated atoms, and
neither the reference derivation nor any consumer reads it). A gang id is a switch
name less its trailing letter, and the switch named by the id alone leads the gang (D8). ADR 0013 §4: "powered" is the
seam word, a switch or derail whose position the field unit knows and may move, never "has a motor"; a CP Name makes
nothing powered. The owner, 2026-11-09: a derail is a switch with the word ``derail`` in its Style, and the switch
vocabulary names its regime; a dependent derail (D8: its gang id names a switch gang) takes its switch's regime. The
owner, 2026-11-13: which switch a derail follows is stated, ``relations.switch``, which the KiCad importer reads once
from the drawn gang id (``derail_switch``); the derivation and every consumer read the stated relation (``depends_on``)
and never a derail's Name.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

POWERED = frozenset({"powered", "dual", "local"})   # the field unit knows and may move the points (ADR 0013 §4)
LOCKED = frozenset({"lock"})                       # an electric lock on a hand-throw switch: WLK/WLQK, not NWK/RWK
UNPOWERED = frozenset({"manual", "manual_sensed", "spring"}) | LOCKED   # by hand; may lie in a station-to-station block (ADR 0013 §4)
REGIMES = POWERED | UNPOWERED                      # the switch words; one of them states how a switch or derail is worked
HAND = UNPOWERED - LOCKED                          # worked by hand with no lever device at all
DERAIL = "derail"
LADDER = "LADDER"                                  # a ladder marker's Kind, a POLICY on its start leg (issue #145)
SELECTOR = "selector"                              # the device that serves a ladder by its Name, a knob's ordered choices (issue #145)
# A driver chip that is built as one of several boards states which in its Kind, and every function pin of a board is
# of one capability (issue #159; the owner, 2026-12-04): a PCA9685 is a servo driver (SERVO, position pins) or an LED
# PWM driver (PWM, level pins). By IC, then Kind, that capability. The symbol lint checks a library's pin contract
# against it; the KiCad importer checks what is wired to the board.
DRIVER_FLAVORS = {"PCA9685": {"SERVO": "position", "PWM": "level"}}


def driver_flavor(ic: str, kind: str):
    """(the board's Kind as this table spells it, its pins' capability) for a chip built as several boards, or None
    when ``kind`` names none of them. Case is not compared (the owner, 2026-12-04: the importer is not case sensitive,
    though we write the values in upper case); the value is written to the file as drawn."""
    for board, capability in DRIVER_FLAVORS.get(ic, {}).items():
        if board.casefold() == (kind or "").strip().casefold():
            return board, capability
    return None
LEVER = re.compile(r"^\d+")
MAST_NAME = re.compile(r"^(0?[1-9]\d{0,3}[LRNSEW])([A-Z]+)$")
GANG = re.compile(r"(?<=\d)[A-Z]$")
# ADR 0003 D1: a drawing uses N/S, E/W or L/R as local policy decides, with one fixed mapping: Left = North and West,
# Right = South and East. The code uses LEFT and RIGHT; the drawn letter stays in the name.
DIRECTION = {"L": "LEFT", "N": "LEFT", "W": "LEFT", "R": "RIGHT", "S": "RIGHT", "E": "RIGHT"}


def direction_of(letter: str) -> str | None:
    """The direction a drawn letter names, ``LEFT`` or ``RIGHT`` (ADR 0003 D1); None for any other letter."""
    return DIRECTION.get(letter)


def styles(given: dict[str, str]) -> list[str]:
    return sorted(x.strip() for x in given.get("Style", "").split(",") if x.strip())


def _given(name: str, appliances: dict[str, dict[str, Any]]) -> dict[str, str]:
    return appliances.get(name, {}).get("given", {})


def is_switch(given: dict[str, str]) -> bool:
    return given.get("Appliance") == "switch"


def is_derail(given: dict[str, str]) -> bool:
    """A derail: a switch with the word ``derail`` in its Style (the owner, 2026-11-09), ports C and R."""
    return is_switch(given) and DERAIL in styles(given)


def regime_word(given: dict[str, str]) -> str | None:
    """The one switch word a switch or derail states in its Style (``powered``, ``dual``, ``local``, ``lock``,
    ``manual_sensed``, ``manual``, ``spring``); None when it states none or more than one."""
    words = REGIMES & set(styles(given))
    return next(iter(words)) if len(words) == 1 else None


def derail_switch(name: str, switches: Iterable[str]) -> str | None:
    """The switch a drawn derail Name says it follows (ADR 0003 D8: its gang id names a switch or lock gang of the
    interlocking): among ``switches``, the names of the interlocking's switches and locks, the one named by the id alone,
    else the gang's first member by name. None for an independent derail (``5``, ``5D`` with no switch 5). For the KiCad
    importer, which states it as ``relations.switch``; nothing else reads a derail's Name (the owner, 2026-11-13)."""
    lead = GANG.sub("", name)
    gang = sorted(s for s in switches if GANG.sub("", s) == lead)
    return None if not gang else lead if lead in gang else gang[0]


def depends_on(name: str, appliances: dict[str, dict[str, Any]]) -> str | None:
    """The switch a dependent derail follows, as stated: its ``relations.switch``, by bare name (the owner, 2026-11-13;
    ADR 0003 D8 is the importer's reading). None for an independent derail (none stated), for a derail whose stated
    switch is no switch or lock of the interlocking (``derail.switch`` reports it; the derail is then read as drawn, on
    its own) and for anything that is no derail."""
    a = appliances.get(name, {})
    if not is_derail(a.get("given", {})):
        return None
    lead = (a.get("relations", {}).get("switch") or "").rpartition(":")[2]
    g = _given(lead, appliances)
    return lead if lead and is_switch(g) and not is_derail(g) else None


def regime(name: str, appliances: dict[str, dict[str, Any]]) -> str | None:
    """How a switch or derail is worked: its own switch word, or for a dependent derail its switch's, whatever its own
    word says (the owner, 2026-11-09). None for a switch that states no word and for anything that is no switch."""
    g = _given(name, appliances)
    if not is_switch(g):
        return None
    lead = depends_on(name, appliances)
    return regime(lead, appliances) if lead else regime_word(g)


def is_powered(name: str, appliances: dict[str, dict[str, Any]]) -> bool:
    """A powered switch or derail (ADR 0013 §4): one whose regime is ``powered``, ``dual`` or ``local``, so the field
    unit knows its position and may move it. A hand-throw switch (``manual``, ``manual_sensed``), a spring switch and
    an electrically locked hand-throw switch (``lock``) are not powered, whatever CP Name they state: §4 lets them lie
    in a station-to-station block, and a CP Name makes nothing powered. A dependent derail is powered when its switch
    is. False for a switch that states no regime word and for anything that is no switch."""
    return regime(name, appliances) in POWERED


def dispatcher_controlled(name: str, appliances: dict[str, dict[str, Any]]) -> bool:
    """A dispatcher-controlled switch or derail: one whose regime is ``powered`` or ``dual``, a machine the dispatcher
    throws from the desk, which must lie within a control point (the owner, 2026-11-09). A ``local`` switch is powered
    (``is_powered``) but not the dispatcher's: the crew works it from a fascia lever, and like a hand-throw, spring or
    electrically locked hand-throw switch it may lie in a station-to-station block (ADR 0013 §4). A dependent derail
    follows its switch. False for a switch that states no regime word and for anything that is no switch."""
    return regime(name, appliances) in ("powered", "dual")


def leads_gang(name: str, switches: set[str] | frozenset[str]) -> bool:
    """A switch that is no gang follower: its name is its gang id, or no switch is named by the id alone."""
    lead = GANG.sub("", name)
    return lead == name or lead not in switches


def mast_atoms(name: str) -> tuple[str, str, tuple[str, ...]] | None:
    """The atoms a drawn mast Name is shorthand for (ADR 0003 rules 5 to 7): the signal number (``784`` of ``784WBC``),
    the direction the side letter names (``LEFT`` for W, D1) and the head letters top down (``("B", "C")``). None when
    the name is not the grammar. For the KiCad importer, which states them; nothing else reads a mast's Name."""
    m = MAST_NAME.match(name)
    if m is None:
        return None
    signal = m.group(1)
    return LEVER.match(signal).group(0), DIRECTION[signal[-1]], tuple(m.group(2))


def lever_class(name: str, appliances: dict[str, dict[str, Any]]) -> str | None:
    """The class of a field switch or derail the dispatcher works with a desk lever: ``switch`` (regime ``powered`` or
    ``dual``) or ``lock`` (an electric lock). None for every one that has no desk lever: a ``local`` one (its
    Local-Switch alone works it), a hand-throw one, a dependent derail (its switch's lever), a gang follower (it
    reports through its gang's lead), and for anything that is no switch."""
    g = _given(name, appliances)
    if not is_switch(g) or depends_on(name, appliances):
        return None
    switches = {n for n, a in appliances.items() if is_switch(a.get("given", {}))}
    if not leads_gang(name, switches):
        return None
    r = regime(name, appliances)
    return "lock" if r in LOCKED else "switch" if r in ("powered", "dual") else None
