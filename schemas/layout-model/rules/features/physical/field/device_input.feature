Feature: An input has exactly one source
  Every function a device carries has one direction, seen from the logic (ADR 0018 decision 3, approved in issue #160).
  An output, which the logic drives, may have any number of consumers: two encoders on one head, a head and its repeater.
  An input, which the logic reads, has exactly one source for each appliance or part, function and origin.
  The origin is where the demand comes from: a desk device's is a control, a field device's a local demand. A dual-control switch's desk lever and fascia lever are two origins, one source each.
  The function is the device pin bound. A train order board's faces are two parts: E STOP and W STOP are two keys.

  Background:
    Given interlocking "X" has these appliances:
      | Name | Appliance | Style   |
      | 3    | switch    | dual    |

  @input.sources
  Scenario: two fascia levers read one input of a switch
    Given interlocking "X" has these devices:
      | Name | Appliance | Style  |
      | 3    | lever     | switch |
      | 3    | lever     | switch |
    And device "3" of interlocking "X" reads "NWS" through "Alpha/0x20/A0"
    And the second device "3" of interlocking "X" reads "NWS" through "Alpha/0x20/A1"
    When the layout is derived
    Then it is reported as an error on "0"

  @input.sources
  Scenario: a desk lever and a fascia lever of one switch are two origins
    Given interlocking "X" has these devices:
      | Name | Appliance | Style  |
      | 3    | lever     | switch |
    And device "3" of interlocking "X" reads "NWS" through "Alpha/0x20/A0"
    And the desk lever "3" for interlocking "X" reads "NWS" through "Desk/0x20/A0"
    When the layout is derived
    Then it is not reported

  @input.sources
  Scenario: one lever reads two inputs of a switch
    Given interlocking "X" has these devices:
      | Name | Appliance | Style  |
      | 3    | lever     | switch |
    And device "3" of interlocking "X" reads "NWS" through "Alpha/0x20/A0"
    And device "3" of interlocking "X" reads "RWS" through "Alpha/0x20/A1"
    When the layout is derived
    Then it is not reported

  @input.sources
  Scenario: the two faces of a train order board are two parts
    Given the timetable has station "Gilroy"
    And interlocking "X" has these appliances:
      | Name   | Appliance   | Style  | Station | relations.station |
      | Gilroy | train_order | double | Gilroy  | Gilroy            |
    And train order mast "Gilroy" has a lever on face "E" wiring "STOP"
    And train order mast "Gilroy" has a lever on face "W" wiring "STOP"
    When the layout is derived
    Then it is not reported
