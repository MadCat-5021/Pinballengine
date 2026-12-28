# Pinballengine

A modular, event-driven pinball control system built with Python.

## 1. Project Overview

Pinballengine is an open-source software project designed to
control a custom-built pinball machine using a Raspberry Pi 4B
and an Arduino GIGA.

The project aims to provide a flexible, modular, and maintainable
software architecture for managing pinball hardware, game logic,
scoring, sound, graphics, and lighting effects.

A key design principle is hardware independence, allowing most
software components to be developed, simulated, and tested
without access to the physical pinball machine.

### Project Goals

- Develop a modular pinball control system using Python.
- Separate hardware control from game logic.
- Use an event-driven architecture.
- Support configurable switches, coils, shots, and sequences.
- Provide a simulation environment for development and testing.
- Integrate graphics, animations, and sound effects.
- Communicate with an Arduino GIGA for lighting control.
- Maintain clear documentation and reusable components.

## 2. Hardware Overview

The current pinball machine uses the following hardware:

| Component | Quantity | Purpose |
|---|---:|---|
| Raspberry Pi 4B | 1 | Main controller |
| Arduino GIGA | 1 | Lighting controller |
| CD74HC4067 | 4 | Switch multiplexers |
| Playfield switches | ~60 | Input detection |
| Electromagnetic coils | 12 | Mechanical actuators |
| Relay modules | 12 | Coil switching |
| Main safety relay | 1 | Coil power interruption |
| Display | 1 | Game information and animations |
| Audio system | 1 | Music and sound effects |

### 2.1 Raspberry Pi 4B

The Raspberry Pi serves as the main game controller.

Planned responsibilities:

- Switch monitoring
- Event processing
- Shot and sequence recognition
- Game state management
- Scoring
- Coil control commands
- Display management
- Audio playback
- Communication with the Arduino GIGA

### 2.2 Arduino GIGA

The Arduino GIGA operates as a dedicated lighting controller.

Responsibilities:

- Individual lamp control
- Lighting animations
- Lighting sequences
- Special lighting effects

The Raspberry Pi will communicate with the Arduino through
a dedicated communication interface.

### 2.3 Switches

Approximately 60 switches are connected through four
CD74HC4067 multiplexers.

Switch events will be processed by the software's event system.

A single switch may participate in multiple shots, sequences,
or game rules.

#### Switch input modes

Run the keyboard simulator in a terminal during development:

    python -m pip install -e .
    pinballengine --input terminal

`config/keyboard.json` maps single-character keys to switch IDs. Each keypress
generates a short close/open pulse, which lets the game logic be exercised from
a terminal. The reserved targets `admin` and `exit` invoke application actions
instead of switch events. Press `Ctrl+C` to stop the app.

On the Raspberry Pi, the four muxes can run alongside terminal keyboard input:

    pip install -e ".[raspberry]"
    pinballengine --input raspberry --keyboard-input terminal

The Raspberry Pi 4B adapter uses `lgpio` and `/dev/gpiochip0`; the user running
the application must have permission to access that device.

This terminal keyboard source reads from the terminal that launched the app.
For a Raspberry Pi desktop session, install the keyboard extra and use the
desktop keyboard listener instead:

    pip install -e ".[keyboard]"
    pinballengine --input raspberry --keyboard-input desktop

The desktop listener uses `pynput`; on Linux it requires a graphical keyboard
session. The terminal source works without a graphical session as long as the
app is running in an interactive terminal.

Hardware mode reads `config/hardware.json`. Configure four BCM GPIO numbers in
`select_pins` for the shared S0-S3 address lines and four BCM GPIO numbers in
`mux_pins` for the signal output of muxes 0-3. For example, the file shape is:

    {
      "select_pins": [/* S0, S1, S2, S3 BCM pins */],
      "mux_pins": [/* mux 0, 1, 2, 3 signal BCM pins */],
      "active_low": true,
      "settle_time_us": 10
    }

Replace the comments with the actual pin numbers; comments are shown here only
to explain the order and are not valid JSON. `active_low` defaults to `true`,
which enables pull-ups and treats a low signal as a closed switch. Each entry
in `config/switches.json` selects one of four muxes (`mux`: 0-3) and one of its
16 channels (`channel`: 0-15). Debounce uses that switch's `debounce_ms` value.

The default app API remains in simulator mode for tests and library use. The
command-line entry point defaults to terminal keyboard mode; use
`--input simulator` for a one-shot, hardware-free run.

#### Display

For the first display test, open a terminal on the Raspberry Pi desktop in the
repository directory and install the optional Qt display dependency. These
instructions assume a 64-bit Pi OS (`uname -m` should report `aarch64`):

    python3 -m venv ~/pinball-venv
    ~/pinball-venv/bin/python -m pip install -e ".[display]"
    ~/pinball-venv/bin/pinballengine --input simulator --display

The full-screen window shows `assets/images/boot-splash.jpg` for at least two
seconds, preserving its aspect ratio and cropping the edges as needed to fill
the screen, followed by a basic application-mode label. ATTRACT currently
changes to PASSIVE after five seconds, as configured in `config/settings.json`.
The display is a first step; video, layered
artwork, and temporary messages are not implemented yet.

Press Escape while the display has focus to exit. To test real switches with
terminal keyboard controls, install both extras and run:

    ~/pinball-venv/bin/python -m pip install -e ".[display,raspberry]"
    ~/pinball-venv/bin/pinballengine --input raspberry --keyboard-input terminal --display

The keyboard controls read from the launching terminal, so give the terminal
focus to use `n` and `m`. Switch and keyboard inputs are processed after BOOT
finishes. Run from the repository root so the config and splash paths resolve.
The GUI needs the Pi's graphical session; an SSH session alone does not select
that display. Omit `--display` to retain the existing headless behavior.

#### Combos

`config/combos.json` defines ordered sequences of completed groups, their time
window, a base bonus, and a linear repeat bonus. For example, `left_ramp`
followed by `alta_curva` within five seconds awards 500 bonus points on the
first completion and 250 additional points for each repeated combo within
eight seconds of the previous completion:

        {
            "combos": [
                {
                    "id": "left_ramp_alta_curva",
                    "groups": ["left_ramp", "alta_curva"],
                    "window_ms": 5000,
                                        "streak_window_ms": 8000,
                                        "bonus_score": 500,
                                        "repeat_bonus": 250
                }
            ]
        }

The combo window starts when the first group completes. The streak window is
separate from that combo window and from `alta_curva`'s spinner sequence timeout
in `config/groups.json`. Completing another group during an active streak resets
it.

Individual group streaks use optional `streak_window_ms` and `repeat_bonus`
fields on a group in `config/groups.json`. For example, `right_ramp` scores its
normal group points every time; consecutive completions within eight seconds
also add 250 points on the second completion, 500 on the third, and so on. Any
other completed group or an expired window resets that streak.

### 2.4 Coils

The machine contains 12 electromagnetic coils controlled
through relay modules.

The flipper mechanisms use dual-winding coils with physical
End-of-Stroke (EOS) switches.

Coil operation requires independent electrical protection
and appropriate activation-time limits.

A main safety relay provides a common coil-circuit
interruption mechanism.

## 3. Software Architecture

Pinballengine is designed around a modular, event-driven
architecture.

The software separates physical hardware interaction from
game logic and presentation.

### 3.1 Hardware Layer

Provides interfaces for physical hardware components.

Planned functionality:

- Multiplexer scanning
- Switch state detection
- Relay control
- Hardware initialization
- Hardware diagnostics

### 3.2 Event Engine

Responsible for distributing events between software modules.

Examples:

- Switch activated
- Switch released
- Shot completed
- Ball detected
- Game started
- Game ended

Multiple modules may respond to the same event.

### 3.3 Shot Recognition Engine

Recognizes physical ball trajectories based on switch events.

Features under consideration:

- Ordered switch sequences
- Sequence timeouts
- Shared switches
- Multiple shot definitions
- Configurable recognition rules

### 3.4 Game Engine

Manages game rules and gameplay.

Planned functionality:

- Player management
- Ball management
- Scoring
- Bonuses
- Missions
- Game progression
- Game state transitions

### 3.5 Media Engine

Responsible for audiovisual presentation.

Planned functionality:

- Score display
- Game animations
- Sound effects
- Background music
- Visual notifications

### 3.6 Communication Layer

Handles communication between the Raspberry Pi and
external controllers.

Initially focused on communication with the Arduino GIGA.

## 4. Development Environment

The project is developed primarily on a desktop computer.

The software architecture allows development and testing
without requiring physical Raspberry Pi hardware.

### Technologies

- Python
- Visual Studio Code
- Git
- GitHub
- pytest
- JSON configuration files

Additional libraries and dependencies will be documented
as development progresses.

## 5. Project Structure

The proposed project structure is:

    Pinballengine/
    |
    +-- main.py
    |
    +-- config/
    |   +-- switches.json
    |   +-- coils.json
    |   +-- shots.json
    |   +-- game.json
    |
    +-- core/
    |   +-- events.py
    |   +-- game_state.py
    |   +-- shot_engine.py
    |   +-- scoring.py
    |
    +-- hardware/
    |   +-- interfaces.py
    |   +-- raspberry/
    |   +-- simulator/
    |
    +-- media/
    |   +-- display.py
    |   +-- audio.py
    |
    +-- communication/
    |   +-- arduino.py
    |
    +-- tests/
    |
    +-- docs/
    |
    +-- requirements.txt
    +-- pyproject.toml
    +-- README.md

This structure is provisional and may evolve during development.

## 6. Simulation

A hardware-independent simulation environment is planned.

The simulator will allow developers to:

- Activate virtual switches.
- Simulate switch sequences.
- Test shot recognition.
- Verify scoring rules.
- Monitor generated events.
- Inspect coil activation requests.
- Test game logic without physical hardware.

The simulator will use the same core game logic as
the Raspberry Pi implementation.

## 7. Testing

Automated testing will be an important part of the project.

Planned tests include:

- Switch event processing
- Event distribution
- Sequence recognition
- Sequence timeout handling
- Shot detection
- Scoring calculations
- Game state transitions
- Hardware interface simulation

The project intends to use pytest for automated testing.

## 8. Development Roadmap

### Phase 1: Project Foundation

- [x] Create GitHub repository
- [ ] Define software architecture
- [ ] Create Python project structure
- [ ] Configure development environment
- [ ] Implement logging
- [ ] Set up automated testing

### Phase 2: Switch Simulation

- [ ] Define switch configuration
- [ ] Implement virtual switches
- [ ] Generate switch events
- [ ] Implement event timestamps
- [ ] Implement event logging

### Phase 3: Event Engine

- [ ] Implement event dispatcher
- [ ] Support multiple event subscribers
- [ ] Implement event filtering
- [ ] Implement sequence timeouts

### Phase 4: Shot Recognition

- [ ] Define shot configurations
- [ ] Implement sequence recognition
- [ ] Support shared switches
- [ ] Implement shot completion events

### Phase 5: Game Engine

- [ ] Implement player management
- [ ] Implement ball management
- [ ] Implement scoring
- [ ] Implement bonuses
- [ ] Implement game rules

### Phase 6: Hardware Integration

- [ ] Implement Raspberry Pi GPIO interfaces
- [ ] Implement CD74HC4067 scanning
- [ ] Integrate coil control hardware
- [ ] Validate independent coil safety mechanisms
- [ ] Implement Arduino communication

### Phase 7: Media Integration

- [ ] Implement display management
- [ ] Implement sound effects
- [ ] Implement background music
- [ ] Implement game animations
- [ ] Integrate lighting effects

## 9. Documentation

Detailed technical documentation will be maintained
in the `docs/` directory.

Planned documents:

- `architecture.md` - Software architecture
- `hardware.md` - Hardware configuration
- `development.md` - Development guidelines
- `game-rules.md` - Game rules and shot definitions

All source code comments and documentation will be
written in English.

## 10. Project Status

**Status: Early development / Architecture design**

Pinballengine is currently in the initial design phase.

The hardware configuration has been established, while
the software architecture and implementation are being
developed incrementally.

Features described in this document may not yet be implemented.

## 11. Contributing

Contributions, suggestions, and technical discussions
are welcome.

Contribution guidelines will be added as the project develops.

## 12. License

A license has not yet been selected.

Before accepting external contributions or distributing
the project as open-source software, an appropriate
license will be added.
