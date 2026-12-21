# Pinballengine: Software Architecture

**Status:** Technical design draft 0.2  
**Scope:** Single-ball pinball game controller  
**Primary language:** Python  
**Targets:** Windows development/simulation; Raspberry Pi 4B deployment  
**Implementation status:** Proposed design, not yet implemented

## 1. Architecture decisions

This document describes **how the software is structured and behaves**. Project goals, hardware inventory, setup instructions, and roadmap belong in `README.md` or `docs/hardware.md`.

The following decisions are the starting design. Items marked **provisional** must be validated by implementation and hardware tests.

| ID   | Decision | Rationale | Status |
| --- | --- | --- | --- |
| AD-01 | One Python application with separated modules | Avoid inter-process complexity in the first release | Adopted |
| AD-02 | One serialized game-event consumer owns mutable game state | Predictable event ordering and reproducible tests | Adopted |
| AD-03 | Input and output hardware behind Python protocols | Same core runs on Windows and Raspberry Pi | Adopted |
| AD-04 | Monotonic timestamps and injectable clock | Correct timeouts and deterministic replay | Adopted |
| AD-05 | Simulation mode never energizes hardware | Safe development without a Raspberry Pi | Adopted |
| AD-06 | Use a bounded input queue and a non-blocking event loop | Prevent media tasks from delaying rules | Provisional |
| AD-07 | Keep coil timing and shutdown safety outside Linux/Python | Linux cannot guarantee real-time coil cut-off | Required safety constraint |
| AD-08 | No multiball in the initial game | Shared physical paths make ball attribution ambiguous | Adopted |

## 2. System boundaries

The application has three boundaries:

1. **Input boundary:** physical or simulated switches become normalized events.
2. **Domain boundary:** the game engine interprets events and changes game state.
3. **Output boundary:** effects become requests to hardware, audio, display, or lighting adapters.

Dependencies point inward: hardware and presentation adapters may import interfaces and event definitions from the core; the core must never import `gpiozero`, `lgpio`, serial drivers, or graphical libraries.

A switch can contribute to multiple shot definitions and rules. The switch layer must never award points or decide whether a shot is complete.

## 3. Runtime components

### 3.1 Application host (`app.py`)

**Owns:** startup, configuration loading, dependency wiring, lifecycle, shutdown.

**Depends on:** configuration loader, interface implementations, dispatcher, game engine.

**Does not own:** scoring rules, physical switch interpretation, GPIO pin numbers.

Startup sequence:

1. Parse execution mode (`simulation` or `hardware`).
2. Load and validate configuration.
3. Initialize logging and clock.
4. Construct adapters, dispatcher, Group Engine, and game engine.
5. Start the input source with coil outputs disarmed.
6. Enter the event-processing loop.
7. Arm physical outputs only after separately defined hardware safety checks.

On shutdown: stop accepting game commands, request safe outputs, stop input polling, flush logs, and release resources. An application-level shutdown request is **not** a substitute for independent hardware power removal.

### 3.2 Switch input adapter

**Input:** electrical states from CD74HC4067 multiplexers, or virtual states from the simulator.

**Output:** `RawSwitchTransition(switch_id, closed, timestamp_ns)`.

Responsibilities:

- Translate mux/channel addresses to stable logical switch identifiers.
- Read each input and detect state changes.
- Capture timestamps as close as practical to sampling.
- Expose diagnostics for scan duration and missed/late scans.

The Raspberry Pi adapter must be isolated from the simulator and unit tests. A full scan every **1 ms** is a measurement target, not a guaranteed Linux schedule. The exact mux GPIO wiring, input conditioning, pull resistors, and switch polarity belong in `docs/hardware.md`.

### 3.3 Switch filter

**Input:** `RawSwitchTransition`.

**Output:** `SwitchClosed` and `SwitchOpened`.

Responsibilities:

- Track raw and debounced state per switch.
- Apply configurable debounce rules for mechanical contacts.
- Emit transitions only when the configured stability rule is satisfied.
- Preserve both detection and accepted-event timestamps where useful for diagnostics.

Debouncing must be configurable per switch: a short pulse from a rollover must not disappear because a generic filter is too aggressive.

### 3.4 Event dispatcher

**Input:** normalized domain events.

**Output:** delivery to registered handlers in a documented order.

Initial model: one serialized event consumer. The dispatcher invokes short, synchronous domain handlers. Slow I/O and media playback are submitted to separate output workers or non-blocking adapters.

Rules:

- Every event has a monotonic timestamp and increasing sequence number.
- Events are processed in queue insertion order; sequence number breaks timestamp ties.
- A handler must not block on sound playback, serial acknowledgment, or GPIO sleeps.
- Handler errors are logged with the event ID and routed through an explicit failure policy.
- A bounded queue must expose overflow rather than silently discard safety-relevant input.

**Open decision:** whether switch polling runs in a dedicated thread or an asynchronous task. Measure real Pi scan jitter before selecting an implementation. Neither choice provides hard real-time guarantees.

### 3.5 Group Engine

**Input:** `SwitchClosed` events and clock/timeouts.

**Output:** `ShotCompleted(shot_id, timestamp_ns)` and diagnostic state changes.

Responsibilities:

- Recognize single-switch shots.
- Recognize ordered sequences with timing constraints.
- Track multiple independent shot candidates when definitions overlap.
- Define explicit behavior for unrelated, repeated, and out-of-order switches.
- Expire incomplete candidates on timeout.

Example configuration (illustrative, not the final schema):

    {
      "id": "left_orbit",
      "steps": ["orbit_entry", "orbit_middle", "orbit_exit"],
      "max_duration_ms": 600,
      "unexpected_switch_policy": "ignore"
    }

A shot completion is a **logical recognition result**, not proof that one physical ball activated every switch. Multiball is out of scope, but overlapping definitions and accidental shared-switch activations still require tests.

### 3.6 Game engine

**Input:** `ShotCompleted`, selected switch events, lifecycle commands, and timer events.

**Output:** updated `GameState` and effect requests such as `ScoreAwarded`, `PlaySound`, `ShowAnimation`, `StartLightEffect`, or `RequestCoilPulse`.

The game engine is the **only writer** of authoritative gameplay state. Other modules receive immutable snapshots or events, not direct references to mutable state.

Suggested states:

- `ATTRACT`: waiting for a game.
- `READY`: preparing a new game or ball.
- `BALL_IN_PLAY`: active scoring and shots.
- `BALL_ENDING`: settling bonuses and transitions.
- `GAME_OVER`: final score and return to attract mode.
- `FAULT`: game operation suspended because of a critical error.

State transitions must be explicit and tested. The initial release assumes one active ball; ball count and trough/launch behavior still need concrete rules.

### 3.7 Output services

| Service | Accepts | Must not do |
| --- | --- | --- |
| Coil service | Validated, bounded actuation requests | Trust Python timers as the only cutoff |
| Lighting service | Named effects and parameter changes | Stream every LED frame from the game loop |
| Display service | State snapshots and animation requests | Block event processing during rendering |
| Audio service | Play/stop/volume requests | Block event processing while playing sound |
| Diagnostics | Structured events and metrics | Change game state as a side effect |

The Arduino GIGA runs light effects locally. The Raspberry Pi issues high-level commands. Serial transport, framing, acknowledgments, reconnection, and versioning will be specified in a separate protocol document.

## 4. Event contract

Use Python dataclasses with type hints for internal events. The following is a **design sketch**, not a committed API:

    @dataclass(frozen=True)
    class SwitchClosed:
        switch_id: str
        timestamp_ns: int
        sequence_no: int

    @dataclass(frozen=True)
    class ShotCompleted:
        shot_id: str
        timestamp_ns: int
        source_sequence_no: int

Events are immutable after creation. Use `time.monotonic_ns()` in production; inject a fake clock in tests. Wall-clock time may be recorded separately for human-readable logs, but must not control shot timeouts.

### Example processing trace

| Step | Component | Input | Output |
| --- | --- | --- | --- |
| 1 | Switch adapter | Mux 1/channel 7 changes | Raw transition for `orbit_entry` |
| 2 | Switch filter | Raw transition | `SwitchClosed(orbit_entry)` |
| 3 | Dispatcher | Switch event | Delivered to recognizer and interested rules |
| 4 | Group Engine | Sequence completed | `ShotCompleted(left_orbit)` |
| 5 | Game engine | Completed shot | Score update and effect requests |
| 6 | Output services | Effect requests | Display, audio, Arduino commands |

Events emitted by handlers should be appended to the queue, not recursively dispatched. This prevents unexpected reentrancy and makes ordering inspectable.

### Group and Sequence Recognition Rules

The Group Engine supports two recognition types: ALL and SEQUENCE.

#### General Rules

- A group contains one or more switches.
- A switch may belong to multiple groups and sequences.
- Each group maintains its own independent state.
- Every switch activation is evaluated by all relevant groups.
- A single switch activation may complete multiple groups.
- All groups and sequences are repeatable.
- Every group automatically resets immediately after completion.
- The event that completes a group cannot start its next cycle.

#### ALL Groups

- All switches must be activated at least once.
- Switch activation order is irrelevant.
- Unrelated switch activations are ignored.
- Repeated activations of the same switch are allowed.
- A group completes when all its switches have been activated.
- After completion, the group resets automatically.
- A single-switch group is represented as ALL with one switch.

#### SEQUENCE Groups

- Switches must be activated in the exact configured order.
- The first switch represents the entry point of the sequence.
- Only the first switch can start a new sequence.
- Every subsequent switch activation must match the expected switch.
- Unrelated switch activations immediately invalidate the sequence.
- Repeated activations of an expected non-entry switch immediately invalidate the sequence.
- Repeated entry activations indicate rollback by default.
- A sequence may configure `entry_repeat_policy` as `REFRESH_TIMEOUT` so repeated entry activations refresh its inactivity timeout.
- A rollback immediately invalidates the sequence.
- An invalidated sequence resets immediately.
- The event causing a failure cannot start a new attempt.
- After failure, the sequence waits for a new entry activation.
- A sequence completes when its final switch is activated.
- After completion, the sequence resets automatically.
- A sequence may configure `timeout_ms`; expiry invalidates the active sequence and emits `SequenceFailed(TIMEOUT)`.

#### Sequence Failure Reasons

The Group Engine distinguishes the following outcomes:

- COMPLETED: All switches were activated in the correct order.
- ROLLBACK: The entry switch was activated again before completion.
- WRONG_SWITCH: An unexpected switch interrupted the sequence.
- TIMEOUT: No qualifying switch activation occurred before the configured timeout.

A failed sequence may generate a SequenceFailed event
for diagnostics and future game rules.

#### Event Processing

- Only SwitchClosed events contribute to group recognition.
- SwitchOpened events do not advance or invalidate groups.
- Events are processed in the order delivered by the Event Dispatcher.
- Each event is processed at most once per group.
- Resetting one group does not affect other groups.
- Group recognition does not award points directly.

#### Recognition Events

The Group Engine may publish:

- GroupCompleted(group_id)
- SequenceFailed(group_id, reason)

These events are processed by the Event Dispatcher.

The Game Engine determines the gameplay consequences.

## 5. State ownership and data flow

| State | Owner | Readers |
| --- | --- | --- |
| Raw/debounced switch states | Switch service | Diagnostics, event producer |
| Active shot candidates | Group Engine | Diagnostics |
| Current player, ball, score, modes | Game engine | Display, audio, logging via snapshots/events |
| Output connection health | Individual adapter | Host, diagnostics |
| Coil armed/fault status | Independent safety system and coil adapter | Host, diagnostics |

No presentation component may modify scores. No shot definition may directly switch a relay. A score rule can request an effect, but physical execution is validated at the output boundary.

## 6. Timing, concurrency, and safety

### 6.1 Timing classes

- **Critical physical actuation:** flippers, bumpers, slingshots, and coil cutoff. Requires hardware-level or dedicated deterministic control and independently verified fail-safe behavior.
- **Fast input handling:** switch scanning, debouncing, timestamping, and event queue insertion. Measure latency and jitter on the actual Pi.
- **Game logic:** shots, scoring, timers, and state changes. Serialized processing is preferred for deterministic behavior.
- **Presentation:** display frames, music, effects, and lighting commands. Must not block the game loop.

### 6.2 Coil safety contract

The existing dual-winding flipper coils use physical EOS switches, and the machine has a master relay in the common coil return. These features do **not** by themselves prove that a coil cannot remain energized after a software hang, relay weld, wiring fault, or EOS failure.

Before hardware mode can arm coils, document and verify:

1. Maximum permitted energization time for each actuator.
2. Independent hardware cutoff or suitable dedicated real-time controller.
3. Default-off behavior on boot, process crash, power loss, and watchdog timeout.
4. DC inductive-load ratings and suppression for the mechanical relay contacts.
5. Safe behavior if the master relay or an individual relay fails.
6. Emergency shutdown and recovery procedure.

**Design rule:** simulation and automated tests never energize coils. A software timeout is defense in depth, not the primary safety mechanism.

### 6.3 Queue backpressure

Use a bounded event queue with metrics for size, age, and overflow. If input events cannot be processed reliably, enter a defined fault state and disable unsafe outputs. Do not silently drop switch transitions needed for game logic or actuator control.

## 7. Simulation and replay

The desktop simulator replaces hardware adapters, **not** the domain engine. It can:

- Activate and release virtual switches.
- Advance a fake monotonic clock.
- Record requested coil pulses without executing them.
- Capture lighting, audio, and display commands.
- Replay recorded event traces into the same shot/game logic.

A deterministic replay consists of ordered events, timestamps, and a known starting game state. Expected outputs can be compared in `pytest` tests.

Example acceptance cases:

1. `entry -> middle -> exit` within the time limit completes the shot once.
2. An unrelated switch between steps follows the configured policy.
3. `entry -> exit` does not complete the shot.
4. An expired candidate cannot be completed by a late exit switch.
5. Two shot definitions may observe the same switch without unintended duplicate scoring.
6. An output adapter failure is logged and does not corrupt game state.

## 8. Error handling and recovery

| Failure | Required response |
| --- | --- |
| Invalid configuration | Reject startup with a clear error |
| Switch scanner failure | Log fault; disable unsafe physical outputs |
| Event queue overflow | Enter fault policy; do not silently lose critical events |
| Arduino communication loss | Continue core game only if safe; mark lighting unavailable |
| Audio/display failure | Degrade presentation without modifying game state |
| Game engine exception | Stop normal gameplay and request safe output state |
| Pi process or OS hang | Independent hardware watchdog/cutoff must remove coil drive |

Restart must not restore a coil to an energized state. Persistence of scores or incomplete games is a separate, later decision.

## 9. Proposed Python package boundaries

    src/
      pinballengine/
        app.py
        core/
          events.py
          clock.py
          dispatcher.py
          game.py
          shots.py
          state.py
        inputs/
          switches.py
          debounce.py
        outputs/
          interfaces.py
          coils.py
          lighting.py
        adapters/
          raspberry/
          simulator/
        presentation/
          audio.py
          display.py
        config/
          loader.py
          validation.py
    tests/
      unit/
      integration/
      replay/

This layout is **proposed**, not a requirement to create every file immediately. Prefer small cohesive modules and avoid circular imports. Keep configuration data outside `src/` as appropriate for packaging and deployment.

## 10. Initial implementation slice

The first implementation should prove the architecture end to end **without hardware**:

1. Define `SwitchClosed`, `ShotCompleted`, and a minimal `GameState`.
2. Implement an injectable clock and serialized dispatcher.
3. Implement a simulated switch input.
4. Recognize one three-switch shot with a timeout.
5. Award points and record one simulated lighting effect.
6. Add `pytest` tests for correct order, wrong order, timeout, and shared-switch behavior.
7. Add a command-line demo and GitHub Actions test workflow.

**Definition of done:** the same core test suite runs on Windows and Linux; no Raspberry Pi libraries are imported; outputs are reproducible from the same input trace.

## 11. Open decisions to resolve before hardware integration

- Exact CD74HC4067 wiring, signal levels, pull resistors, and mux scan implementation.
- Switch-by-switch debounce and pulse-duration requirements.
- Which actuators need dedicated low-latency control and what independent cutoff hardware will be used.
- How the master safety relay is wired and supervised.
- Choice of input polling thread versus asynchronous task, based on measured jitter.
- Serial protocol for the Arduino GIGA.
- Display/audio libraries and threading model.
- Final shot schema, scoring rules, and ball lifecycle.

Record resolved choices as architecture decision records (ADRs) under `docs/decisions/` when they materially affect module boundaries or safety.

## 12. Documentation conventions

All repository documentation, comments, docstrings, public identifiers, and commit messages are written in English. Use Python type hints and PEP 8 naming. Keep the README focused on project introduction and usage; maintain electrical details in `docs/hardware.md`; maintain gameplay definitions in `docs/game-rules.md`.