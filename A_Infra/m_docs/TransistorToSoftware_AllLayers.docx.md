

**FROM TRANSISTOR TO SOFTWARE**

Every Abstraction Layer, Mathematical Model &
Communication Mechanism — Including Emulation

*A complete technical reference: native hardware, firmware, software, and emulation layers*

**PART I — HARDWARE LAYERS**

Layers 0 through 10 describe the physical and microarchitectural machinery before any software executes. Each layer has a formal mathematical description of its core mechanism.

**Layer 0 — Quantum Physics / Semiconductor Material**

The most fundamental layer. Silicon is a Group IV semiconductor. Doping introduces controlled impurities, and charge transport is governed by drift and diffusion.

**Mathematical model:**

J\_n \= q·n·μ\_n·E \+ q·D\_n·(dn/dx)

J\_p \= q·p·μ\_p·E − q·D\_p·(dp/dx)

n\_i \= sqrt(N\_c · N\_v) · exp(−E\_g / 2kT)

**Communication mechanism:** free carrier drift and diffusion through doped silicon regions.

**Layer 1 — MOSFET Transistor (The Switch)**

A MOSFET is a voltage-controlled switch. A gate voltage above threshold creates a conducting channel between source and drain.

**Mathematical model:**

Off: I\_DS \= 0  when V\_GS \< V\_th

Linear: I\_DS \= K · \[(V\_GS − V\_th)·V\_DS − V\_DS²/2\]

Saturation: I\_DS \= (K/2) · (V\_GS − V\_th)² · (1 \+ λ·V\_DS)

V\_th \= V\_th0 \+ γ·(sqrt(|2Φ\_F \+ V\_BS|) − sqrt(|2Φ\_F|))

**Communication mechanism:** gate voltage → channel inversion → drain current.

**Layer 2 — CMOS Complementary Pairs & Logic Gates**

CMOS pairs PMOS pull-up and NMOS pull-down devices so static current stays near zero and power is mostly consumed during switching.

**Mathematical model:**

NAND: F \= ¬(A · B)

NOR:  F \= ¬(A \+ B)

¬(A · B) \= ¬A \+ ¬B

¬(A \+ B) \= ¬A · ¬B

P\_static \= I\_leak · V\_DD

P\_dyn \= α · C\_L · V\_DD² · f

**Layer 3 — Noise Margins & The Digital Abstraction**

Noise margins define guaranteed valid voltage ranges for logic HIGH and LOW. This is the boundary where analog voltages become reliable bits.

**Mathematical model:**

NM\_H \= V\_OH − V\_IH  ≥ 0

NM\_L \= V\_IL − V\_OL  ≥ 0

t\_p \= (t\_pHL \+ t\_pLH) / 2

**Communication mechanism:** threshold enforcement by output drive strength.

**Layer 4 — Clock Distribution & Phase-Locked Loops (PLL)**

Sequential logic is synchronized to a master clock. PLLs multiply a reference clock and a clock tree distributes low-skew timing across the chip.

**Mathematical model:**

f\_out \= f\_ref · (N / M)

T\_clk \> t\_c-q \+ t\_logic \+ t\_setup \+ t\_skew

t\_c-q \+ t\_logic \> t\_hold \+ t\_skew

T\_eff \= T\_clk − t\_jitter\_pp

**Communication mechanism:** rising clock edge broadcasts synchronously to flip-flops.

**Layer 5 — Combinational Circuits**

Stateless functional blocks such as adders, multiplexers, decoders, and comparators implement Boolean functions of current inputs.

**Mathematical model:**

S\_i \= A\_i ⊕ B\_i ⊕ C\_in\_i

C\_out\_i \= (A\_i · B\_i) \+ (C\_in\_i · (A\_i ⊕ B\_i))

G\_i \= A\_i · B\_i

P\_i \= A\_i ⊕ B\_i

C\_i+1 \= G\_i \+ P\_i · C\_i

**Layer 6 — Sequential Circuits & Registers (State)**

Feedback paths create memory. Flip-flops and registers allow the machine to store prior state and update it on clock boundaries.

**Mathematical model:**

Q(t+1) \= D(t)

Q\[N−1:0\](t+1) \= D\[N−1:0\](t)

Q(t+1) \= J·¬Q(t) \+ ¬K·Q(t)

Q \= ¬QB,  QB \= ¬Q

**Layer 7 — Microarchitecture**

The ISA contract is realized with an ALU, register file, control logic, caches, and a pipeline. Multiple microarchitectures can implement the same ISA.

**Mathematical model:**

Range \= \[−2^(N−1), 2^(N−1)−1\]

−A \= ¬A \+ 1

V \= C\_out\[N−1\] ⊕ C\_out\[N−2\]

value \= (−1)^s · 1.mantissa · 2^(exponent−1023)

**Layer 7a — Instruction Pipeline & Hazard Detection**

Modern CPUs overlap instructions across pipeline stages. Hazards and mispredictions add stalls, raising CPI above the ideal of 1\.

**Mathematical model:**

CPU Time \= Instruction\_Count · CPI · T\_clk

CPI\_actual \= 1 \+ stalls\_per\_instruction

CPI\_branch \= 1 \+ (1−p) · penalty

**Layer 7b — Out-of-Order Execution & Tomasulo's Algorithm**

Out-of-order processors decouple issue from execution, use reservation stations and a reorder buffer, and commit in program order.

**Mathematical model:**

RAT\[r\] \= p

p\_dst \= alloc(free\_list)

ROB.push({p\_dst, rd, state=pending})

ILP ≤ min(issue\_width, functional\_units, ROB\_depth, RS\_entries)

**Communication mechanism:** the Common Data Bus broadcasts result tags to reservation stations.

**Layer 7c — Branch Prediction & Speculative Execution**

The processor predicts branches and speculatively executes along the predicted path, squashing work on a miss.

**Mathematical model:**

Predict taken if state\[1\] \= 1

state \= min(state \+ 1, 11\) on taken

state \= max(state − 1, 00\) on not-taken

CPI\_eff \= CPI\_hit \+ (1 − accuracy) · branches\_per\_instr · T\_squash

**Layer 8 — ISA, Microcode & the Fetch-Decode-Execute Cycle**

The ISA is the contract visible to software. CISC designs may translate complex instructions into micro-operations.

**Mathematical model:**

x86-64 instruction length: 1–15 bytes

RISC-V uses fixed-width 32-bit encodings

Instructions\_per\_cycle ≤ fetch\_width / avg\_bytes\_per\_instr

**Communication mechanism:** opcode → decoder → microcode / μops → backend dispatch.

**Layer 9 — Memory Hierarchy (Cache & DRAM)**

Caches exploit locality to reduce average latency, while DRAM provides large capacity at much higher access cost.

**Mathematical model:**

AMAT \= HT\_L1 \+ MR\_L1·(HT\_L2 \+ MR\_L2·(HT\_L3 \+ MR\_L3·T\_DRAM))

S \= C / (E · B)

offset bits \= log2(B), index bits \= log2(S)

**Layer 10 — System Bus & Interconnect Protocols**

PCIe, DDR, and coherence protocols connect cores, memory, and peripherals using standardized signaling and transactions.

**Mathematical model:**

PCIe 5.0 x16 ≈ 63 GB/s usable each direction pair

BW \= bus\_width · data\_rate

MESI \= {Modified, Exclusive, Shared, Invalid}

**PART II — FIRMWARE & OPERATING SYSTEM LAYERS**

Layers 11 through 17 cover the software stack that initializes hardware, abstracts devices, and manages system resources.

**Layer 11 — Firmware: UEFI, BIOS & ACPI**

Firmware executes first after power-on. UEFI initializes memory, discovers hardware, and hands control to the bootloader using ACPI and runtime services.

* SEC initializes CPU and verifies firmware integrity
* PEI trains DRAM and discovers the platform
* DXE loads drivers and builds ACPI / SMBIOS tables
* BDS selects a boot device and launches the bootloader

**Mathematical model / key structures:**

RSDP → XSDT → {DSDT, SSDT, MADT, MCFG, FADT, ...}

SMM triggered by SMI\# → CPU saves state to SMRAM

**Layer 12 — Bootloader**

The bootloader locates the kernel image, sets up minimal paging, transfers boot parameters, exits firmware services, and jumps to the kernel entry point.

**Layer 13 — Kernel & Privilege Rings**

Hardware privilege levels separate kernel and userspace. Syscalls and interrupts transition between rings under strict CPU control.

**Mathematical model / key structures:**

IA32\_LSTAR MSR → kernel entry point

Arguments in Linux x86-64: RDI, RSI, RDX, R10, R8, R9

IDT provides 256 interrupt vectors

**Layer 14 — Virtual Memory & the MMU**

Each process uses virtual addresses translated by the MMU through multi-level page tables. TLBs cache hot translations.

**Mathematical model / key structures:**

\[PML4:9\]\[PDPT:9\]\[PD:9\]\[PT:9\]\[offset:12\]

PA \= (PFN \<\< 12\) | offset

T\_eff \= h·T\_TLB \+ (1−h)·(5·T\_mem)

**Layer 15 — Device Drivers & Hardware Abstraction Layer (HAL)**

Drivers translate generic OS I/O operations into device-specific register and DMA sequences. The HAL hides platform-specific details.

* Memory-mapped I/O (MMIO)
* Port I/O (PIO)
* DMA for direct device-memory transfers
* MSI/MSI-X for interrupt delivery

**Mathematical model / key structures:**

T\_DMA \= byte\_count / BW\_PCIe \+ latency\_overhead

T\_saved \= byte\_count / (CPU\_cycles\_per\_byte · f)

**Layer 16 — Syscall ABI & the Process Model**

Processes own virtual memory, file descriptors, and scheduling state. Context switches save architectural state and often disturb caches and TLBs.

**Mathematical model / key structures:**

t\_ctx \= t\_save\_regs \+ t\_TLB\_flush \+ t\_cache\_warm

vruntime \+= delta\_exec · (NICE\_0\_LOAD / weight)

**Layer 17 — Binary Format (ELF/PE), Linker & Dynamic Loader**

Object files, linkers, and dynamic loaders resolve symbols, map segments, and patch relocations into executable address spaces.

**Mathematical model / key structures:**

ELF64 magic \= 0x7F 45 4C 46

VA \= base \+ p\_vaddr

S \+ A  for relocation type R\_X86\_64\_64

**PART III — SOFTWARE LAYERS**

Layers 18 through 21 are the programmer-visible software stack.

**Layer 18 — Compiler Pipeline (Source → IR → Machine Code)**

A compiler transforms source code through tokens, ASTs, intermediate representations, and finally machine code while applying optimization passes.

**Representative model:**

LIVE\_out(B) \= ⋃ LIVE\_in(S)

LIVE\_in(B) \= USE(B) ∪ (LIVE\_out(B) − DEF(B))

k-colourable ⇔ fits in k registers

**Layer 19 — Assembly & Machine Code**

Assembly is a near-1:1 textual form of machine code. Assemblers perform opcode lookup, symbol resolution, and relocation emission.

**Layer 20 — High-Level Language Runtime (VM, JIT, GC)**

Managed runtimes add interpretation, JIT compilation, and garbage collection over native execution.

**Representative model:**

N\_break \= T\_compile / (T\_interpret − T\_native)

H \= H\_young ∪ H\_old

t\_GC ∝ H\_total · (1−α)

**Layer 21 — Application Layer**

Applications call libraries and operating system APIs while hiding the complexity of the full stack underneath.

**PART IV — EMULATION: EVERY LAYER DOUBLED**

Emulating a guest computer on a host requires its own stack of translation layers. Below are the major layers unique to emulation and virtualization.

**⚙  EMULATION: Guest Binary Fetch & Decode Loop**

**Emulation Layer E1 — Guest Fetch/Decode Loop**

The emulator reads guest code from memory, decodes instructions, and dispatches handlers in a software fetch-decode-execute loop.

**Representative model:**

T\_interp \= T\_host\_fetch \+ T\_decode\_switch \+ T\_handler

**⚙  EMULATION: Dynamic Binary Translation (DBT)**

**Emulation Layer E2 — Dynamic Binary Translation (QEMU TCG / Rosetta 2\)**

DBT translates guest basic blocks into host machine code and caches the translated blocks for reuse.

**Representative model:**

T\_DBT \= (T\_translate / N\_reuse) \+ T\_execute\_host

Typical speedup over pure interpretation: 5–20×

**⚙  EMULATION: Guest Register File Mapping**

**Emulation Layer E3 — Guest Register File to Host Memory/Registers**

Guest architectural registers live in a CPUState structure, with hot values sometimes pinned to host registers.

**Representative model:**

host\_reg \= \*(guest\_cpu\_state \+ offsetof(CPUState, guest\_rax))

**⚙  EMULATION: Guest MMU (Software TLB)**

**Emulation Layer E4 — Guest Virtual → Guest Physical (Soft-MMU)**

Guest memory accesses pass through a software TLB and may require walks of guest page tables stored inside emulated RAM.

**Representative model:**

index \= (guest\_vaddr \>\> PAGE\_BITS) & (STLB\_SIZE − 1\)

TLB miss cost ≈ 4 page-table reads

**⚙  EMULATION: Guest Physical → Host Virtual**

**Emulation Layer E5 — Guest Physical Address → Host Virtual Address**

After translation to guest physical memory, the emulator maps the address into its own host process address space.

**Representative model:**

host\_vaddr \= guest\_ram\_base \+ guest\_paddr

**⚙  EMULATION: Hardware-Assisted Virtualization**

**Emulation Layer E6 — Hardware-Assisted Virtualization (Intel VT-x / AMD-V)**

Virtualization extensions allow guest code to run directly on the CPU in non-root mode and trap only on privileged operations.

**Representative model:**

VMLAUNCH / VMRESUME

VM exit overhead: \~1000–5000 cycles

**⚙  EMULATION: Extended Page Tables (EPT / NPT)**

**Emulation Layer E7 — Nested Paging: EPT (Intel) / NPT (AMD)**

Nested paging performs guest-virtual to guest-physical to host-physical translation in hardware, greatly reducing exits.

**Representative model:**

GVA → GPA → HPA

Worst-case EPT walk cost can reach 21 memory accesses

**⚙  EMULATION: Emulated Devices & I/O Virtualisation**

**Emulation Layer E8 — Emulated Devices, Virtio & I/O Virtualization**

Guest driver requests are translated into host-side device models, syscalls, or shared virtqueues.

**Representative model:**

Virtio reduces exits by using shared rings

VFIO can deliver near-native throughput

**⚙  EMULATION: Self-Modifying Code Detection**

**Emulation Layer E9 — Self-Modifying Code Detection & TB Invalidation**

Translated blocks must be invalidated when the guest writes into code pages that have already been translated.

**Representative model:**

Write-protect translated pages → fault on write → invalidate TBs

**⚙  EMULATION: CPUID Feature Masking & Guest CPU Model**

**Emulation Layer E10 — CPUID Masking & Guest CPU Identity**

The emulator advertises only the subset of CPU features that the host and translator can safely support.

**Representative model:**

advertised\_features \= host\_features ∩ emulator\_supported\_features ∩ migration\_compatible\_features

**SUMMARY — ALL LAYERS AT A GLANCE**

The table below condenses the core abstraction and primary communication mechanism for the native and emulation stacks.

| Layer | Name | Core Math / Model | Communication |
| :---- | :---- | :---- | :---- |
| 0 | Quantum Physics | Drift-diffusion | Carrier drift/diffusion in silicon |
| 1 | MOSFET | Shichman-Hodges current model | Gate voltage → channel current |
| 2 | CMOS & Logic Gates | Boolean algebra; De Morgan | Complementary pull-up / pull-down |
| 3 | Noise Margins | NM\_H, NM\_L | Voltage threshold enforcement |
| 4 | Clock / PLL | Timing inequalities | Clock-tree broadcast |
| 5 | Combinational Circuits | Adder / CLA equations | Pure Boolean functions |
| 6 | Sequential Circuits | Q(t+1)=D(t) | Clocked state transitions |
| 7 | Microarchitecture | Two’s complement; IEEE 754 | Datapath, ALU, register file |
| 7a | Pipeline | CPI and hazard penalties | Forwarding / stall control |
| 7b | OoO / Tomasulo | RAT, ROB, CDB | Tag broadcast and wakeup |
| 7c | Branch Prediction | 2-bit predictor; CPI\_eff | Speculative fetch |
| 8 | ISA & Microcode | Instruction encoding | Decode → μops |
| 9 | Memory Hierarchy | AMAT | Cache lines and DRAM |
| 10 | Bus & Interconnects | Bandwidth; MESI | PCIe / DDR / coherence |
| 11 | UEFI / BIOS | ACPI tables | Firmware services |
| 12 | Bootloader | Boot protocol | Kernel handoff |
| 13 | Kernel & Privilege | SYSCALL / IDT / CPL | Trap gates and MSRs |
| 14 | Virtual Memory | Page-table walk / TLB | MMU translation |
| 15 | Drivers / HAL | DMA throughput | MMIO, PIO, DMA, MSI-X |
| 16 | Syscall ABI | Context-switch cost | Syscall instruction |
| 17 | ELF / Linker | ASLR; relocations | ld.so; mmap |
| 18 | Compiler | Data-flow analysis | IR and object files |
| 19 | Assembly | Mnemonic ↔ opcode | Sectioned object files |
| 20 | Runtime / JIT / GC | JIT break-even | Bytecode and code cache |
| 21 | Application | Calling convention | Function calls and APIs |
| E1 | Guest Fetch Loop | Interpretation cost | CPUState main loop |
| E2 | DBT | Amortized translation cost | Translation block cache |
| E3 | Register Mapping | Load/store offsets | Pinned registers |
| E4 | Soft-MMU | Software TLB | Guest PT walk |
| E5 | Guest PA → Host VA | Base \+ offset | Pointer arithmetic |
| E6 | VT-x / AMD-V | VMCS; VM entry/exit | VM exits |
| E7 | EPT / NPT | Nested paging | EPT hardware walk |
| E8 | Device Emulation | Virtio / VFIO | Virtual device models |
| E9 | SMC Detection | TB invalidation | Fault-based detection |
| E10 | CPUID Masking | Feature intersection | Intercepted CPUID |

**Full Emulation Translation Chain**

A condensed end-to-end path from guest source code to host hardware:

GUEST SOURCE CODE

  ↓ guest compiler / assembler / linker

GUEST MACHINE CODE

  ↓ E1 fetch/decode loop

  ↓ E2 guest ISA → host ISA translation

HOST MACHINE CODE (translation cache)

  ↓ E3 guest register mapping

  ↓ E4 guest soft-MMU walk

  ↓ E5 guest PA → host VA

  ↓ Layer 14 host MMU

PHYSICAL RAM

  ↓ Layers 7–10 host pipeline, caches, and buses

  ↓ Layer 1 transistor switching

TRANSISTORS / ELECTRONS

With VT-x / AMD-V \+ EPT, much of E1–E5 collapses for non-privileged execution paths.
