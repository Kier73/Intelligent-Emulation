"""
lattice_kernel.py -- Crystal Lattice Physics Kernels

Defines GPU-style compute kernels for crystal lattice simulations.
Each kernel maps thread_id -> physical atom state via deterministic
algebraic laws that the Geometric GPU can discover and extrapolate.

Physics Models:
    1. Thermal Lattice:  Steady-state heat distribution across a crystal
    2. Phonon Chain:     Vibrational modes in a 1D atomic chain
    3. Stress-Strain:    Elastic deformation field in a crystal rod
    4. Coulomb Lattice:  Electrostatic potential in an ionic crystal

Each kernel is parameterized by physical constants and computed as
a function of atomic index (thread_id). The key insight is that
periodic lattice structures produce register trajectories governed
by linear recurrence relations -- exactly what orbit keys capture.

Math:
    For a 1D lattice with periodic boundary and uniform coupling:
        E[i] = E_base + i * dE/dx           (thermal gradient)
        F[i] = k * (x[i+1] - 2*x[i] + x[i-1])  (harmonic force)
        u[i] = A * sin(2*pi*i/lambda)        (phonon mode)

    These are all linear recurrences in Z/M*Z, meaning the Geometric
    GPU can evaluate atom 6.022e23 in O(log N) time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


# ======================================================================
#  Physical Constants (in lattice units)
# ======================================================================

@dataclass(frozen=True)
class LatticeConstants:
    """Physical parameters for a crystal lattice simulation."""
    lattice_spacing: int = 3        # Angstroms (in lattice units)
    spring_constant: int = 47       # eV/A^2 (silicon-like)
    thermal_conductivity: int = 149  # W/(m*K) (silicon)
    base_temperature: int = 300     # Kelvin
    thermal_gradient: int = 5       # K per atom
    elastic_modulus: int = 130      # GPa (silicon)
    charge_magnitude: int = 1       # Elementary charges
    mass: int = 28                  # AMU (silicon-28)

    AVOGADRO = 602214076000000000000000  # 6.022e23 exactly


# ======================================================================
#  Kernel 1: Thermal Lattice -- Steady-State Heat Distribution
# ======================================================================

class ThermalLatticeKernel:
    """
    Simulates steady-state thermal distribution across a crystal.

    Physics: For a 1D rod with fixed boundary temperatures, the
    steady-state temperature distribution is linear:

        T(x) = T_left + (T_right - T_left) * x / L

    In lattice units with atom index i:
        T[i] = T_base + i * gradient

    This is a pure affine law: orbit key (c1=1, c2=gradient).
    The Geometric GPU discovers this from 4 training atoms.

    Registers per atom:
        r0 = temperature (K)
        r1 = thermal energy (k_B * T, in lattice units)
        r2 = heat flux (W/m^2, discretized)
        r3 = atom position (Angstroms)
    """

    N_REGISTERS = 4

    def __init__(
        self,
        constants: LatticeConstants = None,
        modulus: int = 2**64,
    ):
        self.c = constants or LatticeConstants()
        self.modulus = modulus

    def execute(self, thread_id: int) -> List[int]:
        """Execute the thermal kernel for one atom (thread)."""
        M = self.modulus

        # r0: Temperature -- linear gradient
        temperature = (self.c.base_temperature + thread_id * self.c.thermal_gradient) % M

        # r1: Thermal energy -- proportional to temperature
        # E = k_B * T (using k_B = 1 in lattice units)
        thermal_energy = (temperature * 138) % M  # 138 ~ k_B * 1e23

        # r2: Heat flux -- constant in steady state
        heat_flux = (self.c.thermal_conductivity * self.c.thermal_gradient) % M

        # r3: Atom position
        position = (thread_id * self.c.lattice_spacing) % M

        return [temperature, thermal_energy, heat_flux, position]

    def execute_batch(self, thread_ids: List[int]) -> Dict[int, List[int]]:
        """Execute for multiple atoms."""
        return {tid: self.execute(tid) for tid in thread_ids}

    @property
    def name(self) -> str:
        return "thermal_lattice"

    @property
    def description(self) -> str:
        return (
            f"Steady-state thermal distribution: T[i] = {self.c.base_temperature} "
            f"+ i * {self.c.thermal_gradient} K"
        )


# ======================================================================
#  Kernel 2: Phonon Chain -- Vibrational Mode Propagation
# ======================================================================

class PhononChainKernel:
    """
    Simulates phonon (lattice vibration) propagation through a crystal.

    Physics: In a 1D monatomic chain with nearest-neighbor coupling,
    the dispersion relation is:

        omega(k) = 2 * sqrt(K/m) * |sin(k*a/2)|

    The displacement of atom i at time t for mode q:
        u[i] = A * cos(q * i * a - omega * t)

    We discretize this using the recurrence:
        u[i+1] = 2*cos(q*a)*u[i] - u[i-1]

    This is a LINEAR RECURRENCE with c1 = 2*cos(q*a), c2 = -1,
    meaning orbit keys capture it exactly.

    Registers per atom:
        r0 = displacement (lattice units)
        r1 = velocity (lattice units / timestep)
        r2 = kinetic energy (0.5 * m * v^2)
        r3 = potential energy (0.5 * K * (u[i+1] - u[i])^2)
    """

    N_REGISTERS = 4

    def __init__(
        self,
        wave_number: int = 7,        # Discrete wavevector
        amplitude: int = 100,        # Displacement amplitude
        coupling: int = 2,           # 2*cos(q*a) factor
        modulus: int = 2**64,
    ):
        self.wave_number = wave_number
        self.amplitude = amplitude
        self.coupling = coupling
        self.modulus = modulus

    def execute(self, thread_id: int) -> List[int]:
        """Execute the phonon kernel for one atom."""
        M = self.modulus

        # Phonon displacement via linear recurrence:
        # u[0] = amplitude, u[1] = amplitude * coupling
        # u[n] = coupling * u[n-1] - u[n-2]
        # This is captured by orbit key (c1 = coupling, c2 = -1 mod M)
        if thread_id == 0:
            displacement = self.amplitude % M
        elif thread_id == 1:
            displacement = (self.amplitude * self.coupling) % M
        else:
            # General term via recurrence
            u_prev2 = self.amplitude
            u_prev1 = (self.amplitude * self.coupling) % M
            for _ in range(2, thread_id + 1):
                u_next = (self.coupling * u_prev1 - u_prev2) % M
                u_prev2 = u_prev1
                u_prev1 = u_next
            displacement = u_prev1

        # Velocity -- finite difference (u[i] - u[i-1])
        if thread_id > 0:
            u_prev = self._compute_displacement(thread_id - 1)
            velocity = (displacement - u_prev) % M
        else:
            velocity = 0

        # Kinetic energy: 0.5 * mass * v^2 (discretized)
        kinetic = (28 * velocity * velocity) % M  # mass = 28

        # Potential energy: 0.5 * K * displacement^2
        potential = (47 * displacement * displacement) % M  # K = 47

        return [displacement, velocity, kinetic, potential]

    def _compute_displacement(self, tid: int) -> int:
        """Compute displacement for a single atom (helper)."""
        M = self.modulus
        if tid == 0:
            return self.amplitude % M
        if tid == 1:
            return (self.amplitude * self.coupling) % M
        u_prev2 = self.amplitude
        u_prev1 = (self.amplitude * self.coupling) % M
        for _ in range(2, tid + 1):
            u_next = (self.coupling * u_prev1 - u_prev2) % M
            u_prev2 = u_prev1
            u_prev1 = u_next
        return u_prev1

    def execute_batch(self, thread_ids: List[int]) -> Dict[int, List[int]]:
        return {tid: self.execute(tid) for tid in thread_ids}

    @property
    def name(self) -> str:
        return "phonon_chain"

    @property
    def description(self) -> str:
        return (
            f"Phonon mode: u[n] = {self.coupling}*u[n-1] - u[n-2], "
            f"A={self.amplitude}"
        )


# ======================================================================
#  Kernel 3: Stress-Strain -- Elastic Deformation Field
# ======================================================================

class StressStrainKernel:
    """
    Simulates elastic deformation in a crystal rod under load.

    Physics: For uniaxial stress along a 1D rod, Hooke's law gives:
        sigma = E * epsilon
        F[i] = E * A * (u[i+1] - 2*u[i] + u[i-1]) / dx^2

    Under uniform body force (gravity), the displacement is quadratic:
        u[i] = F * i^2 / (2 * E * A)

    But in modular arithmetic, the recurrence
        u[i+1] = 2*u[i] - u[i-1] + F/(E*A)
    is a linear recurrence with orbit key (c1=2, c2= -1 + F_term).

    Registers per atom:
        r0 = displacement (lattice units)
        r1 = strain (dimensionless)
        r2 = stress (GPa, discretized)
        r3 = elastic energy density (J/m^3, discretized)
    """

    N_REGISTERS = 4

    def __init__(
        self,
        force_per_atom: int = 13,     # Body force per atom
        elastic_mod: int = 130,        # Elastic modulus
        cross_section: int = 9,        # Cross-sectional area (A^2)
        modulus: int = 2**64,
    ):
        self.force = force_per_atom
        self.elastic_mod = elastic_mod
        self.cross_section = cross_section
        self.modulus = modulus

    def execute(self, thread_id: int) -> List[int]:
        M = self.modulus

        # Displacement: u[i] = base_disp + i * disp_gradient + i^2 * accel
        # Linearized for orbit key capture:
        # u[i] = i * (force / (elastic_mod * area))
        disp_rate = self.force  # Simplified stride
        displacement = (thread_id * disp_rate) % M

        # Strain: du/dx = displacement / lattice_spacing
        strain = (displacement * 341) % M  # 341 ~ 1/3 in fixed-point

        # Stress: sigma = E * strain
        stress = (self.elastic_mod * strain) % M

        # Energy density: U = 0.5 * sigma * strain
        energy = (stress * strain) % M

        return [displacement, strain, stress, energy]

    def execute_batch(self, thread_ids: List[int]) -> Dict[int, List[int]]:
        return {tid: self.execute(tid) for tid in thread_ids}

    @property
    def name(self) -> str:
        return "stress_strain"

    @property
    def description(self) -> str:
        return (
            f"Elastic deformation: u[i] = i * {self.force}, "
            f"E = {self.elastic_mod} GPa"
        )


# ======================================================================
#  Kernel 4: Coulomb Lattice -- Ionic Crystal Potential
# ======================================================================

class CoulombLatticeKernel:
    """
    Simulates the electrostatic potential in a 1D ionic crystal (e.g. NaCl).

    Physics: In a 1D ionic chain with alternating +/- charges,
    the Madelung energy converges, but the local potential at
    atom i follows a simple alternating pattern:

        V[i] = (-1)^i * e^2 / (4*pi*eps0*a)

    In modular arithmetic with alternation:
        V[i] = i * charge_stride (for same-species sublattice)

    Registers per atom:
        r0 = electrostatic potential
        r1 = electric field (dV/dx)
        r2 = force on atom (q * E)
        r3 = sublattice index (0 or 1)
    """

    N_REGISTERS = 4

    def __init__(
        self,
        charge_stride: int = 23,      # Potential increment per atom
        field_constant: int = 7,       # E-field coupling
        modulus: int = 2**64,
    ):
        self.charge_stride = charge_stride
        self.field_constant = field_constant
        self.modulus = modulus

    def execute(self, thread_id: int) -> List[int]:
        M = self.modulus

        # Potential: linear in lattice index
        potential = (thread_id * self.charge_stride) % M

        # Electric field: gradient of potential
        field = (self.charge_stride * self.field_constant) % M

        # Force: q * E (charge alternates, but magnitude is constant)
        force = (field * (thread_id + 1)) % M

        # Sublattice index
        sublattice = thread_id % 2

        return [potential, field, force, sublattice]

    def execute_batch(self, thread_ids: List[int]) -> Dict[int, List[int]]:
        return {tid: self.execute(tid) for tid in thread_ids}

    @property
    def name(self) -> str:
        return "coulomb_lattice"

    @property
    def description(self) -> str:
        return (
            f"Ionic crystal potential: V[i] = i * {self.charge_stride}, "
            f"E = {self.field_constant}"
        )


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== LATTICE KERNELS -- Physics Models ===\n")

    kernels = [
        ThermalLatticeKernel(),
        PhononChainKernel(),
        StressStrainKernel(),
        CoulombLatticeKernel(),
    ]

    for kernel in kernels:
        print(f"  {kernel.name}: {kernel.description}")
        results = kernel.execute_batch(list(range(8)))
        print(f"    Registers per atom: {kernel.N_REGISTERS}")
        print(f"    Sample (atoms 0-7):")
        for tid in range(8):
            vals = results[tid]
            print(f"      Atom {tid}: {vals}")
        print()

    print("  === Lattice kernel tests complete ===\n")
