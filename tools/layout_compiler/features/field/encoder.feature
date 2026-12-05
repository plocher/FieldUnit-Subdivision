Feature: An encoder is a row of its own beside the head it serves
  An encoder is a logic block. It turns the head word its APP is handed into pin behaviour: three lamps, an RGB lamp, a 3:2 multiplexer, a servo arm, a pixel on a chain. (issue #160)
  Its row is in its unit's encoders, beside the devices. It states its Kind and settings, and the identity of the device whose APP its APP is wired to: the mast and the head letter.
  Each hardware pin wired to a driver pin is a binding, in the form a device binding has: route, driver pin number, direction from the encoder pin's type, sense on a boolean pin.
  A pixel encoder's CHAIN is a passive pin on the chain. Its binding names the GPIO pixel pin the chain reaches and the lamp's Address on that chain. The library types CHAIN an input of kind pixel: the lamps take in what the GPIO pin puts out, so the binding is an output, and a pixel pin is not boolean, so it has no sense.
  A head word is an output: a head may have any number of encoders, each a consumer.

  Background:
    Given this drawing of interlocking "X":
      | Ref | Symbol                                       | Role     | Appliance | Style | IC       | Kind  | Address | Name   | Pin.APP    | Pin.R  | Pin.Y  | Pin.G  | Pin.B  | Pin.S0 | Pin.S1 | Pin.ARM  | Pin.A1   | Pin.A2   | Pin.A3   |
      | DM1 | Railroad-Field:Device-Mast-Double            | DEVICE   | mast      |       |          |       |         | 836NAB |            |        |        |        |        |        |        |          |          |          |          |
      | HA  | Railroad-Field:Device-Head-TypeD             | DEVICE   | head      | TypeD |          |       |         |        |            |        |        |        |        |        |        |          |          |          |          |
      | HB  | Railroad-Field:Device-Head-Semaphore-UQ3     | DEVICE   | head      | UQ3   |          |       |         |        |            |        |        |        |        |        |        |          |          |          |          |
      | PW  | Railroad-HardwareIO:Driver-I2C-PCA9685-PWM   | IODRIVER |           |       | PCA9685  | PWM   | 0x26    |        |            |        |        |        |        |        |        |          | level    | level    | level    |
      | SV  | Railroad-HardwareIO:Driver-I2C-PCA9685-Servo | IODRIVER |           |       | PCA9685  | SERVO | 0x27    |        |            |        |        |        |        |        |        |          | position | position | position |
      | MX  | Railroad-HardwareIO:Driver-I2C-MCP23017      | IODRIVER |           |       | MCP23017 |       | 0x20    |        |            |        |        |        |        |        |        |          |          |          |          |
      | GP  | Railroad-HardwareIO:Driver-GPIO-Pixel        | IODRIVER |           |       | GPIO     |       | D2      |        |            |        |        |        |        |        |        |          |          |          |          |
      | E1  | Railroad-Field:Encoder-RYG                   | ENCODER  |           |       |          | RYG   |         |        | indication | binary | binary | binary |        |        |        |          |          |          |          |
      | E2  | Railroad-Field:Encoder-RGB                   | ENCODER  |           |       |          | RGB   |         |        | indication | binary |        | binary | binary |        |        |          |          |          |          |
      | E3  | Railroad-Field:Encoder-3MUX2A                | ENCODER  |           |       |          | 3MUX2A |        |        | indication |        |        |        |        | binary | binary |          |          |          |          |
      | E4  | Railroad-Field:Encoder-Servo                 | ENCODER  |           |       |          | SERVO |         |        | indication |        |        |        |        |        |        | position |          |          |          |
    And these nets:
      | Net | Pins                                            |
      | bus | P1.IOBus PW.IOBus SV.IOBus MX.IOBus GP.IOBus    |
      | a   | DM1.A HA.IND                                    |
      | b   | DM1.B HB.IND                                    |

  Scenario: three lamps, red, yellow and green, on an LED PWM board
    Given these nets:
      | Net | Pins                     |
      | ha  | HA.APP E1.APP            |
      | r   | E1.~{R}[input] PW.A1#1   |
      | y   | E1.~{Y}[input] PW.A2#2   |
      | g   | E1.~{G}[input] PW.A3#3   |
    When the drawing is imported
    Then the encoder "E1" is an encoder of interlocking "X"
    And the encoder "E1" serves head "A" of "836NAB"
    And the encoder "E1" is written with Kind "RYG"
    And the encoder "E1" binds "R" to "Alpha/0x26/A1" on driver pin 1, output, asserted low
    And the encoder "E1" binds "Y" to "Alpha/0x26/A2" on driver pin 2, output, asserted low
    And the encoder "E1" binds "G" to "Alpha/0x26/A3" on driver pin 3, output, asserted low
    And nothing is reported on "E1"

  Scenario: an RGB lamp on an LED PWM board
    Given these nets:
      | Net | Pins                     |
      | ha  | HA.APP E2.APP            |
      | r   | E2.~{R}[input] PW.A1#1   |
      | g   | E2.~{G}[input] PW.A2#2   |
      | b   | E2.~{B}[input] PW.A3#3   |
    When the drawing is imported
    Then the encoder "E2" serves head "A" of "836NAB"
    And the encoder "E2" is written with Kind "RGB"
    And the encoder "E2" binds "B" to "Alpha/0x26/A3" on driver pin 3, output, asserted low

  Scenario: a 3:2 multiplexer on an expander
    Given these nets:
      | Net | Pins                     |
      | ha  | HA.APP E3.APP            |
      | s0  | E3.S0[input] MX.B7#15    |
      | s1  | E3.S1[input] MX.B8#16    |
    When the drawing is imported
    Then the encoder "E3" serves head "A" of "836NAB"
    And the encoder "E3" is written with Kind "3MUX2A"
    And the encoder "E3" binds "S0" to "Alpha/0x20/B7" on driver pin 15, output, asserted high
    And the encoder "E3" binds "S1" to "Alpha/0x20/B8" on driver pin 16, output, asserted high

  Scenario: a semaphore arm on a servo board
    Given these nets:
      | Net | Pins                     |
      | hb  | HB.APP E4.APP            |
      | arm | E4.ARM[input] SV.A2#2    |
    When the drawing is imported
    Then the encoder "E4" serves head "B" of "836NAB"
    And the encoder "E4" is written with Kind "SERVO"
    And the encoder "E4" binds "ARM" to "Alpha/0x27/A2" on driver pin 2, output, with no sense

  Scenario: a head with two encoders, a lamp and an arm
    Given these nets:
      | Net | Pins                         |
      | hb  | HB.APP E2.APP E4.APP         |
      | r   | E2.~{R}[input] PW.A1#1       |
      | g   | E2.~{G}[input] PW.A2#2       |
      | b   | E2.~{B}[input] PW.A3#3       |
      | arm | E4.ARM[input] SV.A2#2        |
    When the drawing is imported
    Then the encoder "E2" serves head "B" of "836NAB"
    And the encoder "E4" serves head "B" of "836NAB"
    And the encoder "E2" binds "R" to "Alpha/0x26/A1" on driver pin 1, output, asserted low
    And the encoder "E4" binds "ARM" to "Alpha/0x27/A2" on driver pin 2, output, with no sense
    And nothing is reported on "E2"
    And nothing is reported on "E4"

  Scenario: two pixel lamps on one chain
    Given these symbols too:
      | Ref | Symbol                           | Role    | Kind      | Address | Pin.APP    | Pin.CHAIN |
      | P1A | Railroad-Field:Encoder-Pixel-RGB | ENCODER | PIXEL_RGB | 1       | indication | pixel     |
      | P2B | Railroad-Field:Encoder-Pixel-RGB | ENCODER | PIXEL_RGB | 2       | indication | pixel     |
    And these nets:
      | Net   | Pins                                        |
      | ha    | HA.APP P1A.APP                              |
      | hb    | HB.APP P2B.APP                              |
      | chain | P1A.CHAIN[input] P2B.CHAIN[input] GP.D#1     |
    When the drawing is imported
    Then the encoder "P1A" serves head "A" of "836NAB"
    And the encoder "P1A" is lamp 1 of the chain on "Alpha/D2/D"
    And the encoder "P2B" serves head "B" of "836NAB"
    And the encoder "P2B" is lamp 2 of the chain on "Alpha/D2/D"
    And the encoder "P2B" is written with Kind "PIXEL_RGB"

  @encoder.address
  Scenario: a pixel encoder that states no Address
    Given these symbols too:
      | Ref | Symbol                           | Role    | Kind      | Pin.APP    | Pin.CHAIN |
      | PX  | Railroad-Field:Encoder-Pixel-RGB | ENCODER | PIXEL_RGB | indication | pixel     |
    And these nets:
      | Net   | Pins                      |
      | ha    | HA.APP PX.APP             |
      | chain | PX.CHAIN[input] GP.D#1    |
    When the drawing is imported
    Then it is reported as missing on "PX"

  @encoder.serves
  Scenario: an encoder wired to no device
    Given these nets:
      | Net | Pins                     |
      | r   | E1.~{R}[input] PW.A1#1   |
    When the drawing is imported
    Then it is reported as missing on "E1"
    And no encoder is written for "E1"

  @encoder.serves.two
  Scenario: an encoder wired to two heads
    Given these nets:
      | Net | Pins                     |
      | app | HA.APP HB.APP E1.APP     |
    When the drawing is imported
    Then it is reported as an error on "E1"
    And no encoder is written for "E1"

  Scenario: an encoder wired to no driver is written and binds nothing
    Given these nets:
      | Net | Pins          |
      | ha  | HA.APP E1.APP |
    When the drawing is imported
    Then the encoder "E1" serves head "A" of "836NAB"
    And the encoder "E1" binds nothing
