"""
io_boundary.py — Exogenous Entropy & I/O Boundary Conditions

Stage 5 of the Universality Pipeline.

Emulating real programs requires handling external entropy: keyboard input,
network packets, timer interrupts, disk reads. These are events that
cannot be predicted from the program's internal state alone.

The I/O Boundary Engine treats external events as topological injections:
sudden influxes of Berry curvature that the system must absorb, quantize,
and integrate into the ongoing geometric trajectory.

Architecture:
    IOEvent:         A single external input (keystroke, interrupt, packet)
    IOBoundary:      Manages the event queue and orbit key re-calibration
    EntropyAbsorber: Smooths external entropy into the geometric model

Key Equations:
    Pre-event state:   q(t) follows orbit key (c1, c2)
    Event injection:   q(t_event) receives external data D
    Post-event state:  q(t) follows NEW orbit key (c1', c2') fitted from
                       the post-event trajectory
    Continuity:        q(t_event-) ~= q(t_event+)  (no discontinuity)

Strategy:
    When an I/O event occurs at cycle T:
        1. Close the current InstructionBlock at T
        2. Inject the event data into the state vector
        3. Re-fit orbit keys starting from T+1
        4. Open a new InstructionBlock with the post-event keys
        5. Record the event boundary in the Living Atlas
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from general_bit_predict import GeneralOrbitEstimator, OrbitKey, GeneralBitDaemon
from living_atlas import AtlasQuaternion


# ======================================================================
#  IOEvent — A single external input
# ======================================================================

@dataclass
class IOEvent:
    """
    An external I/O event that injects entropy into the execution.

    Fields:
        cycle:      when the event occurs
        event_type: category (e.g., "keypress", "interrupt", "packet")
        data:       the raw event data (bytes or int)
        target:     which register/address is affected
        consumed:   True after the event has been absorbed
    """
    cycle: int
    event_type: str
    data: Any
    target: Optional[int] = None  # Register index or memory address
    consumed: bool = False

    def to_dict(self) -> Dict:
        return {
            "cycle": self.cycle,
            "type": self.event_type,
            "data": self.data if isinstance(self.data, (int, str)) else str(self.data),
            "target": self.target,
            "consumed": self.consumed,
        }


# ======================================================================
#  EntropyAbsorber — Smooths external entropy into the geometric model
# ======================================================================

class EntropyAbsorber:
    """
    Absorbs external entropy by re-fitting orbit keys after an I/O event.

    When an event occurs:
        1. The pre-event orbit key is preserved (for the block before)
        2. The event data modifies the state vector at the event cycle
        3. A new orbit key is fitted from the post-event trajectory
        4. The transition is recorded as a Berry phase discontinuity

    The absorber minimizes the "shock" of external input by computing
    the minimal perturbation to the existing orbit key that accounts
    for the new data.
    """

    def __init__(self, modulus: int):
        self.modulus = modulus
        self.estimator = GeneralOrbitEstimator(modulus)

    def absorb(
        self,
        pre_event_values: List[int],
        event_data: int,
        post_event_values: List[int],
    ) -> Tuple[Optional[OrbitKey], Optional[OrbitKey], float]:
        """
        Absorb an I/O event and return pre/post orbit keys + perturbation.

        Returns:
            pre_key:      orbit key before the event
            post_key:     orbit key after the event
            perturbation: magnitude of the orbit key change (0 = no change)
        """
        # Fit pre-event key
        pre_key = None
        if len(pre_event_values) >= 4:
            vals = pre_event_values[-4:]
            c = self.estimator.estimate(vals[0], vals[1], vals[2], vals[3])
            if c is not None:
                pre_key = OrbitKey(
                    c1=c[0], c2=c[1], a0=vals[0], a1=vals[1],
                    modulus=self.modulus,
                )

        # Fit post-event key
        post_key = None
        if len(post_event_values) >= 4:
            vals = post_event_values[:4]
            c = self.estimator.estimate(vals[0], vals[1], vals[2], vals[3])
            if c is not None:
                post_key = OrbitKey(
                    c1=c[0], c2=c[1], a0=vals[0], a1=vals[1],
                    modulus=self.modulus,
                )

        # Compute perturbation magnitude
        perturbation = 0.0
        if pre_key and post_key:
            q_pre = AtlasQuaternion.from_orbit_key(
                pre_key.c1, pre_key.c2, self.modulus
            )
            q_post = AtlasQuaternion.from_orbit_key(
                post_key.c1, post_key.c2, self.modulus
            )
            perturbation = q_pre.geodesic_distance(q_post)

        return pre_key, post_key, perturbation


# ======================================================================
#  IOBoundary — Event queue and boundary management
# ======================================================================

class IOBoundary:
    """
    Manages the I/O event queue and integrates external events into
    the Universal Emulator's geometric model.

    The IOBoundary sits between the external world and the Atlas Compiler.
    It intercepts events, schedules them at specific cycles, and triggers
    orbit key re-calibration when they occur.

    Usage:
        boundary = IOBoundary(modulus=256)
        boundary.schedule(IOEvent(cycle=50, event_type="keypress", data=0x41))
        boundary.schedule(IOEvent(cycle=100, event_type="interrupt", data=0))

        # During execution, check for pending events:
        events = boundary.events_at(cycle=50)
        for event in events:
            state = boundary.apply_event(event, current_state)
    """

    def __init__(self, modulus: int):
        self.modulus = modulus
        self.absorber = EntropyAbsorber(modulus)
        self.event_queue: List[IOEvent] = []
        self.event_log: List[Dict] = []
        self._handlers: Dict[str, Callable] = {}

    def register_handler(
        self, event_type: str, handler: Callable[[IOEvent, List[int]], List[int]]
    ) -> None:
        """Register a handler function for a specific event type."""
        self._handlers[event_type] = handler

    def schedule(self, event: IOEvent) -> None:
        """Schedule an I/O event at a specific cycle."""
        self.event_queue.append(event)
        self.event_queue.sort(key=lambda e: e.cycle)

    def events_at(self, cycle: int) -> List[IOEvent]:
        """Return all unconsumed events scheduled at the given cycle."""
        return [
            e for e in self.event_queue
            if e.cycle == cycle and not e.consumed
        ]

    def pending_before(self, cycle: int) -> List[IOEvent]:
        """Return all unconsumed events before the given cycle."""
        return [
            e for e in self.event_queue
            if e.cycle <= cycle and not e.consumed
        ]

    def apply_event(
        self,
        event: IOEvent,
        current_state: List[int],
        history: Optional[List[List[int]]] = None,
    ) -> Tuple[List[int], Dict]:
        """
        Apply an I/O event to the current state vector.

        Returns:
            new_state:  the modified state vector
            metadata:   dict with absorption details
        """
        new_state = list(current_state)

        # Apply the event data
        if event.event_type in self._handlers:
            new_state = self._handlers[event.event_type](event, new_state)
        elif event.target is not None and event.target < len(new_state):
            # Default: inject event data into the target register
            if isinstance(event.data, int):
                new_state[event.target] = event.data % self.modulus
        else:
            # No target specified — inject into first register
            if isinstance(event.data, int):
                new_state[0] = (new_state[0] + event.data) % self.modulus

        # Compute absorption metrics using real trajectory data
        # Pre-event: last 4 states from history (register 0 of each)
        pre_vals = []
        if history and len(history) >= 4:
            pre_vals = [v[0] for v in history[-4:]]
        elif history:
            pre_vals = [v[0] for v in history]

        # Post-event: construct from history tail + new state to give the
        # absorber a real trajectory window rather than a degenerate constant
        post_vals = []
        if history and len(history) >= 3:
            # Use last 3 history states + new state as the post-event window
            post_vals = [v[0] for v in history[-3:]] + [new_state[0]]
        elif history:
            post_vals = [v[0] for v in history] + [new_state[0]]
            # Pad to minimum 4 if needed
            while len(post_vals) < 4:
                post_vals.append(new_state[0])
        else:
            # No history at all — cannot compute meaningful perturbation
            post_vals = [new_state[0]] * 4

        _, _, perturbation = self.absorber.absorb(
            pre_vals, event.data if isinstance(event.data, int) else 0, post_vals
        )

        event.consumed = True
        metadata = {
            "event": event.to_dict(),
            "perturbation": perturbation,
            "state_delta": sum(
                1 for a, b in zip(current_state, new_state) if a != b
            ),
        }
        self.event_log.append(metadata)
        return new_state, metadata

    def next_event_cycle(self, after: int = 0) -> Optional[int]:
        """Return the cycle of the next unconsumed event after the given cycle."""
        for e in self.event_queue:
            if e.cycle > after and not e.consumed:
                return e.cycle
        return None

    def statistics(self) -> Dict:
        """Summary of I/O boundary state."""
        total = len(self.event_queue)
        consumed = sum(1 for e in self.event_queue if e.consumed)
        types = set(e.event_type for e in self.event_queue)
        avg_perturb = 0.0
        if self.event_log:
            avg_perturb = sum(
                m["perturbation"] for m in self.event_log
            ) / len(self.event_log)
        return {
            "total_events": total,
            "consumed": consumed,
            "pending": total - consumed,
            "event_types": sorted(types),
            "avg_perturbation": avg_perturb,
        }

    def print_report(self) -> None:
        """Print the I/O boundary state."""
        stats = self.statistics()
        print("\n  =============================================")
        print("  I/O BOUNDARY -- Exogenous Entropy Manager")
        print("  =============================================")
        print(f"    Total events:      {stats['total_events']}")
        print(f"    Consumed:          {stats['consumed']}")
        print(f"    Pending:           {stats['pending']}")
        print(f"    Event types:       {', '.join(stats['event_types'])}")
        print(f"    Avg perturbation:  {stats['avg_perturbation']:.4f} rad")

        if self.event_log:
            print(f"\n    Event Log:")
            for entry in self.event_log[:10]:
                e = entry["event"]
                print(
                    f"      Cycle {e['cycle']:>5}: {e['type']:<12} "
                    f"data={e['data']:<6} perturb={entry['perturbation']:.4f} "
                    f"delta={entry['state_delta']}"
                )
        print()


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== I/O BOUNDARY -- Exogenous Entropy Manager ===\n")

    MODULUS = 256

    # --- Test 1: Basic event scheduling and absorption ---
    print("  Test 1: Schedule and absorb I/O events")
    boundary = IOBoundary(modulus=MODULUS)

    # Simulate a program where keyboard input arrives at specific cycles
    boundary.schedule(IOEvent(cycle=10, event_type="keypress", data=0x41, target=0))
    boundary.schedule(IOEvent(cycle=25, event_type="keypress", data=0x42, target=0))
    boundary.schedule(IOEvent(cycle=50, event_type="interrupt", data=0, target=3))

    # Simulate execution
    state = [0, 0, 0, 200]  # [A, X, Y, SP]
    history = []

    for cycle in range(60):
        # Check for events at this cycle
        events = boundary.events_at(cycle)
        for event in events:
            state, meta = boundary.apply_event(event, state, history)
            print(f"    Cycle {cycle}: absorbed {event.event_type} -> state={state}")

        history.append(list(state))
        # Normal execution: A increments
        state[0] = (state[0] + 3) % MODULUS

    boundary.print_report()

    # --- Test 2: Custom event handler ---
    print("  Test 2: Custom event handler (XOR mask)")
    boundary2 = IOBoundary(modulus=MODULUS)

    def xor_handler(event: IOEvent, state: List[int]) -> List[int]:
        """XOR all registers with the event data."""
        return [(s ^ event.data) % MODULUS for s in state]

    boundary2.register_handler("xor_mask", xor_handler)
    boundary2.schedule(IOEvent(cycle=0, event_type="xor_mask", data=0xFF))

    state2 = [10, 20, 30, 40]
    state2, meta2 = boundary2.apply_event(
        boundary2.events_at(0)[0], state2
    )
    expected = [245, 235, 225, 215]  # XOR with 0xFF
    match = state2 == expected
    print(f"    Input:    [10, 20, 30, 40]")
    print(f"    XOR 0xFF: {state2}")
    print(f"    Expected: {expected}")
    print(f"    Match:    {'YES' if match else 'NO'}")

    # --- Test 3: Event-driven orbit key re-calibration ---
    print("\n  Test 3: Orbit key re-calibration after event")
    absorber = EntropyAbsorber(modulus=MODULUS)

    # Pre-event: linear sequence stride +5
    pre = [0, 5, 10, 15, 20, 25, 30, 35]
    # Post-event: linear sequence stride +7 (event changed the law)
    post = [35, 42, 49, 56, 63, 70, 77, 84]

    pre_key, post_key, perturbation = absorber.absorb(pre, 0x41, post)
    print(f"    Pre-event key:  ({pre_key.c1}, {pre_key.c2})" if pre_key else "    Pre-event key:  None")
    print(f"    Post-event key: ({post_key.c1}, {post_key.c2})" if post_key else "    Post-event key: None")
    print(f"    Perturbation:   {perturbation:.4f} rad ({math.degrees(perturbation):.1f} deg)")
    print(f"    Law changed:    {'YES' if perturbation > 0.01 else 'NO'}")

    print("\n  === I/O Boundary tests complete ===\n")
