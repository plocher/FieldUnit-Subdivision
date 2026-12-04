Feature: A head is a part of its mast
  A mast states its atoms: its signal number, the way it faces, and the letters of its heads, top down.
  The Name is a label composed of them; nothing reads the Name. (ADR 0003 rules 5 to 7, the owner 2026-11-12)
  A mast's parts are its heads. A head device names the mast and its head letter; it has no name of its own, and its Style is its model.
  Its position top down is derived from the order of the letters: the k-th letter is position k, A, B, C. On 784WBC, head B is position A and head C is position B. (ADR 0018 decisions 2 and 5, approved in issue #160)
  A head letter the mast does not state is an error.
  A position presents the head words of its head's model table; any number of heads may name one letter.
  A train order board's parts are its faces: a head or a lever names the face.
  The words a mast must show are within what its positions present. Until the demand is derived (#62), a mast
  states its demand as an explicit Indications list, the settled exception; a mast with several positions is matched
  through the policy table, which is not seeded yet.

  Scenario: 784WBC has heads B and C by name; head B is position A and head C is position B
    Given interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads | relations.facing |
      | 784WBC | mast      | double | CONTROLLED | 784    | B,C   | LEFT             |
    And field mast "784WBC" has these heads:
      | Head | Style |
      | B    | TypeD |
      | C    | TypeD |
    When the layout is derived
    Then "784WBC" has head positions "A, B"
    And position "A" of "784WBC" is head "B"
    And position "B" of "784WBC" is head "C"
    And head "B" of "784WBC" is on position "A"
    And head "C" of "784WBC" is on position "B"

  Scenario: a single-position mast: 774NC is signal 774's head C, on position A
    Given interlocking "Gilroy Caltrain" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads | relations.facing |
      | 774NC | mast      | single | CONTROLLED | 774    | C     | LEFT             |
    And field mast "774NC" has these heads:
      | Head | Style |
      | C    | TypeD |
    When the layout is derived
    Then "774NC" has head positions "A"
    And position "A" of "774NC" is head "C"
    And head "C" of "774NC" is on position "A"

  Scenario: a mast's positions are its letters, with a head device or not
    Given interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   |
    And field mast "784EAB" has these heads:
      | Head | Style |
      | A    | TypeD |
    When the layout is derived
    Then "784EAB" has head positions "A, B"
    And position "B" of "784EAB" is head "B"
    And position "B" of "784EAB" presents nothing yet

  Scenario: a position presents the words of its head model
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | TypeD |
    When the layout is derived
    Then position "A" of "784EA" presents "STOP, APPROACH, ADVANCE_APPROACH, CLEAR, DARK"

  @head.model
  Scenario: a head whose Style names no head model row
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | CPL   |
    When the layout is derived
    Then it is reported as missing on "1"

  @mast.device
  Scenario: a mast with no field mast device
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    When the layout is derived
    Then it is reported as missing on "784EA"

  @mast.device
  Scenario: a field mast device with no head wired
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    And field mast device "784EA" exists
    When the layout is derived
    Then it is reported as missing on "784EA"

  @mast.presents
  Scenario: a mast whose head cannot present a word the mast must show
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads | Indications           |
      | 784EA | mast      | single | CONTROLLED | 784    | A     | STOP, APPROACH, CLEAR |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | LQ2   |
    When the layout is derived
    Then "784EA" must show "STOP, APPROACH, CLEAR"
    And it is reported as information on "784EA"

  @mast.presents
  Scenario: a mast whose head presents every word it must show
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads | Indications           |
      | 784EA | mast      | single | CONTROLLED | 784    | A     | STOP, APPROACH, CLEAR |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | TypeD |
    When the layout is derived
    Then it is not reported

  @head.position
  Scenario: two heads that name one letter with different indication sets are reported as information
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | TypeD |
      | A    | LQ2   |
    When the layout is derived
    Then position "A" of "784EA" presents "STOP, APPROACH, ADVANCE_APPROACH, CLEAR, DARK"
    And it is reported as information on "784EA"

  @head.position
  Scenario: two heads that name one letter with the same indication set
    Given interlocking "Luchessa" has these appliances:
      | Name  | Appliance | Style  | Kind       | signal | heads |
      | 784EA | mast      | single | CONTROLLED | 784    | A     |
    And field mast "784EA" has these heads:
      | Head | Style |
      | A    | TypeD |
      | A    | TypeD |
    When the layout is derived
    Then it is not reported

  @mast.heads
  Scenario: a head device names a head the mast does not state
    Given interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   |
    And field mast "784EAB" has these heads:
      | Head | Style |
      | A    | TypeD |
      | C    | TypeD |
    When the layout is derived
    Then it is reported as an error on "784EAB"
    And head "C" of "784EAB" is on no position

  @mast.letters
  Scenario: one head letter on two masts of one signal
    Given interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads | relations.facing |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   | RIGHT            |
      | 784EB  | mast      | single | CONTROLLED | 784    | B     | RIGHT            |
    When the layout is derived
    Then it is reported as an error on "784EB"

  @mast.letters
  Scenario: the two sides of a signal each have their own letters
    Given interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads | relations.facing |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   | RIGHT            |
      | 784WBC | mast      | double | CONTROLLED | 784    | B,C   | LEFT             |
    When the layout is derived
    Then it is not reported

  Scenario: a position shows the policy row's head word for each mast indication
    Given the user's policy for rulebook "SP" with 2 heads says "CLEAR = CLEAR, STOP; APPROACH = APPROACH, STOP; STOP = STOP, STOP"
    And the layout states Rulebook "SP"
    And interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   |
    And field mast "784EAB" has these heads:
      | Head | Style |
      | A    | TypeD |
      | B    | TypeD |
    When the layout is derived
    Then position "A" of "784EAB" shows "CLEAR=CLEAR, APPROACH=APPROACH, STOP=STOP"
    And position "B" of "784EAB" shows "CLEAR=STOP, APPROACH=STOP, STOP=STOP"

  Scenario: a mast whose rulebook and head count have no policy row shows nothing, never a guess
    Given the layout states Rulebook "GCOR"
    And interlocking "Luchessa" has these appliances:
      | Name   | Appliance | Style  | Kind       | signal | heads |
      | 784EAB | mast      | double | CONTROLLED | 784    | A,B   |
    And field mast "784EAB" has these heads:
      | Head | Style |
      | A    | TypeD |
      | B    | TypeD |
    When the layout is derived
    Then position "A" of "784EAB" shows nothing
