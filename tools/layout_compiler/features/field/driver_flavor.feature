Feature: A PCA9685 states which board it is, and what is wired to it suits that board
  A PCA9685 is built as one of two boards: a servo driver or an LED PWM driver.
  The symbol states which in its Kind: SERVO, every pin a position, or PWM, every pin a level. The case of the Kind is not compared.
  The Kind is written to the driver's given beside its IC.
  A servo is a switch's motor M or any pin that takes a position. It needs a SERVO board.
  Anything else on a PCA9685, a lamp or a mast's lamps behind an encoder, needs a PWM board.

  Background:
    Given this drawing of interlocking "X":
      | Ref | Symbol                                       | Role     | Appliance | Style   | IC      | Kind  | Address | Name | Pin.A1   | Pin.A2   | Pin.M  | Pin.N  | Pin.R  | Pin.APP    | Pin.Y  | Pin.G  |
      | SV  | Railroad-HardwareIO:Driver-I2C-PCA9685-Servo | IODRIVER |           |         | PCA9685 | SERVO | 0x27    |      | position | position |        |        |        |            |        |        |
      | PW  | Railroad-HardwareIO:Driver-I2C-PCA9685-PWM   | IODRIVER |           |         | PCA9685 | PWM   | 0x26    |      | level    | level    |        |        |        |            |        |        |
      | SW  | Railroad-Field:Device-Switch                 | DEVICE   | switch    | powered |         |       |         | 1    |          |          | binary | binary | binary |            |        |        |
      | EN  | Railroad-Field:Encoder-RYG                   | ENCODER  |           |         |         | RYG   |         |      |          |          |        |        | binary | indication | binary | binary |

  Scenario: a servo board's Kind is written beside its IC
    Given these nets:
      | Net | Pins                       |
      | bus | P1.IOBus SV.IOBus PW.IOBus |
      | m   | SW.M SV.A1                 |
      | r   | EN.~{R} PW.A1              |
    When the drawing is imported
    Then the driver "0x27" on "Alpha" is written with IC "PCA9685"
    And the driver "0x27" on "Alpha" is written with Kind "SERVO"
    And the driver "0x26" on "Alpha" is written with Kind "PWM"
    And nothing is reported on "SV"
    And nothing is reported on "PW"

  @driver.flavor
  Scenario: a switch's motor on an LED PWM board
    Given these nets:
      | Net | Pins              |
      | bus | P1.IOBus PW.IOBus |
      | m   | SW.M PW.A1        |
    When the drawing is imported
    Then it is reported as an error on "PW"

  @driver.flavor
  Scenario: a mast's lamp behind an encoder on a servo board
    Given these nets:
      | Net | Pins              |
      | bus | P1.IOBus SV.IOBus |
      | r   | EN.~{R} SV.A2     |
    When the drawing is imported
    Then it is reported as an error on "SV"

  Scenario: a board's Kind is read whatever its case, and written as drawn
    Given these symbols too:
      | Ref | Symbol                                       | Role     | IC      | Kind  | Address | Pin.A1   |
      | MC  | Railroad-HardwareIO:Driver-I2C-PCA9685-Servo | IODRIVER | PCA9685 | Servo | 0x2A    | position |
    And these nets:
      | Net | Pins              |
      | bus | P1.IOBus MC.IOBus |
    When the drawing is imported
    Then nothing is reported on "MC"
    And the driver "0x2A" on "Alpha" is written with Kind "Servo"

  @driver.flavor
  Scenario: a PCA9685 whose Kind names no board
    Given these symbols too:
      | Ref | Symbol                                     | Role     | IC      | Kind | Address | Pin.A1 |
      | LD  | Railroad-HardwareIO:Driver-I2C-PCA9685-PWM | IODRIVER | PCA9685 | LED  | 0x28    | level  |
    And these nets:
      | Net | Pins              |
      | bus | P1.IOBus LD.IOBus |
    When the drawing is imported
    Then it is reported as an error on "LD"

  @driver.kind
  Scenario: a PCA9685 that does not state which board it is
    Given these symbols too:
      | Ref | Symbol                                     | Role     | IC      | Address | Pin.A1 |
      | NK  | Railroad-HardwareIO:Driver-I2C-PCA9685-PWM | IODRIVER | PCA9685 | 0x29    | level  |
    And these nets:
      | Net | Pins              |
      | bus | P1.IOBus NK.IOBus |
      | m   | SW.M NK.A1        |
    When the drawing is imported
    Then it is reported as missing on "NK"
    And the driver "0x29" on "Alpha" is written with no Kind
