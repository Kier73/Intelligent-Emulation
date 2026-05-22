# Bayes' Theorem

## 1. Mathematical Formula
Bayes' theorem is a fundamental concept in probability theory and statistics. It describes the probability of an event, based on prior knowledge of conditions that might be related to the event. It provides a mathematical framework for updating beliefs based on new evidence.
$$P(A|B) = \frac{P(B|A)P(A)}{P(B)}$$

Where the marginal probability of $B$ (the evidence) can be expanded using the law of total probability:
$$P(B) = P(B|A)P(A) + P(B|\neg A)P(\neg A)$$

## 2. Notation
*   $P(A|B)$: The posterior probability (probability of hypothesis $A$ given evidence $B$).
*   $P(B|A)$: The likelihood (probability of evidence $B$ given that hypothesis $A$ is true).
*   $P(A)$: The prior probability (initial degree of belief in $A$).
*   $P(B)$: The marginal likelihood (total probability of observing evidence $B$).

## 3. Python Syntax Expression
```python
def bayesian_update(prior_A: float, likelihood_B_given_A: float, likelihood_B_given_not_A: float) -> float:
    \"\"\"
    Updates the probability of A given that B has occurred.
    \"\"\"
    # Calculate P(not A)
    prior_not_A = 1.0 - prior_A

    # Calculate P(B) using Law of Total Probability
    prob_B = (likelihood_B_given_A * prior_A) + (likelihood_B_given_not_A * prior_not_A)

    # Apply Bayes' Theorem
    if prob_B == 0:
        return 0.0 # Prevent division by zero

    posterior_A_given_B = (likelihood_B_given_A * prior_A) / prob_B
    return posterior_A_given_B
```

## 4. WebAssembly (WAT) Expression
```wat
(func $bayes_theorem (param $p_B_given_A f64) (param $p_A f64) (param $p_B f64) (result f64)
  ;; Computes: (P(B|A) * P(A)) / P(B)

  local.get $p_B_given_A
  local.get $p_A
  f64.mul

  local.get $p_B
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer statistical algorithms:
**Chain**: `mu · dv` (17 bits)

**Explanation**:
The Bayesian update collapses to `mu` (Multiply the likelihood by the prior) and `dv` (Divide by the evidence). In the Virtual OS scheduler (`kernel.py`), Bayes' Theorem acts as a branch predictor heuristic. It dynamically updates the probability that a specific software function will cause a page fault based on its prior execution history, constantly refining its hardware allocation strategy via this two-step `mu · dv` execution constraint.
