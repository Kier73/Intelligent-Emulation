"""Organism Loop — the continuous autonomous economic cycle.

Math: the organism is a discrete dynamical system:

    S_(t+1) = M(O(S_t))

where:
    O = observe: scan public surfaces, collect events
    M = metabolize: generate artifacts, publish proofs, update feed
    S = system state: ledger, artifact inventory, strategy parameters

The loop runs indefinitely. It is the "while True" from Section 7
of the Stigmergy document.

Success is not measured by revenue. The current closure predicate is deliberately
stricter than a payment-file sighting: a trusted verifier must confirm a positive,
unique payment tied to a generated artifact, its published proof digest, and a
verification receipt digest. Strategy persistence/adaptation after closure is
not yet implemented and is not claimed by this module.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Mapping

from autonomous_scanner import ScanTarget, run_scan, scan_result_to_json
from latent_tool_extractor import (
    ArtifactBundle,
    generate_artifact_bundle,
    generate_preview,
    write_artifact_bundle,
)
from mutation_engine import MutationEngine, StrategyState


LOOP_SCHEMA = "intelligent_emulation.organism_loop.v1"
LEDGER_SCHEMA = "intelligent_emulation.organism_loop.ledger.v1"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        character in "0123456789abcdef" for character in value.lower()
    )


def _positive_amount(value: Any) -> bool:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return False
    return amount.is_finite() and amount > 0



# ---------------------------------------------------------------------------
# Ledger — append-only economic memory
# ---------------------------------------------------------------------------


@dataclass
class LedgerEntry:
    """One event in the organism's economic memory."""
    timestamp: str
    event_type: str  # artifact_generated, proof_published, preview_exposed,
                     # payment_received, mutation_applied, scan_completed
    artifact_id: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class Ledger:
    """Append-only economic ledger.

    Math: the ledger L is a monotonically growing sequence of events
    L = (e_1, e_2, ..., e_n) where each e_i is timestamped and typed.
    The ledger is the organism's memory of its own economic history.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.entries: list[LedgerEntry] = []
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise RuntimeError(f"cannot read organism ledger: {self.path}") from exc
        for line_number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if not isinstance(data, Mapping):
                    raise TypeError("ledger row must be a JSON object")
                self.entries.append(LedgerEntry(**data))
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                raise RuntimeError(
                    f"organism ledger is corrupt at line {line_number}; refusing silent reset"
                ) from exc

    def append(self, entry: LedgerEntry) -> None:
        payload = {
            "timestamp": entry.timestamp,
            "event_type": entry.event_type,
            "artifact_id": entry.artifact_id,
            "details": entry.details,
        }
        serialized = json.dumps(payload, sort_keys=True, allow_nan=False)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(serialized + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.entries.append(entry)

    def count_by_type(self, event_type: str) -> int:
        return sum(1 for e in self.entries if e.event_type == event_type)

    def has_metabolic_closure(self) -> bool:
        """Require a verified payment tied to a generated, proof-published artifact."""
        generated = {
            entry.artifact_id for entry in self.entries
            if entry.event_type == "artifact_generated" and entry.artifact_id
        }
        published_proofs = {
            entry.artifact_id: entry.details.get("proof_digest")
            for entry in self.entries
            if entry.event_type == "proof_published" and entry.artifact_id
            and _is_sha256(entry.details.get("proof_digest"))
        }
        for entry in self.entries:
            if entry.event_type != "payment_received":
                continue
            details = entry.details
            if details.get("verified") is not True:
                continue
            if entry.artifact_id not in generated:
                continue
            if published_proofs.get(entry.artifact_id) != details.get("proof_digest"):
                continue
            if not details.get("payment_id"):
                continue
            if not _is_sha256(details.get("verification_receipt_digest")):
                continue
            if not _positive_amount(details.get("amount")):
                continue
            return True
        return False

    def last_n(self, n: int = 10) -> list[LedgerEntry]:
        return self.entries[-n:]


# ---------------------------------------------------------------------------
# Organism state
# ---------------------------------------------------------------------------


@dataclass
class OrganismState:
    """Complete state of the autonomous organism."""
    cycle_count: int = 0
    artifacts_generated: int = 0
    proofs_published: int = 0
    previews_exposed: int = 0
    payments_received: int = 0
    payment_claims: int = 0
    mutations_applied: int = 0
    last_scan_time: str = ""
    last_artifact_time: str = ""
    metabolic_closure: bool = False
    level: int = 0  # Success ladder level (0-6)

    def update_level(self, ledger: Ledger) -> None:
        """Update the success ladder level.

        Math: level L = max(l : conditions(l) hold)

        Level 0: system runs, has memory, has public surface
        Level 1: first artifact generated
        Level 2: first proof published
        Level 3: first external attention (non-owner interaction)
        Level 4: first economic signal (unverified payment claim or verified payment)
        Level 5: verified value linked to a generated artifact and published proof
        Level 6: first reproduction (pattern reused for new artifact class)
        """
        if self.metabolic_closure:
            self.level = max(self.level, 5)
        elif self.payments_received > 0 or self.payment_claims > 0:
            self.level = max(self.level, 4)
        elif self.previews_exposed > 0:
            self.level = max(self.level, 3)
        elif self.proofs_published > 0:
            self.level = max(self.level, 2)
        elif self.artifacts_generated > 0:
            self.level = max(self.level, 1)
        else:
            self.level = 0


# ---------------------------------------------------------------------------
# Organism loop
# ---------------------------------------------------------------------------


class OrganismLoop:
    """The continuous autonomous economic cycle.

    Math: the organism loop is the discrete dynamical system
    S_(t+1) = M(O(S_t)) where:
        O = observe (scan + collect events)
        M = metabolize (generate + publish + update)
    """

    def __init__(
        self,
        project_root: Path,
        *,
        ledger_path: Path | None = None,
        artifacts_dir: Path | None = None,
        scan_interval_seconds: int = 3600,
        max_artifacts_per_cycle: int = 3,
        payment_verifier: Callable[[Mapping[str, Any]], Mapping[str, Any] | None] | None = None,
    ) -> None:
        self.project_root = project_root.resolve()
        self.a_infra = self.project_root / "A_Infra"
        self.ledger = Ledger(
            ledger_path or self.a_infra / "distribution" / "cell_surface" / "public" / "ledger.jsonl"
        )
        self.artifacts_dir = (
            artifacts_dir or self.a_infra / "distribution" / "cell_surface" / "public" / "artifacts" / "generated"
        )
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.scan_interval = scan_interval_seconds
        self.max_artifacts_per_cycle = max_artifacts_per_cycle
        self.payment_verifier = payment_verifier
        self.state = OrganismState()
        self.mutation_engine = MutationEngine()
        self.strategy = StrategyState()

    def observe(self) -> list[ScanTarget]:
        """Observe phase: scan public surfaces, rank candidates.

        Math: O(S) = sort(filter(scan(), safety), score, desc)
        """
        result = run_scan()
        self.state.last_scan_time = utc_now()

        self.ledger.append(LedgerEntry(
            timestamp=utc_now(),
            event_type="scan_completed",
            details={
                "candidate_count": len(result.candidates),
                "rejected_count": len(result.rejected),
                "top_score": round(result.candidates[0].score, 4) if result.candidates else 0,
            },
        ))

        return result.candidates

    def try_generate(self, target: ScanTarget, content: str) -> ArtifactBundle | None:
        """Attempt to generate an artifact from a target.

        Math: generate G(t, content) = ArtifactBundle | None
        where None indicates the surface could not be converted.
        """
        bundle = generate_artifact_bundle(
            content=content,
            source=target.url,
            name=target.name,
            description=target.description,
            intent=f"Search, filter, and query {target.name} — return normalized JSON",
            price=self.strategy.current_price,
            hint=target.surface_type if target.surface_type in ("csv", "json") else "",
        )

        if bundle is not None:
            self.state.artifacts_generated += 1
            self.state.last_artifact_time = utc_now()

            self.ledger.append(LedgerEntry(
                timestamp=utc_now(),
                event_type="artifact_generated",
                artifact_id=bundle.artifact_id,
                details={
                    "source": target.url,
                    "name": target.name,
                    "price": bundle.price,
                    "artifact_hash": bundle.artifact_hash,
                    "proof_digest": bundle.proof.get("proof_digest", ""),
                },
            ))

        return bundle

    def publish(self, bundle: ArtifactBundle) -> dict[str, str]:
        """Publish phase: write artifact, expose preview, update feed.

        Math: publish P(A) writes the artifact to disk and records
        the publication event in the ledger.
        """
        paths = write_artifact_bundle(bundle, self.artifacts_dir)
        self.state.proofs_published += 1

        self.ledger.append(LedgerEntry(
            timestamp=utc_now(),
            event_type="proof_published",
            artifact_id=bundle.artifact_id,
            details={
                "proof_digest": bundle.proof.get("proof_digest", ""),
                "files": list(paths.keys()),
            },
        ))

        # Write preview
        preview = generate_preview(bundle)
        preview_path = self.artifacts_dir / bundle.artifact_id / "preview.json"
        preview_path.write_text(
            json.dumps(preview, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        self.state.previews_exposed += 1

        self.ledger.append(LedgerEntry(
            timestamp=utc_now(),
            event_type="preview_exposed",
            artifact_id=bundle.artifact_id,
            details={"preview_fields": list(preview.keys())},
        ))

        return paths

    def check_events(self) -> list[dict[str, Any]]:
        """Check for external events (payments, calls, forks).

        Math: event checking E(S) scans for external signals that
        indicate metabolic closure or selection pressure.

        In the static GitHub Pages deployment, this checks for
        evidence files that would be created by external interactions.
        """
        events: list[dict[str, Any]] = []

        # Payment files are claims, not proof. A trusted verifier must be
        # explicitly injected before any claim can become payment_received.
        payment_dir = self.a_infra / "distribution" / "cell_surface" / "public" / "payments"
        if payment_dir.exists():
            for payment_file in payment_dir.glob("*.json"):
                try:
                    raw = payment_file.read_bytes()
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, Mapping):
                        continue
                    event = {
                        "type": "payment_claimed",
                        "artifact_id": str(data.get("artifact_id", "")),
                        "amount": str(data.get("amount", "0")),
                        "timestamp": str(data.get("timestamp", utc_now())),
                        "claim_id": hashlib.sha256(raw).hexdigest(),
                        "source_file": payment_file.name,
                    }
                    if self.payment_verifier is not None:
                        try:
                            verification = self.payment_verifier(data)
                        except Exception:
                            verification = None
                        if isinstance(verification, Mapping) and verification.get("verified") is True:
                            event["type"] = "payment_received"
                            event["verification"] = dict(verification)
                    events.append(event)
                except (json.JSONDecodeError, OSError, UnicodeDecodeError):
                    continue

        return events

    def process_events(self, events: list[dict[str, Any]]) -> None:
        """Process external events and update state.

        Math: event processing updates the ledger and potentially
        triggers metabolic closure detection.
        """
        for event in events:
            event_type = event.get("type")
            if event_type not in {"payment_claimed", "payment_received"}:
                continue
            claim_id = str(event.get("claim_id", ""))
            prior_claims = [
                entry for entry in self.ledger.entries
                if claim_id and entry.details.get("claim_id") == claim_id
                and entry.event_type in {"payment_claimed", "payment_received"}
            ]
            if any(entry.event_type == "payment_received" for entry in prior_claims):
                continue
            if event_type == "payment_claimed" and prior_claims:
                continue

            artifact_id = str(event.get("artifact_id", ""))
            amount = event.get("amount", "0")
            details: dict[str, Any] = {
                "amount": str(amount),
                "claim_id": claim_id,
                "source_file": str(event.get("source_file", "")),
            }
            accepted = False
            if event_type == "payment_received":
                verification = event.get("verification", {})
                if isinstance(verification, Mapping):
                    payment_id = str(verification.get("payment_id", ""))
                    proof_digest = str(verification.get("proof_digest", ""))
                    receipt_digest = str(verification.get("receipt_digest", ""))
                    generated = any(
                        entry.event_type == "artifact_generated" and entry.artifact_id == artifact_id
                        for entry in self.ledger.entries
                    )
                    published_proof = any(
                        entry.event_type == "proof_published"
                        and entry.artifact_id == artifact_id
                        and entry.details.get("proof_digest") == proof_digest
                        for entry in self.ledger.entries
                    )
                    duplicate_payment = any(
                        entry.event_type == "payment_received"
                        and entry.details.get("payment_id") == payment_id
                        for entry in self.ledger.entries
                    )
                    accepted = (
                        verification.get("verified") is True
                        and bool(payment_id)
                        and not duplicate_payment
                        and generated
                        and published_proof
                        and _is_sha256(proof_digest)
                        and _is_sha256(receipt_digest)
                        and _positive_amount(amount)
                    )
                    if accepted:
                        details.update({
                            "verified": True,
                            "payment_id": payment_id,
                            "proof_digest": proof_digest,
                            "verification_receipt_digest": receipt_digest,
                            "provider": str(verification.get("provider", "")),
                        })

            if accepted:
                self.ledger.append(LedgerEntry(
                    timestamp=str(event.get("timestamp", utc_now())),
                    event_type="payment_received",
                    artifact_id=artifact_id,
                    details=details,
                ))
                self.state.payments_received += 1
                self.state.metabolic_closure = self.ledger.has_metabolic_closure()
            else:
                self.ledger.append(LedgerEntry(
                    timestamp=str(event.get("timestamp", utc_now())),
                    event_type="payment_claimed",
                    artifact_id=artifact_id,
                    details=details,
                ))
                self.state.payment_claims += 1

    def mutate_if_needed(self) -> None:
        """Apply mutation if no external signal received.

        Math: mutation M(S) adjusts strategy parameters when
        no_payment_for_interval(events) is true.
        """
        if self.state.payments_received == 0 and self.state.cycle_count > 0:
            old_strategy = StrategyState(
                current_price=self.strategy.current_price,
                target_class=self.strategy.target_class,
            )
            self.strategy = self.mutation_engine.mutate(self.strategy, self.state)
            self.state.mutations_applied += 1

            self.ledger.append(LedgerEntry(
                timestamp=utc_now(),
                event_type="mutation_applied",
                details={
                    "old_price": old_strategy.current_price,
                    "new_price": self.strategy.current_price,
                    "old_target_class": old_strategy.target_class,
                    "new_target_class": self.strategy.target_class,
                    "cycle": self.state.cycle_count,
                },
            ))

    def run_cycle(self, test_content: dict[str, str] | None = None) -> dict[str, Any]:
        """Run one complete organism cycle.

        Math: one cycle C(S) = mutate(process(publish(generate(observe(S)))))

        Args:
            test_content: Optional mapping of URL -> content for testing
                         without network access.

        Returns:
            Cycle summary with state and artifacts generated.
        """
        self.state.cycle_count += 1
        cycle_artifacts: list[str] = []

        # 1. Observe
        candidates = self.observe()

        # 2. Generate and publish
        generated = 0
        for target in candidates[:self.max_artifacts_per_cycle]:
            # Get content (from test data or skip in production)
            content = ""
            if test_content and target.url in test_content:
                content = test_content[target.url]
            elif test_content is not None:
                continue  # Skip targets without test content
            else:
                # In production, would fetch from URL
                # For now, skip network-dependent targets
                continue

            bundle = self.try_generate(target, content)
            if bundle is not None:
                self.publish(bundle)
                cycle_artifacts.append(bundle.artifact_id)
                generated += 1

        # 3. Check for external events
        events = self.check_events()
        self.process_events(events)

        # 4. Mutate if needed
        self.mutate_if_needed()

        # 5. Update level
        self.state.update_level(self.ledger)

        return {
            "cycle": self.state.cycle_count,
            "level": self.state.level,
            "artifacts_this_cycle": cycle_artifacts,
            "total_artifacts": self.state.artifacts_generated,
            "total_proofs": self.state.proofs_published,
            "metabolic_closure": self.state.metabolic_closure,
            "payments_received": self.state.payments_received,
            "payment_claims": self.state.payment_claims,
            "mutations": self.state.mutations_applied,
            "strategy": {
                "price": self.strategy.current_price,
                "target_class": self.strategy.target_class,
            },
        }

    def run(self, *, max_cycles: int = 0, test_content: dict[str, str] | None = None) -> None:
        """Run the organism loop continuously or for N cycles.

        Math: the loop is the infinite iteration
            while True: S = C(S)
        with optional early termination after max_cycles.
        """
        cycle = 0
        while max_cycles == 0 or cycle < max_cycles:
            try:
                summary = self.run_cycle(test_content=test_content)
                print(json.dumps(summary, indent=2))

                if self.state.metabolic_closure:
                    print("\n🧬 METABOLIC CLOSURE ACHIEVED — external value received!")
                    print("   The loop has closed. Dust became cell.")

                cycle += 1

                if max_cycles == 0:
                    time.sleep(self.scan_interval)

            except KeyboardInterrupt:
                print("\nOrganism loop interrupted by operator.")
                break
            except Exception as e:
                print(f"Cycle error: {e}")
                traceback.print_exc()
                if max_cycles == 0:
                    time.sleep(60)  # Back off on error
                cycle += 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the autonomous organism loop.")
    parser.add_argument("--workspace", default=".", help="Project root directory")
    parser.add_argument("--cycles", type=int, default=1, help="Number of cycles (0 for infinite)")
    parser.add_argument("--interval", type=int, default=3600, help="Seconds between cycles")
    args = parser.parse_args()

    loop = OrganismLoop(
        Path(args.workspace),
        scan_interval_seconds=args.interval,
        max_artifacts_per_cycle=3,
    )
    loop.run(max_cycles=args.cycles)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
