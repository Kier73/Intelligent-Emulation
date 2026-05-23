"""
agent_attention_utils.py
========================
Deployable agent utilities distilled from present_attention_ex.py
and VL_present_attention.py.

Seven primitives, organised by what problem they solve for an agent:

  1. DaemonPredictor      — O(1) forward simulation from 4 observations
  2. PhaseMonitor         — Self-monitoring in the 2D (λ, μ) phase space
  3. NoveltyDetector      — Detect genuine reorientation vs smooth traversal
  4. CompletionProbe      — Epistemic openness signal from sub-probability weights
  5. MomentumLockAlert    — Early warning before history dominates context
  6. LateralTransferIndex — Structural equivalence between tasks (free transfer)
  7. BerryAlertSensor     — Parameter sensitivity near phase boundary

Each is self-contained. Import the ones you need.

─────────────────────────────────────────────────────────────────
AGENT DEPLOYMENT TIERS
─────────────────────────────────────────────────────────────────

  Tier 1 (no additional infrastructure):
    DaemonPredictor, NoveltyDetector, CompletionProbe

  Tier 2 (needs access to attention parameters):
    PhaseMonitor, MomentumLockAlert

  Tier 3 (needs cross-task memory):
    LateralTransferIndex, BerryAlertSensor

─────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import math
import numpy as np
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, NamedTuple, Optional, Tuple


# =============================================================================
# 1. DAEMON PREDICTOR
# =============================================================================
# Problem: an agent monitors a scalar signal (loss, reward, attention norm,
# KV-cache statistic…). Predicting its future value naively requires running
# k forward steps. With 4 observations of a second-order linear recurrence,
# you can predict ANY future value in O(1).
#
# When this applies: any signal whose update rule is (approximately)
#   a(n) = c₁·a(n-1) + c₂·a(n-2)
# This includes EMA variants, softmax fixed-point iterates, value-function
# updates under linear dynamics, and gradient norm trajectories.
#
# Agent operations unlocked:
#   · Predict convergence time without running to completion
#   · Detect divergence (|λ_d| > 1) after only 4 steps
#   · Resume prediction after an observation gap (cold-start)
#   · Replace stored trajectory with 4-number summary (c1,c2,A,B)
# =============================================================================

class PhaseClass:
    OSCILLATORY = "oscillatory"   # Δ < 0: complex eigenvalues, bounded
    HYPERBOLIC  = "hyperbolic"    # Δ > 0: real eigenvalues, may diverge
    CRITICAL    = "critical"      # Δ ≈ 0: at the degeneracy boundary
    DEGENERATE  = "degenerate"    # repeated eigenvalue


@dataclass(frozen=True)
class Daemon:
    """
    The complete identity of a second-order linear recurrence.
    eval(n) = A·λ_d^n + B·μ_d^n  [Binet form, O(1) per call]

    Four numbers (c1, c2, A, B) replace an entire trajectory.
    """
    c1: float           # recurrence coefficient (sum of eigenvalues)
    c2: float           # recurrence coefficient (neg product of eigenvalues)
    lambda_d: complex   # dominant eigenvalue
    mu_d: complex       # secondary eigenvalue
    A: complex          # Binet amplitude
    B: complex          # Binet amplitude
    discriminant: float # Δ = c2 + c1²/4.  Δ<0 oscillatory, Δ>0 hyperbolic
    phase_class: str
    origin_index: int   # index t of the 4-term window used for resurrection

    def eval(self, n: int) -> float:
        """O(1) evaluation at any index n."""
        if self.phase_class == PhaseClass.DEGENERATE:
            return float(np.real((self.A + self.B * n) * self.lambda_d ** n))
        return float(np.real(self.A * self.lambda_d ** n + self.B * self.mu_d ** n))

    @property
    def is_stable(self) -> bool:
        return abs(self.lambda_d) <= 1.0 + 1e-9 and abs(self.mu_d) <= 1.0 + 1e-9

    @property
    def dominant_magnitude(self) -> float:
        return abs(self.lambda_d)

    def steps_to_convergence(self, tol: float = 0.01) -> Optional[int]:
        """
        Closed-form: smallest k such that |A|·|λ_d|^k < tol.
        Returns None if the sequence diverges.
        """
        if not self.is_stable:
            return None
        amp = abs(self.A)
        if amp < 1e-15:
            return 0
        ratio = tol / amp
        if ratio >= 1.0:
            return 0
        mag = abs(self.lambda_d)
        if mag < 1e-15 or mag >= 1.0:
            return None
        return int(math.ceil(math.log(ratio) / math.log(mag)))


class DaemonPredictor:
    """
    Resurrects a Daemon from 4 consecutive observations and provides
    O(1) prediction of any future value.

    Usage:
        pred = DaemonPredictor()
        for obs in stream:
            pred.update(obs)
            if pred.ready:
                future_50 = pred.eval(50)      # O(1), no iteration
                print(pred.daemon.phase_class)  # convergence status
    """

    _EPS_CRITICAL = 1e-4

    def __init__(self, window_start: int = 0):
        self._buf: List[float] = []
        self._window_start = window_start
        self._daemon: Optional[Daemon] = None

    def update(self, value: float) -> None:
        self._buf.append(float(value))
        if len(self._buf) == 4:
            self._daemon = self._resurrect(self._buf, self._window_start)

    @property
    def ready(self) -> bool:
        return self._daemon is not None

    @property
    def daemon(self) -> Optional[Daemon]:
        return self._daemon

    def eval(self, n: int) -> Optional[float]:
        return self._daemon.eval(n) if self._daemon else None

    def eval_range(self, start: int, stop: int) -> Optional[np.ndarray]:
        if not self._daemon:
            return None
        return np.array([self._daemon.eval(n) for n in range(start, stop)])

    @classmethod
    def from_observations(cls, obs: np.ndarray, t: int = 0) -> "DaemonPredictor":
        """Cold-start: build predictor from any 4-term window of a sequence."""
        if len(obs) < t + 4:
            raise ValueError(f"Need at least {t+4} observations, got {len(obs)}")
        p = cls(window_start=t)
        for v in obs[t:t+4]:
            p.update(v)
        return p

    @classmethod
    def _resurrect(cls, buf: List[float], t: int) -> Daemon:
        a0, a1, a2, a3 = buf[0], buf[1], buf[2], buf[3]
        det = a1 * a1 - a2 * a0
        if abs(det) < 1e-14:
            raise ValueError(
                f"Singular system: sequence may be constant. det={det:.2e}"
            )
        c1 = (a2 * a1 - a3 * a0) / det
        c2 = (a3 * a1 - a2 * a2) / det
        discriminant = c2 + c1 ** 2 / 4
        disc_raw = c1 ** 2 + 4 * c2

        if abs(disc_raw) < cls._EPS_CRITICAL ** 2:
            lambda_d = complex(c1 / 2)
            mu_d = lambda_d
            phase_class = PhaseClass.DEGENERATE
            A = complex(a0)
            B = complex(a1 / c1 - a0) if abs(c1) > 1e-15 else complex(0.0)
        else:
            sq = complex(disc_raw) ** 0.5
            lambda_d = (c1 + sq) / 2
            mu_d    = (c1 - sq) / 2
            denom = lambda_d - mu_d
            a0c, a1c = complex(a0), complex(a1)
            A_local = (a1c - mu_d * a0c) / denom
            B_local = (lambda_d * a0c - a1c) / denom
            A = A_local * lambda_d ** (-t) if abs(lambda_d) > 1e-15 else A_local
            B = B_local * mu_d   ** (-t) if abs(mu_d)    > 1e-15 else B_local

            if abs(discriminant) < cls._EPS_CRITICAL:
                phase_class = PhaseClass.CRITICAL
            elif discriminant < 0:
                phase_class = PhaseClass.OSCILLATORY
            else:
                phase_class = PhaseClass.HYPERBOLIC

        return Daemon(c1=c1, c2=c2, lambda_d=lambda_d, mu_d=mu_d,
                      A=A, B=B, discriminant=discriminant,
                      phase_class=phase_class, origin_index=t)


# =============================================================================
# 2. PHASE MONITOR
# =============================================================================
# Problem: a transformer-based agent using reflexive attention and perceptual
# momentum operates in a 2D parameter space (λ, μ). Four qualitatively
# different regimes exist, and the agent can drift into undesirable ones.
#
# Regime map:
#   λ < λ_c, μ < μ_c → OPEN:           context-aware, temporally flexible
#   λ > λ_c, μ < μ_c → PRESENT_LOCKED: reflexivity collapsed to identity
#   λ < λ_c, μ > μ_c → PAST_LOCKED:    history dominates, cannot update
#   λ > λ_c, μ > μ_c → CLOSED:         fully internal, deaf to new input
#
# Agent operations unlocked:
#   · Detect regime at every step — O(1)
#   · Issue early warnings before crossing a boundary
#   · Compute exact distance to each boundary
#   · Trigger interventions (reduce μ, lower λ) before lock-in
#   · Log regime history for retrospective analysis
# =============================================================================

class Regime:
    OPEN           = "OPEN"
    PRESENT_LOCKED = "PRESENT_LOCKED"
    PAST_LOCKED    = "PAST_LOCKED"
    CLOSED         = "CLOSED"


@dataclass
class PhaseState:
    lambda_: float
    mu: float
    lambda_c: float
    mu_c: float
    regime: str
    dist_to_lambda_boundary: float   # positive = below λ_c (safe), negative = over
    dist_to_mu_boundary: float       # positive = below μ_c (safe), negative = over
    warning: bool                    # True if within warning_margin of either boundary

    @property
    def is_open(self) -> bool:
        return self.regime == Regime.OPEN

    @property
    def lambda_fraction(self) -> float:
        """λ / λ_c: how far toward the reflexivity boundary."""
        return self.lambda_ / (self.lambda_c + 1e-12)

    @property
    def mu_fraction(self) -> float:
        """μ / μ_c: how far toward the momentum lock-in boundary."""
        return self.mu / (self.mu_c + 1e-12)


class PhaseMonitor:
    """
    Tracks the agent's position in the 2D (λ, μ) phase space.

    λ_c and μ_c are the phase boundaries. They can be supplied directly
    (if known analytically) or estimated from a sweep.

    Usage:
        monitor = PhaseMonitor(lambda_c=0.95, mu_c=0.85, warning_margin=0.1)
        state = monitor.check(lambda_=0.7, mu=0.6)
        if state.warning:
            # adjust parameters before crossing into a locked regime
    """

    def __init__(
            self,
            lambda_c: float = 0.95,
            mu_c: float = 0.85,
            warning_margin: float = 0.1,
            history_len: int = 64,
    ):
        self.lambda_c = lambda_c
        self.mu_c = mu_c
        self.warning_margin = warning_margin
        self._history: Deque[PhaseState] = deque(maxlen=history_len)

    def check(self, lambda_: float, mu: float) -> PhaseState:
        above_lambda = lambda_ > self.lambda_c
        above_mu     = mu     > self.mu_c

        if   not above_lambda and not above_mu: regime = Regime.OPEN
        elif above_lambda     and not above_mu: regime = Regime.PRESENT_LOCKED
        elif not above_lambda and above_mu:     regime = Regime.PAST_LOCKED
        else:                                   regime = Regime.CLOSED

        dl = self.lambda_c - lambda_
        dm = self.mu_c - mu
        warning = (dl < self.warning_margin * self.lambda_c or
                   dm < self.warning_margin * self.mu_c)

        state = PhaseState(
            lambda_=lambda_, mu=mu,
            lambda_c=self.lambda_c, mu_c=self.mu_c,
            regime=regime,
            dist_to_lambda_boundary=dl,
            dist_to_mu_boundary=dm,
            warning=warning,
        )
        self._history.append(state)
        return state

    def regime_history(self) -> List[str]:
        return [s.regime for s in self._history]

    def time_in_regime(self) -> Dict[str, int]:
        counts: Dict[str, int] = {
            Regime.OPEN: 0, Regime.PRESENT_LOCKED: 0,
            Regime.PAST_LOCKED: 0, Regime.CLOSED: 0,
        }
        for s in self._history:
            counts[s.regime] += 1
        return counts

    def recommended_correction(self, state: PhaseState) -> Dict[str, float]:
        """
        If the agent is outside the OPEN regime, compute parameter corrections
        that bring it back inside with a margin.
        Returns deltas: apply lambda_ += delta_lambda, mu += delta_mu.
        """
        target_lambda_frac = 0.85   # aim for 85% of λ_c
        target_mu_frac     = 0.85

        delta_lambda = 0.0
        delta_mu     = 0.0

        if state.lambda_ > self.lambda_c:
            delta_lambda = target_lambda_frac * self.lambda_c - state.lambda_
        if state.mu > self.mu_c:
            delta_mu = target_mu_frac * self.mu_c - state.mu

        return {"delta_lambda": round(delta_lambda, 6),
                "delta_mu":     round(delta_mu, 6)}


# =============================================================================
# 3. NOVELTY DETECTOR
# =============================================================================
# Problem: an agent needs to know whether its current processing step is
# a genuine reorientation (insight moment) or smooth continuation.
# Explicit surprise/uncertainty estimates are expensive. Traversal curvature
# κ_t = ||c_{t+1} - 2c_t + c_{t-1}|| (second derivative of the attention
# centroid path) provides a cheap geometric proxy.
#
# Agent operations unlocked:
#   · Detect insight moments without a learned uncertainty model
#   · Measure "straightness": was the trajectory purposeful or circular?
#   · Trigger deeper processing only when κ spikes
#   · Log curvature history to identify recurring reorientation patterns
#   · Use κ sequence as input to DaemonPredictor for curvature forecasting
# =============================================================================

@dataclass
class CurvatureReading:
    step: int
    kappa: float
    is_insight: bool          # kappa > mean + 2*std over history
    smoothed_kappa: float     # EMA of kappa
    straightness: float       # ||c_end - c_start|| / sum(||c_{t+1} - c_t||)
    attention_regime: str     # "focused" | "diffuse" | "transitioning"


class NoveltyDetector:
    """
    Maintains a sliding window of attention centroids and computes
    traversal curvature κ_t in O(n) per step.

    Works with any weight matrix W_t (n×n, row-stochastic); the centroid
    is c_t = W_t @ positions, the mean attended position per query.

    Usage:
        detector = NoveltyDetector(n_positions=16)
        for W in attention_weights_over_time:
            reading = detector.update(W)
            if reading and reading.is_insight:
                trigger_deep_processing()
    """

    def __init__(
            self,
            n_positions: int,
            history_len: int = 128,
            ema_alpha: float = 0.15,
            positions: Optional[np.ndarray] = None,
    ):
        self.n = n_positions
        self.positions = positions if positions is not None else np.arange(n_positions, dtype=float)
        self._centroids: Deque[np.ndarray] = deque(maxlen=3)   # only need 3 for κ
        self._kappa_history: Deque[float] = deque(maxlen=history_len)
        self._centroid_trail: Deque[np.ndarray] = deque(maxlen=history_len)
        self._ema: float = 0.0
        self._ema_alpha = ema_alpha
        self._step = 0

    def update(self, W: np.ndarray) -> Optional[CurvatureReading]:
        centroid = W @ self.positions              # (n,): mean attended position per query row
        # Reduce to scalar: mean centroid across queries
        c = float(np.mean(centroid))
        self._centroids.append(np.array([c]))
        self._centroid_trail.append(np.array([c]))
        self._step += 1

        if len(self._centroids) < 3:
            return None

        c_prev, c_curr, c_next = list(self._centroids)
        kappa = float(np.linalg.norm(c_next - 2 * c_curr + c_prev))

        self._kappa_history.append(kappa)
        self._ema = self._ema_alpha * kappa + (1 - self._ema_alpha) * self._ema

        hist = np.array(self._kappa_history)
        mu_k  = float(np.mean(hist))
        std_k = float(np.std(hist)) if len(hist) > 1 else 0.0
        threshold = mu_k + 2 * std_k
        is_insight = kappa > threshold and std_k > 1e-9

        # Straightness over full trail
        trail = list(self._centroid_trail)
        if len(trail) >= 2:
            displacement = np.linalg.norm(trail[-1] - trail[0])
            path_length  = sum(np.linalg.norm(trail[i+1] - trail[i])
                               for i in range(len(trail)-1))
            straightness = float(displacement / (path_length + 1e-9))
        else:
            straightness = 1.0

        mean_W = float(np.mean(W))
        if mean_W > 0.8 / self.n:
            regime = "focused"
        elif mean_W < 0.3 / self.n:
            regime = "diffuse"
        else:
            regime = "transitioning"

        return CurvatureReading(
            step=self._step,
            kappa=kappa,
            is_insight=is_insight,
            smoothed_kappa=self._ema,
            straightness=straightness,
            attention_regime=regime,
        )

    def kappa_sequence(self) -> np.ndarray:
        return np.array(self._kappa_history)

    def build_predictor(self, t: int = 0) -> Optional[DaemonPredictor]:
        """
        Apply DaemonPredictor to the curvature sequence itself.
        This predicts future insight moment timing in O(1).
        """
        seq = self.kappa_sequence()
        if len(seq) < t + 4:
            return None
        return DaemonPredictor.from_observations(seq, t=t)


# =============================================================================
# 4. COMPLETION PROBE
# =============================================================================
# Problem: standard softmax forces Σ w_i = 1. The agent always "commits"
# to a full distribution. But sometimes the correct epistemic state is
# "I have not attended to everything relevant yet." The OpenDistribution
# adds Z₀ (null partition mass) so completion C = Z/(Z+Z₀) ∈ (0,1].
#
# C = 1.0: the agent has fully committed its attention (standard softmax)
# C < 1.0: the agent explicitly reserves probability mass as "unattended"
#
# This decomposes attention entropy into:
#   H_total = H(attended distribution) + H_binary(C)
#           = "uncertainty about what" + "uncertainty about whether"
#
# Agent operations unlocked:
#   · Know when attention is genuinely incomplete vs merely uncertain
#   · Use C as a stopping criterion: continue if C < threshold
#   · Surface unattended mass as an explicit epistemic state
#   · Compute the binary entropy of commitment as a separate signal
# =============================================================================

@dataclass
class CompletionResult:
    completion: float        # C = Z / (Z + Z0) ∈ (0, 1]
    weights: np.ndarray      # open weights w_i = exp(s_i) / (Z + Z0)
    null_mass: float         # 1 - C = unattended probability
    attended_entropy: float  # H(w / C): uncertainty GIVEN attending
    commitment_entropy: float # H_binary(C): uncertainty about whether attending
    total_entropy: float     # attended_entropy + commitment_entropy
    is_complete: bool        # C > completeness_threshold


class CompletionProbe:
    """
    Computes an open (incomplete) attention distribution and its
    entropy decomposition.

    Z0 can be:
      · A fixed constant (simple threshold on commitment)
      · Proportional to max score (score-dependent incompletion)
      · Learned — but even a fixed Z0 gives useful signal

    Usage:
        probe = CompletionProbe(Z0=0.5, completeness_threshold=0.85)
        result = probe(scores)
        if not result.is_complete:
            # agent should continue attending before committing
    """

    def __init__(self, Z0: float = 0.5, completeness_threshold: float = 0.85):
        self.Z0 = Z0
        self.threshold = completeness_threshold

    def __call__(self, scores: np.ndarray, Z0: Optional[float] = None) -> CompletionResult:
        Z0 = Z0 if Z0 is not None else self.Z0
        s = scores - np.max(scores)          # numerical stability
        exp_s = np.exp(s)
        Z = float(np.sum(exp_s))
        C = Z / (Z + Z0)
        weights = exp_s / (Z + Z0)

        # Attended entropy: H(w/C) = H over conditional distribution
        w_cond = weights / (C + 1e-15)
        w_cond = np.clip(w_cond, 1e-15, 1.0)
        H_attended = float(-np.sum(w_cond * np.log(w_cond)))

        # Commitment entropy: H_binary(C)
        C_ = float(np.clip(C, 1e-15, 1 - 1e-15))
        H_commit = -C_ * math.log(C_) - (1 - C_) * math.log(1 - C_)

        return CompletionResult(
            completion=C,
            weights=weights,
            null_mass=1.0 - C,
            attended_entropy=H_attended,
            commitment_entropy=H_commit,
            total_entropy=H_attended + H_commit,
            is_complete=C >= self.threshold,
        )

    def sweep_Z0(self, scores: np.ndarray,
                 Z0_values: np.ndarray) -> List[CompletionResult]:
        return [self(scores, Z0=z) for z in Z0_values]


# =============================================================================
# 5. MOMENTUM LOCK ALERT
# =============================================================================
# Problem: the agent's momentum M_t = α·M_{t-1} + (1-α)·W_t biases the
# logit matrix S → S + μ·M_t. Above the lock-in boundary μ_c, the bias
# from the accumulated past overwhelms the current context S. The agent
# can no longer update. This is the PAST_LOCKED regime.
#
# Key insight: the momentum daemon eigenvalue IS α. The forgetting factor
# is not a hyperparameter — it is the law governing the system. This means:
#   · The rate of convergence to W_star is exactly α per step
#   · The exact step at which M_t is within ε of W_star is computable
#   · The exact μ_c where lock-in occurs is derivable from α and ||W*||
#
# Agent operations unlocked:
#   · Predict exactly when momentum has converged (no simulation needed)
#   · Compute μ_c dynamically from current ||W*||_F and α
#   · Early-warning: steps_to_lockout at current (α, μ) trajectory
#   · Intervention: exact α correction needed to delay lock-in by k steps
# =============================================================================

@dataclass
class MomentumStatus:
    alpha: float
    mu: float
    W_star_norm: float
    M_norm: float
    bias_magnitude: float    # μ · ||M||_F
    context_magnitude: float # ||S||_F (baseline)
    bias_dominance: float    # bias_magnitude / context_magnitude
    steps_to_convergence: int
    is_locked: bool          # bias_dominance > 1.0
    warning: bool            # bias_dominance > 0.7


class MomentumLockAlert:
    """
    Monitors perceptual momentum and warns before the past dominates context.

    The momentum daemon eval(t) = ||W*||_F + A·α^t is exact (no approximation).
    This gives closed-form answers to "when does M converge?" and
    "when does μ·M start dominating S?"

    Usage:
        alert = MomentumLockAlert(alpha=0.9, mu=0.7)
        for W_star, S in step_outputs:
            status = alert.update(W_star, S)
            if status.warning:
                alert.reduce_mu(target_dominance=0.5)
    """

    def __init__(self, alpha: float, mu: float, initial_M: Optional[np.ndarray] = None):
        self.alpha = alpha
        self.mu = mu
        self._M: Optional[np.ndarray] = initial_M  # current momentum state
        self._step = 0

    def update(self, W_star: np.ndarray, S: np.ndarray) -> MomentumStatus:
        # Update momentum
        if self._M is None:
            self._M = np.zeros_like(W_star)
        self._M = self.alpha * self._M + (1 - self.alpha) * W_star
        self._step += 1

        W_norm  = float(np.linalg.norm(W_star, 'fro'))
        M_norm  = float(np.linalg.norm(self._M, 'fro'))
        S_norm  = float(np.linalg.norm(S, 'fro')) + 1e-9
        bias    = self.mu * M_norm
        dom     = bias / S_norm

        # Exact steps to convergence: smallest t such that |A|·α^t < 0.01·||W*||
        A_coeff = abs(0.0 - W_norm)   # M starts at 0
        tol = 0.01 * W_norm
        if A_coeff < 1e-15:
            steps = 0
        elif self.alpha >= 1.0:
            steps = -1   # never converges
        else:
            ratio = tol / (A_coeff + 1e-15)
            steps = int(math.ceil(math.log(min(ratio, 1.0)) / math.log(self.alpha))) \
                    if ratio < 1.0 else 0

        return MomentumStatus(
            alpha=self.alpha, mu=self.mu,
            W_star_norm=W_norm, M_norm=M_norm,
            bias_magnitude=bias, context_magnitude=S_norm,
            bias_dominance=dom,
            steps_to_convergence=max(0, steps - self._step),
            is_locked=dom > 1.0,
            warning=dom > 0.7,
        )

    def alpha_to_delay_lockout(
            self,
            S_norm: float,
            W_star_norm: float,
            extra_steps: int = 10,
    ) -> float:
        """
        Compute the α value that delays the point where μ·M ≈ S_norm
        by `extra_steps` additional steps.
        """
        # At convergence M ≈ W_star, so lock-in condition: μ·W_star_norm ≈ S_norm
        # To delay lock-in: we want M to converge more slowly → increase α
        # Current convergence step: t* = log(0.01) / log(α)
        if self.alpha >= 1.0 - 1e-9:
            return self.alpha
        t_star = math.log(0.01) / math.log(self.alpha)
        t_target = t_star + extra_steps
        return math.exp(math.log(0.01) / t_target)

    def reduce_mu(self, target_dominance: float = 0.5, S_norm: float = 1.0) -> float:
        """Compute μ that achieves target_dominance = μ·||M|| / S_norm."""
        if self._M is None:
            return self.mu
        M_norm = float(np.linalg.norm(self._M, 'fro')) + 1e-12
        new_mu = target_dominance * S_norm / M_norm
        self.mu = new_mu
        return new_mu


# =============================================================================
# 6. LATERAL TRANSFER INDEX
# =============================================================================
# Problem: the agent has solved task A (computed W*, trajectory, daemon).
# Task B arrives. If A and B are structurally equivalent — same orbit key
# (c₁, c₂) in the Daemon space — then B's behaviour is already known.
# No computation needed; the conjugation map gives the result directly.
#
# Two configurations are conjugate if:
#   orbit_key(A) ≈ orbit_key(B)   [within tolerance in (c₁,c₂) space]
#
# The orbit key characterises the DYNAMICAL STRUCTURE of the task, not its
# surface form. Equivalent dynamics → equivalent solutions.
#
# Agent operations unlocked:
#   · Maintain a task library keyed by (c₁, c₂)
#   · On new task: compute daemon (4 obs, O(1)) → look up library → free result
#   · Identify task families with shared dynamical structure
#   · Prioritise solving novel orbit keys over re-solving known ones
# =============================================================================

@dataclass
class TransferRecord:
    orbit_key: Tuple[float, float]   # (c1, c2) rounded to 3dp
    daemon: Daemon
    task_id: str
    result: any                       # whatever the agent computed for this task


class LateralTransferIndex:
    """
    A lightweight in-memory index mapping orbit keys to solved tasks.

    At lookup time, queries the nearest stored orbit key. If within
    tolerance, returns the stored result (free transfer). Otherwise
    signals that the task is structurally novel (needs computation).

    Usage:
        index = LateralTransferIndex(c1_tol=0.15, c2_tol=0.15)

        # after solving task A:
        index.register("task_A", daemon_A, result_A)

        # before computing task B:
        match = index.lookup(daemon_B)
        if match:
            use(match.result)   # free
        else:
            result_B = solve(task_B)
            index.register("task_B", daemon_B, result_B)
    """

    def __init__(self, c1_tol: float = 0.15, c2_tol: float = 0.15):
        self.c1_tol = c1_tol
        self.c2_tol = c2_tol
        self._records: List[TransferRecord] = []

    def register(self, task_id: str, daemon: Daemon, result: any) -> None:
        key = (round(daemon.c1, 3), round(daemon.c2, 3))
        self._records.append(TransferRecord(
            orbit_key=key, daemon=daemon, task_id=task_id, result=result
        ))

    def lookup(self, daemon: Daemon) -> Optional[TransferRecord]:
        """Return best-matching record if within tolerance, else None."""
        best: Optional[TransferRecord] = None
        best_dist = float('inf')
        for rec in self._records:
            dc1 = abs(rec.daemon.c1 - daemon.c1)
            dc2 = abs(rec.daemon.c2 - daemon.c2)
            if dc1 < self.c1_tol and dc2 < self.c2_tol:
                dist = math.hypot(dc1, dc2)
                if dist < best_dist:
                    best_dist = dist
                    best = rec
        return best

    def orbit_key_space(self) -> np.ndarray:
        """Return all stored (c1, c2) points as (N, 2) array."""
        return np.array([(r.daemon.c1, r.daemon.c2) for r in self._records])

    def novel_fraction(self, incoming_daemons: List[Daemon]) -> float:
        """What fraction of new daemons have no match in the index?"""
        if not incoming_daemons:
            return 0.0
        novel = sum(1 for d in incoming_daemons if self.lookup(d) is None)
        return novel / len(incoming_daemons)


# =============================================================================
# 7. BERRY ALERT SENSOR
# =============================================================================
# Problem: near the degeneracy parabola Δ = c₂ + c₁²/4 = 0, the Berry
# curvature F(c₁,c₂) is maximal. This means small parameter perturbations
# produce large holonomic (path-geometric) effects — the agent's behaviour
# is highly sensitive to parameter changes.
#
# Two interpretations for an agent:
#   · HIGH SENSITIVITY (|F| large): small α or λ changes have outsized
#     effects. This is either exploitable (high leverage) or dangerous
#     (high instability). The agent should slow down or exploit deliberately.
#   · LOW SENSITIVITY (|F| small): the agent is in a stable, well-behaved
#     region. Parameter exploration is safe.
#
# The parabola Δ = 0 is the exact boundary. Distance to it is |Δ| / (1 + c₁²).
#
# Agent operations unlocked:
#   · Compute geometric sensitivity of any Daemon in O(1) (just |Δ|)
#   · Detect when parameter exploration is risky
#   · Use high-|F| moments as leverage points for rapid adaptation
#   · Flag when a task's daemon is near the boundary (unstable structure)
# =============================================================================

@dataclass
class BerryReading:
    c1: float
    c2: float
    discriminant: float       # Δ = c2 + c1²/4
    distance_to_parabola: float  # |Δ| / sqrt(1 + c1²): geometric distance
    berry_proxy_F: float      # approximate F via companion eigenvector phase
    sensitivity_level: str    # "low" | "moderate" | "high" | "critical"
    exploit_or_caution: str   # "exploit" | "caution" | "safe"


class BerryAlertSensor:
    """
    Computes Berry curvature proximity for any Daemon and classifies
    the sensitivity regime.

    Usage:
        sensor = BerryAlertSensor()
        reading = sensor.measure(daemon)
        if reading.sensitivity_level == "critical":
            agent.slow_exploration()
        elif reading.exploit_or_caution == "exploit":
            agent.leverage_high_sensitivity()
    """

    def __init__(
            self,
            high_threshold: float = 0.5,
            critical_threshold: float = 0.1,
            plaquette_delta: float = 0.05,
    ):
        self.high_threshold     = high_threshold
        self.critical_threshold = critical_threshold
        self.delta              = plaquette_delta

    def measure(self, daemon: Daemon) -> BerryReading:
        c1, c2 = daemon.c1, daemon.c2
        disc = daemon.discriminant
        dist = abs(disc) / math.sqrt(1 + c1 ** 2)
        F = self._berry_plaquette(c1, c2)

        if dist < self.critical_threshold:
            level = "critical"
            action = "caution"
        elif dist < self.high_threshold:
            level = "high"
            action = "exploit"
        elif dist < 2 * self.high_threshold:
            level = "moderate"
            action = "safe"
        else:
            level = "low"
            action = "safe"

        return BerryReading(
            c1=c1, c2=c2,
            discriminant=disc,
            distance_to_parabola=dist,
            berry_proxy_F=F,
            sensitivity_level=level,
            exploit_or_caution=action,
        )

    def _berry_plaquette(self, c1: float, c2: float) -> float:
        """
        Berry curvature via lattice plaquette (VL_D §9.2):
        Compute phase link product over 4 corners of square of side δ.
        F ≈ Im(log(U01·U12·U23·U30)) / δ²
        """
        d = self.delta
        corners = [(c1, c2), (c1+d, c2), (c1+d, c2+d), (c1, c2+d)]
        psis = []
        for cc1, cc2 in corners:
            psi = self._companion_eigvec(cc1, cc2)
            if psi is None:
                return 0.0
            psis.append(psi)

        product = complex(1.0)
        for i in range(4):
            j = (i + 1) % 4
            ip = np.dot(np.conj(psis[i]), psis[j])
            a = abs(ip)
            if a < 1e-14:
                return 0.0
            product *= ip / a

        return float(np.imag(np.log(product))) / (d ** 2)

    @staticmethod
    def _companion_eigvec(c1: float, c2: float) -> Optional[np.ndarray]:
        M = np.array([[c1, c2], [1.0, 0.0]])
        vals, vecs = np.linalg.eig(M)
        idx = np.argmax(np.abs(vals))
        if np.imag(vals[idx]) < 0:
            idx = 1 - idx
        v = vecs[:, idx]
        norm = np.linalg.norm(v)
        return v / norm if norm > 1e-14 else None


# =============================================================================
# PIPELINE: ALL 7 UTILITIES IN ONE AGENT STEP
# =============================================================================

@dataclass
class AgentStepDiagnostic:
    phase: Optional[PhaseState]
    novelty: Optional[CurvatureReading]
    completion: Optional[CompletionResult]
    momentum: Optional[MomentumStatus]
    berry: Optional[BerryReading]
    transfer_match: Optional[TransferRecord]
    daemon: Optional[Daemon]

    def flags(self) -> List[str]:
        f = []
        if self.phase and not self.phase.is_open:
            f.append(f"REGIME:{self.phase.regime}")
        if self.phase and self.phase.warning:
            f.append("BOUNDARY_WARNING")
        if self.novelty and self.novelty.is_insight:
            f.append("INSIGHT_MOMENT")
        if self.completion and not self.completion.is_complete:
            f.append(f"INCOMPLETE:C={self.completion.completion:.2f}")
        if self.momentum and self.momentum.is_locked:
            f.append("MOMENTUM_LOCKED")
        if self.momentum and self.momentum.warning:
            f.append("MOMENTUM_WARNING")
        if self.berry and self.berry.sensitivity_level in ("high", "critical"):
            f.append(f"BERRY:{self.berry.sensitivity_level.upper()}")
        if self.transfer_match:
            f.append(f"LATERAL_TRANSFER:{self.transfer_match.task_id}")
        if self.daemon and not self.daemon.is_stable:
            f.append("DAEMON_UNSTABLE")
        return f


class AgentDiagnosticPipeline:
    """
    Runs all 7 utilities in a single pass over one agent step.
    Use this when you want comprehensive self-monitoring without
    managing each utility separately.

    Usage:
        pipeline = AgentDiagnosticPipeline(n_positions=16, alpha=0.9, mu=0.5)
        for W, S, scores in agent_steps:
            diag = pipeline.step(W, S, scores)
            flags = diag.flags()
            if flags:
                handle(flags)
    """

    def __init__(
            self,
            n_positions: int,
            alpha: float = 0.9,
            mu: float = 0.5,
            lambda_c: float = 0.95,
            mu_c: float = 0.85,
            lambda_: float = 0.5,
            Z0: float = 0.5,
            transfer_index: Optional[LateralTransferIndex] = None,
    ):
        self.phase_monitor   = PhaseMonitor(lambda_c=lambda_c, mu_c=mu_c)
        self.novelty         = NoveltyDetector(n_positions=n_positions)
        self.completion      = CompletionProbe(Z0=Z0)
        self.momentum_alert  = MomentumLockAlert(alpha=alpha, mu=mu)
        self.berry_sensor    = BerryAlertSensor()
        self.transfer_index  = transfer_index or LateralTransferIndex()
        self._lambda         = lambda_
        self._mu             = mu
        self._score_buf: List[float] = []
        self._predictor: Optional[DaemonPredictor] = None

    def step(
            self,
            W: np.ndarray,
            S: np.ndarray,
            scores: Optional[np.ndarray] = None,
    ) -> AgentStepDiagnostic:
        # 1. Phase
        phase = self.phase_monitor.check(lambda_=self._lambda, mu=self._mu)

        # 2. Novelty
        novelty = self.novelty.update(W)

        # 3. Completion
        comp = self.completion(scores) if scores is not None else None

        # 4. Momentum lock
        mom = self.momentum_alert.update(W, S)

        # 5. Daemon predictor (track trace(W·W^T))
        trace_val = float(np.trace(W @ W.T))
        if self._predictor is None:
            self._predictor = DaemonPredictor()
        self._predictor.update(trace_val)
        daemon = self._predictor.daemon

        # 6. Berry alert (if daemon ready)
        berry = self.berry_sensor.measure(daemon) if daemon else None

        # 7. Lateral transfer (if daemon ready)
        transfer = self.transfer_index.lookup(daemon) if daemon else None

        return AgentStepDiagnostic(
            phase=phase,
            novelty=novelty,
            completion=comp,
            momentum=mom,
            berry=berry,
            transfer_match=transfer,
            daemon=daemon,
        )


# =============================================================================
# SELF-TEST
# =============================================================================

def _run_self_test(verbose: bool = True) -> bool:
    import sys
    rng = np.random.default_rng(42)
    all_passed = True

    def check(name: str, cond: bool) -> None:
        nonlocal all_passed
        if verbose:
            print(f"  {'✓' if cond else '✗'} {name}")
        if not cond:
            all_passed = False

    if verbose:
        print("\nagent_attention_utils — self-test")
        print("─" * 50)

    # ── DaemonPredictor ──────────────────────────────────────────
    seq = np.array([1.0, 0.9, 0.82, 0.754, 0.696, 0.647])
    pred = DaemonPredictor.from_observations(seq, t=0)
    check("DaemonPredictor: ready after 4 obs", pred.ready)
    check("DaemonPredictor: predicts index 4 within 5%",
          abs(pred.eval(4) - seq[4]) / (abs(seq[4]) + 1e-9) < 0.05)
    check("DaemonPredictor: stable sequence → is_stable",
          pred.daemon.is_stable)

    # ── PhaseMonitor ─────────────────────────────────────────────
    pm = PhaseMonitor(lambda_c=0.9, mu_c=0.8, warning_margin=0.15)
    s_open = pm.check(0.4, 0.3)
    s_plock = pm.check(1.1, 0.3)
    s_mlock = pm.check(0.4, 1.0)
    s_closed = pm.check(1.1, 1.0)
    check("PhaseMonitor: OPEN regime", s_open.regime == Regime.OPEN)
    check("PhaseMonitor: PRESENT_LOCKED regime", s_plock.regime == Regime.PRESENT_LOCKED)
    check("PhaseMonitor: PAST_LOCKED regime", s_mlock.regime == Regime.PAST_LOCKED)
    check("PhaseMonitor: CLOSED regime", s_closed.regime == Regime.CLOSED)

    # ── NoveltyDetector ──────────────────────────────────────────
    n = 8
    nd = NoveltyDetector(n_positions=n)
    for _ in range(10):
        W = rng.dirichlet(np.ones(n), size=n)
        nd.update(W)
    # Inject a spike
    W_spike = np.eye(n)   # identity = maximally peaked
    reading = nd.update(W_spike)
    check("NoveltyDetector: produces CurvatureReading", reading is not None)
    check("NoveltyDetector: kappa sequence populated", len(nd.kappa_sequence()) > 0)

    # ── CompletionProbe ──────────────────────────────────────────
    cp = CompletionProbe(Z0=0.0)
    result_full = cp(np.array([1.0, 2.0, 3.0]))
    check("CompletionProbe: Z0=0 → C=1.0", abs(result_full.completion - 1.0) < 1e-6)
    cp2 = CompletionProbe(Z0=10.0)
    result_partial = cp2(np.array([1.0, 2.0, 3.0]))
    check("CompletionProbe: large Z0 → C < 1", result_partial.completion < 1.0)
    check("CompletionProbe: entropy decomposition positive",
          result_partial.attended_entropy >= 0 and result_partial.commitment_entropy >= 0)

    # ── MomentumLockAlert ────────────────────────────────────────
    mla = MomentumLockAlert(alpha=0.95, mu=0.3)
    W_star = rng.dirichlet(np.ones(4), size=4)
    S_mat  = rng.normal(size=(4, 4))
    for _ in range(5):
        status = mla.update(W_star, S_mat)
    check("MomentumLockAlert: produces MomentumStatus", isinstance(status, MomentumStatus))
    check("MomentumLockAlert: bias_dominance non-negative", status.bias_dominance >= 0)

    # ── LateralTransferIndex ─────────────────────────────────────
    idx = LateralTransferIndex(c1_tol=0.2, c2_tol=0.2)
    d1 = DaemonPredictor.from_observations(np.array([1.0, 0.9, 0.82, 0.754])).daemon
    d2 = DaemonPredictor.from_observations(np.array([2.0, 1.8, 1.64, 1.508])).daemon
    idx.register("task_A", d1, result="result_A")
    match = idx.lookup(d2)
    check("LateralTransferIndex: finds conjugate with same law", match is not None)
    # Fibonacci-like: c1=1, c2=1 — structurally unrelated to the decaying sequences
    d_novel = DaemonPredictor.from_observations(np.array([0.0, 1.0, 1.0, 2.0])).daemon
    no_match = idx.lookup(d_novel)
    check("LateralTransferIndex: returns None for novel structure", no_match is None)

    # ── BerryAlertSensor ─────────────────────────────────────────
    sensor = BerryAlertSensor()
    d_near = Daemon(c1=1.0, c2=-0.25, lambda_d=complex(0.5), mu_d=complex(0.5),
                    A=complex(1), B=complex(0), discriminant=0.0,
                    phase_class=PhaseClass.CRITICAL, origin_index=0)
    reading_near = sensor.measure(d_near)
    d_far = Daemon(c1=0.0, c2=-0.9, lambda_d=complex(0, 0.95), mu_d=complex(0, -0.95),
                   A=complex(1), B=complex(0), discriminant=-0.9,
                   phase_class=PhaseClass.OSCILLATORY, origin_index=0)
    reading_far = sensor.measure(d_far)
    check("BerryAlertSensor: critical near parabola",
          reading_near.sensitivity_level == "critical")
    check("BerryAlertSensor: lower sensitivity far from parabola",
          reading_far.sensitivity_level in ("low", "moderate"))

    # ── Pipeline ─────────────────────────────────────────────────
    pipeline = AgentDiagnosticPipeline(n_positions=6, alpha=0.9, mu=0.4)
    for _ in range(6):
        W_p = rng.dirichlet(np.ones(6), size=6)
        S_p = rng.normal(size=(6, 6))
        sc  = rng.normal(size=6)
        diag = pipeline.step(W_p, S_p, sc)
    check("Pipeline: produces AgentStepDiagnostic", isinstance(diag, AgentStepDiagnostic))
    check("Pipeline: flags() returns list", isinstance(diag.flags(), list))

    if verbose:
        print(f"\n  {'PASS' if all_passed else 'FAIL'} — "
              f"{'all checks passed' if all_passed else 'some checks failed'}")
    return all_passed


if __name__ == "__main__":
    _run_self_test(verbose=True)
