# Proportional-Integral-Derivative (PID) Controller

## 1. Mathematical Formula
A PID controller continuously calculates an error value $e(t)$ as the difference between a desired setpoint and a measured process variable, and applies a correction based on proportional, integral, and derivative terms.
$$u(t) = K_p e(t) + K_i \int_{0}^{t} e(\tau) d\tau + K_d \frac{de(t)}{dt}$$

In a discrete-time software system, this is evaluated iteratively:
$$u_k = K_p e_k + K_i \sum_{i=0}^k e_i \Delta t + K_d \frac{e_k - e_{k-1}}{\Delta t}$$

## 2. Notation
*   $u(t)$ or $u_k$: The control signal applied to the system.
*   $e(t)$ or $e_k$: The error (Setpoint - Measured Value).
*   $K_p$: Proportional gain (reacts to present error).
*   $K_i$: Integral gain (reacts to past accumulated error).
*   $K_d$: Derivative gain (predicts future error based on rate of change).
*   $\Delta t$: Time step duration.

## 3. Python Syntax Expression
```python
class PIDController:
    def __init__(self, kp: float, ki: float, kd: float, dt: float):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.dt = dt
        self.integral = 0.0
        self.prev_error = 0.0

    def step(self, setpoint: float, measured: float) -> float:
        error = setpoint - measured

        # Proportional
        p_term = self.kp * error

        # Integral
        self.integral += error * self.dt
        i_term = self.ki * self.integral

        # Derivative
        derivative = (error - self.prev_error) / self.dt
        d_term = self.kd * derivative

        self.prev_error = error
        return p_term + i_term + d_term
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the step function)*
```wat
(func $pid_step (param $error f64) (param $prev_error f64) (param $integral f64)
                (param $kp f64) (param $ki f64) (param $kd f64) (result f64)
  ;; P = kp * error
  ;; I = ki * (integral + error)
  ;; D = kd * (error - prev_error)

  ;; Compute D term
  local.get $error
  local.get $prev_error
  f64.sub
  local.get $kd
  f64.mul
  local.tee $d_term

  ;; Add P, I, D and leave on stack...
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `su · mu · ad · su` (36 bits)

**Explanation**:
The PID controller maps directly into four codon steps: `su` generates the error residual ($Setpoint - Measured$), `mu` applies the proportional scaling ($K_p$), `ad` serves as the loop accumulator for the integral term ($\int e(\tau)d\tau$), and the final `su` calculates the derivative difference ($e_k - e_{k-1}$). The gains $K_p, K_i, K_d$ are held in the navigation seed's state register.
