# Metropolis-Hastings (Markov Chain Monte Carlo)

## 1. Mathematical Formula
The Metropolis-Hastings algorithm is an MCMC method for obtaining a sequence of random samples from a probability distribution from which direct sampling is difficult. It generates a Markov chain where the next state $x'$ depends on the current state $x$.
A proposed state $x'$ is generated from a transition distribution $g(x'|x)$. The proposal is accepted with probability $\alpha$:
$$\alpha = \min\left(1, \frac{P(x') g(x|x')}{P(x) g(x'|x)}\right)$$

If the proposal is symmetric (i.e., $g(x'|x) = g(x|x')$), this simplifies to the standard Metropolis algorithm:
$$\alpha = \min\left(1, \frac{P(x')}{P(x)}\right)$$

## 2. Notation
*   $P(x)$: The target probability density function (can be unnormalized).
*   $g(x'|x)$: The proposal distribution.
*   $\alpha$: The acceptance probability.

## 3. Python Syntax Expression
```python
import random
import math

def metropolis_hastings_step(x_current: float, target_pdf: callable, proposal_std: float) -> float:
    \"\"\"
    Executes a single step of the MH algorithm using a symmetric Gaussian proposal.
    \"\"\"
    # Propose new state
    x_proposed = random.gauss(x_current, proposal_std)

    # Calculate target probabilities
    p_current = target_pdf(x_current)
    p_proposed = target_pdf(x_proposed)

    # Calculate acceptance ratio (symmetric proposal simplifies the ratio)
    if p_current == 0:
        alpha = 1.0
    else:
        alpha = min(1.0, p_proposed / p_current)

    # Accept or reject
    if random.random() < alpha:
        return x_proposed
    else:
        return x_current
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the acceptance calculation)*
```wat
(func $mh_acceptance_ratio (param $p_proposed f64) (param $p_current f64) (result f64)
  ;; alpha = min(1.0, p_proposed / p_current)

  f64.const 1.0

  local.get $p_proposed
  local.get $p_current
  f64.div

  call $math.min_f64
)
```

## 5. Codonic Expression
Based on the Virtual Layer heuristic bounds:
**Chain**: `dv · lo · mo` (27 bits)

**Explanation**:
MCMC logic heavily relies on conditional jumping. In the Codonic address space, this evaluates as `dv` (Division for the probability ratio), `lo` (Logical OR / Min operator binding the ratio to 1.0), and `mo` (Modulo / Thresholding applied against the pseudo-random draw to accept or reject). MCMC traversal acts as the primary algorithm when the Virtual Layer is tasked with discovering mathematically valid hardware layouts for unknown software.
