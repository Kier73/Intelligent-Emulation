**VIRTUAL LAYER**

*Complete Codonic Encoding Reference*

Primitive Library · Predictive Algorithms · Isomorphisms · Registry

*Vanderburgh, K. (2026)   ·  Registry — 152 codons*

# **0 — Registry: Encoding Scheme**

h a two-field id scheme: a 4-bit group prefix identifies the functional category, and a compact sequential local id identifies the codon within the group. Total bit-width is 8–9 bits per codon.

chains: arithmetic, bitwise, and control codons \- 9 bits. Boolean, memory, float, linalg, quaternion, and crypto codons \- 8 bits. Algorithm chains remain well within a 64-bit field. Largest chain tested: GARCH(1,1) at 54 bits.

**Group prefix table:**

| Group Prefix (4b) | Group Name | Codons | Local Bits | Total Bits | Hex Range |
| ----- | ----- | ----- | ----- | ----- | ----- |
| **0000** | **Arithmetic** | ad su mu dv mo pw sq sr ab ng rc fl cl rn tr gd lm mn mx sg cm di fc pm fi fb lp sm | 5 | 9 | 0x001 – 0x01C |
| **0001** | **Bitwise** | xa an or nt nd nr xn sl sh sa rl rr pc lz tz ms bt bs bc bf by bp bx bi bg | 5 | 9 | 0x020 – 0x038 |
| **0010** | **Boolean** | eq ne lt le gt ge ln lo2 lx ln2 if2 al ay nn | 4 | 8 | 0x040 – 0x04D |
| **0011** | **Control** | jp jz jn jl jg lo wh do ca rt tc rx yx hl nop sw co ex2 eh | 5 | 9 | 0x060 – 0x072 |
| **0100** | **Memory** | ld st mv sw2 pu po pk al2 fr mc mz fe3 | 4 | 8 | 0x080 – 0x08B |
| **0101** | **Float** | fa fs fm fd fma fms fq fn2 | 4 | 8 | 0x090 – 0x097 |
| **0110** | **Higher-Order** | mp fd2 fu2 fi3 co2 pp cu fx | 4 | 8 | 0x0A0 – 0x0A7 |
| **0111** | **Meta** | to2 so2 vf cn cs ck | 4 | 8 | 0x0B0 – 0x0B5 |
| **1000** | **Linear Algebra** | dp2 mm3 mt3 mi2 dt ev2 sv2 tr4 ff2 if2b cv2 wh2 | 4 | 8 | 0x0C0 – 0x0CB |
| **1001** | **Quaternion** | qn2 qu2 qc2 qi2 qm2 qa2 qs2 qr2 qe2 ql2 qv2 qnm | 4 | 8 | 0x0D0 – 0x0DB |
| **1010** | **Crypto** | h2 h5 fe2 f4 rs cr xo ae2 | 4 | 8 | 0x0E0 – 0x0E7 |

All self-inverse pairs (xa·xa, nt·nt, mt3·mt3, qc2·qc2, by·by, rc·rc, ng·ng, sw2·sw2) cancel to the empty chain regardless of id values, because reduction operates on symbol identity, not bit encoding.

# **1 — 256-Bit Seed Layout**

The 256-bit seed is the complete machine state for one encoded algorithm invocation. The codon chain occupies the high 64 bits. The Feistel network decodes this field to identify the primitive sequence. The run-counter field (bits 127–96) is the timestamp: it encodes how many times the function executes, or the depth/order of the computation. Advancing the run-counter is a coordinate change, not a loop — depth D=10⁶ costs the same to navigate as D=1.

Column integrity is verified by XOR-ing bytes \[255…8\] and comparing to the checksum byte \[7…0\]. A mismatch indicates corruption of the chain field. All other fields provide navigation context in the SHA-256 address space and quaternion orientation layer.

| Bit Range | Size | Field Name | Description |
| ----- | ----- | ----- | ----- |
| **\[255…192\]** | 64 bits | **Algorithm Codon Chain** | Packed codon symbols for the primitive sequence. Each codon occupies its declared bit-width (v2: 8–9 bits). Chain is read MSB-first. Maximum chain depth depends on codon widths: a chain of seven 9-bit codons uses 63 bits. |
| **\[191…128\]** | 64 bits | **Input / State Register** | XOR-combined navigation input. Computed as σ(f) ⊕ x ⊕ G ⊕ t before Feistel. Encodes which cell of the infinite grid this seed addresses. |
| **\[127…96\]** | 32 bits | **Run Counter / Timestamp** | Unsigned integer. Feistel decode reads this as the number of times the encoded function executes, or as a depth / order parameter. Depth D costs O(k) regardless of value — it is a coordinate, not a loop count. |
| **\[95…64\]** | 32 bits | **Nonce / Salt** | Random or deterministic nonce for domain separation. Prevents same-seed collisions across independent invocation contexts. |
| **\[63…32\]** | 32 bits | **Quaternion k-component** | Temporal axis of quaternion address q(f). Tracks rotation in function space over time. Encodes t on S³. |
| **\[31…16\]** | 16 bits | **Protocol Version** | Version tag. Currently 0x0200. Reserved for protocol negotiation. |
| **\[15…8\]** | 8 bits | **Flags** | Extended flags byte. Currently zero. Reserved for future use. |
| **\[7…0\]** | 8 bits | **Checksum** | XOR of bytes \[255…8\]. Validates column integrity. A mismatch indicates chain corruption. |

# **2 — Arithmetic Primitives**

Arithmetic primitives form the computational spine of every codon chain. All arithmetic is modular in ℤ\_p. The ground state for any arithmetic operation is its identity element: 0 for addition, 1 for multiplication. These ground states are free to compute and universally verifiable — they anchor the column dimension for every arithmetic-based algorithm.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **ad** | Addition | Arithmetic | binary | 9 | 0x001 | 0 | −x | a \+ b mod p; commutative, associative |
| **su** | Subtraction | Arithmetic | binary | 9 | 0x002 | 0 | \+x | a − b mod p; non-commutative |
| **mu** | Multiplication | Arithmetic | binary | 9 | 0x003 | 1 | x⁻¹ | a × b mod p; commutative, associative |
| **dv** | Division | Arithmetic | binary | 9 | 0x004 | 1 | ×x | a × b⁻¹ mod p; b ≠ 0 |
| **mo** | Modulo | Arithmetic | binary | 9 | 0x005 | — | — | a mod m; m is axis param |
| **pw** | Power / Exponent | Arithmetic | binary | 9 | 0x006 | 1 | log | aᵇ mod p; Fermat shortcut available |
| **sq** | Square | Arithmetic | unary | 9 | 0x007 | — | √ | a²; shorthand for pw(a,2) |
| **sr** | Square Root | Arithmetic | unary | 9 | 0x008 | — | ² | √a mod p; Tonelli-Shanks |
| **ab** | Absolute Value | Arithmetic | unary | 9 | 0x009 | — | ± | |a|; sign strip |
| **ng** | Negation | Arithmetic | unary | 9 | 0x00A | — | ng | −a mod p; additive inverse; self-inverse |
| **rc** | Reciprocal | Arithmetic | unary | 9 | 0x00B | — | rc | a⁻¹ mod p; multiplicative inverse; self-inverse |
| **fl** | Floor | Arithmetic | unary | 9 | 0x00C | — | cl | ⌊a⌋; truncate toward −∞ |
| **cl** | Ceiling | Arithmetic | unary | 9 | 0x00D | — | fl | ⌈a⌉; truncate toward \+∞ |
| **rn** | Round | Arithmetic | unary | 9 | 0x00E | — | — | nearest integer; banker's rounding |
| **tr** | Truncate | Arithmetic | unary | 9 | 0x00F | — | — | truncate toward zero |
| **gd** | GCD | Arithmetic | binary | 9 | 0x010 | — | — | gcd(a,b); Euclidean algorithm |
| **lm** | LCM | Arithmetic | binary | 9 | 0x011 | — | — | lcm(a,b) \= ab/gcd(a,b) |
| **mn** | Min | Arithmetic | binary | 9 | 0x012 | \+∞ | — | min(a,b) |
| **mx** | Max | Arithmetic | binary | 9 | 0x013 | −∞ | — | max(a,b) |
| **sg** | Sign | Arithmetic | unary | 9 | 0x014 | — | — | sgn(a) → {−1, 0, 1} |
| **cm** | Compare | Arithmetic | binary | 9 | 0x015 | — | — | sgn(a−b) → {−1, 0, 1} |
| **di** | Divide-Integer | Arithmetic | binary | 9 | 0x016 | — | — | ⌊a/b⌋; floor division |
| **fc** | Factorial | Arithmetic | unary | 9 | 0x017 | — | — | a\!; Stirling for large values |
| **pm** | Permutation | Arithmetic | binary | 9 | 0x018 | — | — | P(n,r) \= n\!/(n−r)\! |
| **fi** | Fibonacci | Arithmetic | unary | 9 | 0x019 | — | — | Fₙ; matrix exponentiation O(log n) |
| **fb** | Fibonacci Big | Arithmetic | unary | 9 | 0x01A | — | — | Fₙ extended; arbitrary precision |
| **lp** | Linear Program | Arithmetic | variadic | 9 | 0x01B | — | — | Simplex method; LP in ℤ |
| **sm** | Sum | Arithmetic | variadic | 9 | 0x01C | 0 | — | Σ accumulation; running sum |

# **3 — Bitwise Primitives**

Bitwise primitives are the low-level structure of state mixing and hash computation. **xa (XOR)** is the single most critical bitwise primitive: it appears in every Feistel round, every navigation seed composition (s \= σ(f) ⊕ G ⊕ x ⊕ t), every hash mixing step, and the Walsh-Hadamard transform. xa encodes to 0x020 (9 bits), collision-free.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **xa** | XOR | Bitwise | binary | 9 | 0x020 | 0 | xa | a ⊕ b; self-inverse; commutative. Key Feistel step. |
| **an** | AND | Bitwise | binary | 9 | 0x021 | 1 | — | a & b; bitwise conjunction |
| **or** | OR | Bitwise | binary | 9 | 0x022 | 0 | — | a | b; bitwise disjunction |
| **nt** | NOT | Bitwise | unary | 9 | 0x023 | — | nt | \~a; one's complement; self-inverse |
| **nd** | NAND | Bitwise | binary | 9 | 0x024 | — | — | \~(a & b) |
| **nr** | NOR | Bitwise | binary | 9 | 0x025 | — | — | \~(a | b) |
| **xn** | XNOR | Bitwise | binary | 9 | 0x026 | — | — | \~(a ⊕ b); 1 where bits equal |
| **sl** | Shift Left | Bitwise | binary | 9 | 0x027 | — | sr | a \<\< n; multiply by 2ⁿ. Universal history register advance. |
| **sh** | Shift Right | Bitwise | binary | 9 | 0x028 | — | sl | a \>\> n; divide by 2ⁿ; logical |
| **sa** | Arithmetic Shift Right | Bitwise | binary | 9 | 0x029 | — | — | a \>\>\> n; sign-extending |
| **rl** | Rotate Left | Bitwise | binary | 9 | 0x02A | — | rr | circular left rotate; rl·rr \= id |
| **rr** | Rotate Right | Bitwise | binary | 9 | 0x02B | — | rl | circular right rotate |
| **pc** | Popcount | Bitwise | unary | 9 | 0x02C | — | — | count set bits; Hamming weight |
| **lz** | Leading Zeros | Bitwise | unary | 9 | 0x02D | — | — | count leading zeros; CLZ |
| **tz** | Trailing Zeros | Bitwise | unary | 9 | 0x02E | — | — | count trailing zeros; CTZ |
| **ms** | Most Significant Bit | Bitwise | unary | 9 | 0x02F | — | — | position of MSB; ⌊log₂ a⌋ |
| **bt** | Bit Test | Bitwise | binary | 9 | 0x030 | — | — | (a \>\> n) & 1; test bit n |
| **bs** | Bit Set | Bitwise | binary | 9 | 0x031 | — | bc | a | (1 \<\< n); set bit n |
| **bc** | Bit Clear | Bitwise | binary | 9 | 0x032 | — | bs | a & \~(1 \<\< n); clear bit n |
| **bf** | Bit Flip | Bitwise | binary | 9 | 0x033 | — | bf | a ⊕ (1 \<\< n); self-inverse flip |
| **by** | Byte Swap | Bitwise | unary | 9 | 0x034 | — | by | reverse byte order; self-inverse; endian swap |
| **bp** | Bit Permute | Bitwise | binary | 9 | 0x035 | — | — | permute bits by index vector |
| **bx** | Bit Extract | Bitwise | ternary | 9 | 0x036 | — | — | extract bits \[hi:lo\] |
| **bi** | Bit Insert | Bitwise | ternary | 9 | 0x037 | — | — | insert bits at \[hi:lo\] |
| **bg** | Byte Gather | Bitwise | binary | 9 | 0x038 | — | — | gather non-contiguous bytes; PSHUFB analog |

# **4 — Boolean and Comparison Primitives**

Boolean primitives produce 1-bit results used in conditional chains (if2), filter operations (fi3), and branch predictor state machines. All comparisons are defined over the same modular arithmetic space as the arithmetic primitives.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **eq** | Equal | Boolean | binary | 8 | 0x040 | — | — | a \== b → {0,1} |
| **ne** | Not Equal | Boolean | binary | 8 | 0x041 | — | — | a ≠ b → {0,1} |
| **lt** | Less Than | Boolean | binary | 8 | 0x042 | — | gt | a \< b → {0,1} |
| **le** | Less or Equal | Boolean | binary | 8 | 0x043 | — | ge | a ≤ b → {0,1} |
| **gt** | Greater Than | Boolean | binary | 8 | 0x044 | — | lt | a \> b → {0,1} |
| **ge** | Greater or Equal | Boolean | binary | 8 | 0x045 | — | le | a ≥ b → {0,1} |
| **ln** | Logical AND | Boolean | binary | 8 | 0x046 | 1 | — | a ∧ b; short-circuit |
| **lo2** | Logical OR | Boolean | binary | 8 | 0x047 | 0 | — | a ∨ b; short-circuit |
| **lx** | Logical XOR | Boolean | binary | 8 | 0x048 | 0 | lx | a ⊕ b on booleans; self-inverse |
| **ln2** | Logical NOT | Boolean | unary | 8 | 0x049 | — | ln2 | ¬a; boolean inversion; self-inverse |
| **if2** | Conditional | Boolean | ternary | 8 | 0x04A | — | — | c ? a : b; branch-free via mask |
| **al** | All | Boolean | variadic | 8 | 0x04B | 1 | — | ∀i: aᵢ \= 1; reduction AND |
| **ay** | Any | Boolean | variadic | 8 | 0x04C | 0 | — | ∃i: aᵢ \= 1; reduction OR |
| **nn** | None | Boolean | variadic | 8 | 0x04D | 1 | — | ∀i: aᵢ \= 0; reduction NOR |

# **5 — Control Flow Primitives**

Control flow primitives encode the structural topology of a computation. **lo (loop)** is the primary time-step iterator: it repeats the chain body, with the run-counter encoding the number of iterations. **yx (Y-combinator)** encodes recursive computations, with depth encoded as the run-counter timestamp. In all cases, the navigation cost is O(k) regardless of the loop count or recursion depth — the counter is a coordinate, not a loop.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **jp** | Jump | Control | unary | 9 | 0x060 | — | — | unconditional branch to address |
| **jz** | Jump If Zero | Control | binary | 9 | 0x061 | — | — | branch if a \== 0 |
| **jn** | Jump If Nonzero | Control | binary | 9 | 0x062 | — | — | branch if a ≠ 0 |
| **jl** | Jump If Less | Control | ternary | 9 | 0x063 | — | — | branch if a \< b |
| **jg** | Jump If Greater | Control | ternary | 9 | 0x064 | — | — | branch if a \> b |
| **lo** | Loop | Control | binary | 9 | 0x065 | — | — | loop n times; run-counter sets n |
| **wh** | While | Control | binary | 9 | 0x066 | — | — | while condition; run-counter \= max iterations |
| **do** | Do-While | Control | binary | 9 | 0x067 | — | — | do-while; executes at least once |
| **ca** | Call | Control | unary | 9 | 0x068 | — | rt | call subroutine; push return address |
| **rt** | Return | Control | unary | 9 | 0x069 | — | ca | return from call; pop return address |
| **tc** | Tail Call | Control | unary | 9 | 0x06A | — | — | tail-call optimization; no stack growth |
| **rx** | Return Value | Control | unary | 9 | 0x06B | — | — | return with value |
| **yx** | Y-Combinator | Control | unary | 9 | 0x06C | — | — | fixed-point combinator; recursive depth \= run-counter |
| **hl** | Halt | Control | nullary | 9 | 0x06D | — | — | terminate execution |
| **nop** | No-Op | Control | nullary | 9 | 0x06E | — | — | no operation; identity element of chains |
| **sw** | Switch | Control | binary | 9 | 0x06F | — | — | multi-way branch on value |
| **co** | Coroutine | Control | binary | 9 | 0x070 | — | — | cooperative multitasking; yield/resume |
| **ex2** | Exception | Control | unary | 9 | 0x071 | — | — | raise exception signal |
| **eh** | Exception Handle | Control | binary | 9 | 0x072 | — | — | catch and handle exception |

# **6 — Memory Primitives**

Memory primitives encode load/store operations and are the interface between the codon chain and the generative address space. **fe3 (fetch-execute)** is the core primitive: it performs a generative fetch from the virtual layer address space and then executes the result. This is the primitive that makes the address space self-referential.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **ld** | Load | Memory | unary | 8 | 0x080 | — | st | load value from address |
| **st** | Store | Memory | binary | 8 | 0x081 | — | ld | store value to address |
| **mv** | Move | Memory | binary | 8 | 0x082 | — | — | copy from src to dst address |
| **sw2** | Swap | Memory | binary | 8 | 0x083 | — | sw2 | exchange two values; self-inverse |
| **pu** | Push | Memory | unary | 8 | 0x084 | — | po | push to stack; decrement SP |
| **po** | Pop | Memory | nullary | 8 | 0x085 | — | pu | pop from stack; increment SP |
| **pk** | Peek | Memory | nullary | 8 | 0x086 | — | — | read top of stack without pop |
| **al2** | Allocate | Memory | unary | 8 | 0x087 | — | fr | allocate n bytes; returns address |
| **fr** | Free | Memory | unary | 8 | 0x088 | — | al2 | free allocated block |
| **mc** | Memory Copy | Memory | ternary | 8 | 0x089 | — | — | bulk copy src→dst, n bytes |
| **mz** | Memory Zero | Memory | binary | 8 | 0x08A | — | — | zero n bytes at address |
| **fe3** | Fetch-Execute | Memory | binary | 8 | 0x08B | — | — | generative fetch then execute; virtual layer core |

# **7 — Float Primitives**

Float primitives encode IEEE-754 operations. **fma (fused multiply-add)** is the single most important float primitive: it is the core gate computation for LSTM, GRU, and all transformer attention variants. A 4-gate LSTM encodes as fma·fma·fma·fma (32 bits total). The absence of intermediate rounding in fma makes it the correct primitive for neural weight application chains.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **fa** | Float Add | Float | binary | 8 | 0x090 | 0.0 | — | IEEE-754 addition |
| **fs** | Float Sub | Float | binary | 8 | 0x091 | 0.0 | — | IEEE-754 subtraction |
| **fm** | Float Mul | Float | binary | 8 | 0x092 | 1.0 | — | IEEE-754 multiplication |
| **fd** | Float Div | Float | binary | 8 | 0x093 | 1.0 | — | IEEE-754 division; b ≠ 0 |
| **fma** | Fused Mul-Add | Float | ternary | 8 | 0x094 | — | — | a·b \+ c; no intermediate rounding; core gate computation for LSTM/GRU |
| **fms** | Fused Mul-Sub | Float | ternary | 8 | 0x095 | — | — | a·b − c; no intermediate rounding |
| **fq** | Float Sqrt | Float | unary | 8 | 0x096 | — | — | √a; IEEE-754; Newton-Raphson |
| **fn2** | Float Neg | Float | unary | 8 | 0x097 | — | fn2 | −a; sign bit flip; self-inverse |

# **8 — Higher-Order Primitives**

Higher-order primitives encode structural operations on functions rather than on values. **co2 (compose)** is the primitive that makes pipeline construction explicit in the chain. **pp (partial apply)** reduces arity by one, encoding curried computations. **fx (fix)** and **yx (Y-combinator)** encode recursion, with depth as the run-counter timestamp.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **mp** | Map | Higher-Order | binary | 8 | 0x0A0 | — | — | apply f to each element; run-counter \= sequence length |
| **fd2** | Fold Left | Higher-Order | ternary | 8 | 0x0A1 | — | — | left fold/reduce; foldl f z xs |
| **fu2** | Fold Right | Higher-Order | ternary | 8 | 0x0A2 | — | — | right fold; foldr f z xs |
| **fi3** | Filter | Higher-Order | binary | 8 | 0x0A3 | — | — | keep elements where predicate holds |
| **co2** | Compose | Higher-Order | binary | 8 | 0x0A4 | nop | — | f∘g; function composition; pipeline construction |
| **pp** | Partial Apply | Higher-Order | binary | 8 | 0x0A5 | — | — | curry first argument; reduces arity by 1 |
| **cu** | Curry | Higher-Order | unary | 8 | 0x0A6 | — | — | convert f(a,b) to f(a)(b) |
| **fx** | Fix / Recurse | Higher-Order | unary | 8 | 0x0A7 | — | — | fixed-point; recursive calls encoded as run-counter depth |

# **9 — Meta Primitives**

Meta primitives operate on the chain itself rather than on values. **cn (chain normalize)** applies reduction rules and produces the canonical chain before hashing. This is mandatory for semantic addressability: two chains that are semantically equivalent (e.g., by self-inverse cancellation) must be normalized before hashing to land at the same address. **ck (chain check)** verifies the integrity checksum — ck encodes to 0x0B5.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **to2** | Type Of | Meta | unary | 8 | 0x0B0 | — | — | returns type tag of value |
| **so2** | Size Of | Meta | unary | 8 | 0x0B1 | — | — | returns size in bits of type |
| **vf** | Verify | Meta | binary | 8 | 0x0B2 | — | — | assert condition; halt on failure |
| **cn** | Chain Normalize | Meta | unary | 8 | 0x0B3 | — | — | apply reduction rules; canonicalize codon chain before hashing |
| **cs** | Chain Serialize | Meta | unary | 8 | 0x0B4 | — | — | serialize chain to bit string |
| **ck** | Chain Check | Meta | unary | 8 | 0x0B5 | — | — | verify chain checksum against seed byte \[7…0\]; detects corruption |

# **10 — Linear Algebra Primitives**

Linear algebra primitives encode the matrix and transform operations at the heart of all predictive algorithms. **mm3 (matrix multiply)** is the state transition primitive, appearing in Kalman filter, LSTM, transformer attention, and all state space models. **ff2 (FFT/NTT)** is the spectral transform primitive, enabling exact convolution in ℤ\_p and patch tokenisation in transformer chains. **rs** and **cr** are the RNS/CRT pair — the decomposition and reconstruction step that underlies all navigation operations.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **dp2** | Dot Product | Linear Algebra | binary | 8 | 0x0C0 | — | — | wᵀ·x; inner product; projection |
| **mm3** | Matrix Multiply | Linear Algebra | binary | 8 | 0x0C1 | I | mi2 | F·x; state transition; O(n³) or Strassen |
| **mt3** | Matrix Transpose | Linear Algebra | unary | 8 | 0x0C2 | — | mt3 | Aᵀ; self-inverse on symmetric matrices |
| **mi2** | Matrix Inverse | Linear Algebra | unary | 8 | 0x0C3 | — | mm3 | A⁻¹; Gauss-Jordan; O(n³) |
| **dt** | Determinant | Linear Algebra | unary | 8 | 0x0C4 | — | — | det(A); LU decomposition |
| **ev2** | Eigenvalues | Linear Algebra | unary | 8 | 0x0C5 | — | — | Av \= λv; QR algorithm or power iteration |
| **sv2** | SVD | Linear Algebra | unary | 8 | 0x0C6 | — | — | A \= UΣVᵀ; O(mn²) for m≥n |
| **tr4** | Trace | Linear Algebra | unary | 8 | 0x0C7 | — | — | Σᵢ aᵢᵢ; sum of diagonal |
| **ff2** | FFT / NTT | Linear Algebra | unary | 8 | 0x0C8 | — | if2b | Cooley-Tukey radix-2; ℤ\_p for NTT; O(N log N) |
| **if2b** | Inverse FFT / INTT | Linear Algebra | unary | 8 | 0x0C9 | — | ff2 | Inverse NTT; multiply by N⁻¹; exact in ℤ\_p |
| **cv2** | Convolution | Linear Algebra | binary | 8 | 0x0CA | — | — | f★g; via NTT in ℤ\_p; exact finite field |
| **wh2** | Walsh-Hadamard | Linear Algebra | unary | 8 | 0x0CB | — | wh2 | WHT; ±1 butterfly; no multiply; self-inverse |

# **11 — Quaternion Primitives**

Quaternion primitives encode operations on S³, the 3-sphere of unit quaternions. The algorithm coordinate q(f) \= w \+ σ(f)·i \+ G(s,a)·j \+ t·k encodes the algorithm identity (σ), generative fetch value (G), and time (t) as the three imaginary components. Navigation between two algorithm coordinates is the quaternion rotation Navigate(f→g) \= q(g)·q(f)⁻¹. The geodesic between coordinates — the shortest arc on S³ — is **qs2 (SLERP)**. Isomorphisms between algorithms are short arcs. **qnm (quaternion norm monitor)** tracks |q| drift from 1, which signals approach to the coherence depth κ(O).

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **qn2** | Quaternion Norm | Quaternion | unary | 8 | 0x0D0 | — | — | |q| \= √(w²+x²+y²+z²) |
| **qu2** | Quaternion Unit | Quaternion | unary | 8 | 0x0D1 | — | — | q/|q|; normalize to S³ |
| **qc2** | Quaternion Conjugate | Quaternion | unary | 8 | 0x0D2 | — | qc2 | q\* \= w−xi−yj−zk; self-inverse |
| **qi2** | Quaternion Inverse | Quaternion | unary | 8 | 0x0D3 | — | qm2 | q⁻¹ \= q\*/|q|² |
| **qm2** | Quaternion Multiply | Quaternion | binary | 8 | 0x0D4 | (1,0,0,0) | qi2 | Hamilton product; non-commutative |
| **qa2** | Quaternion Add | Quaternion | binary | 8 | 0x0D5 | (0,0,0,0) | — | component-wise addition |
| **qs2** | SLERP | Quaternion | ternary | 8 | 0x0D6 | — | — | spherical linear interp on S³; geodesic; shortest arc |
| **qr2** | Quaternion Rotate | Quaternion | binary | 8 | 0x0D7 | — | — | rotate vector v by q: v′=qvq\* |
| **qe2** | Quaternion Exp | Quaternion | unary | 8 | 0x0D8 | — | ql2 | exp(q) in ℍ |
| **ql2** | Quaternion Log | Quaternion | unary | 8 | 0x0D9 | — | qe2 | log(q) in ℍ |
| **qv2** | Quaternion Vector | Quaternion | binary | 8 | 0x0DA | — | — | sandwich product full: qvq\* |
| **qnm** | Quaternion Norm Monitor | Quaternion | unary | 8 | 0x0DB | — | — | monitor |q| for drift from 1; detects κ(O) approach |

# **12 — Hash and Cryptographic Primitives**

Cryptographic primitives encode the address space foundations. **h2 (SHA-256)** is the hash that produces σ(f) from the execution trace or symbolic chain. Its ground state H("") \= e3b0c44298fc1c14… is the universally known empty-string digest — free to compute, consensus-valid, and the anchor for the SHA-256 algorithm dimension. **f4 (Feistel-4)** is the generative fetch primitive: G(s,a) \= Feistel₄(s⊕a). **rs** and **cr** are the RNS/CRT split and merge over Goldilocks prime m₁=2⁶⁴−2³²+1 and Mersenne prime m₂=2⁶³−1.

| Codon | Primitive | Category | Arity | Bits | Hex | Identity | Inverse | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **h2** | SHA-256 | Crypto | unary | 8 | 0x0E0 | — | — | full SHA-256; 64 rounds; 256-bit digest; H("") \= e3b0c4… |
| **h5** | SHA-512 | Crypto | unary | 8 | 0x0E1 | — | — | full SHA-512; 80 rounds; 512-bit digest |
| **fe2** | Feistel Round | Crypto | binary | 8 | 0x0E2 | — | fe2 | single Feistel round F(L,R,K); fe2·fe2 ≠ identity |
| **f4** | Feistel-4 | Crypto | binary | 8 | 0x0E3 | — | — | G(s,a)=Feistel₄(s⊕a); generative fetch; core navigation primitive |
| **rs** | RNS Decompose | Crypto | unary | 8 | 0x0E4 | — | cr | φ(x)=(x mod m₁, x mod m₂); Goldilocks m₁=2⁶⁴-2³²+1, Mersenne m₂=2⁶³-1 |
| **cr** | CRT Reconstruct | Crypto | binary | 8 | 0x0E5 | — | rs | CRT: x ← (r₁,r₂) → full value; O(k) |
| **xo** | XOR Cipher | Crypto | binary | 8 | 0x0E6 | — | xo | stream cipher step; key⊕plaintext; self-inverse |
| **ae2** | AES-256-GCM | Crypto | binary | 8 | 0x0E7 | — | — | AES-256-GCM; authenticated encryption |

# **13 — Named Algorithm Codon Chains**

Named chains are frequently-used compositions of primitives that encode complete algorithms as single addressable units. Bit totals use v2 widths. Chains are listed with their composition cost in the 64-bit field to confirm fitness.

| Algorithm | Chain | Abbrev | Bits | Notes |
| ----- | ----- | ----- | ----- | ----- |
| **VirtualFetch** | **xa · rs · f4 · cr** | xa\_rs\_f4\_cr | 33b | G(s,a): seed⊕addr→RNS→Feistel₄→CRT; core navigation |
| **AlgoSeed** | **h2 · mo** | h2\_mo | 17b | σ(f)=H₆₄(τ(f)); 64-bit address from execution trace or symbolic chain |
| **NavSeed** | **xa · xa · xa · xa** | xa\_xa\_xa\_xa | 36b | s=σ(f)⊕G⊕x⊕t; four-XOR composition |
| **Navigate** | **xa · rs · f4 · cr · qr2** | xa\_rs\_f4\_cr\_qr2 | 41b | Full Level-2 navigation formula |
| **Observe** | **qm2 · qr2 · qc2** | qm2\_qr2\_qc2 | 24b | Sandwich product apply orientation: qvq\* |
| **SLERP** | **qs2** | qs2 | 8b | Spherical linear interp; S³ shortest arc; geodesic of prediction |
| **LERP** | **ad · mu** | ad\_mu | 18b | (1−t)a+tb; linear; not unit-preserving |
| **NLERP** | **ad · mu · qn2 · dv** | ad\_mu\_qn2\_dv | 35b | Normalize LERP result; faster than SLERP |
| **Mean** | **ad · dv** | ad\_dv | 18b | Σxᵢ/n; running or batch |
| **Variance** | **su · sq · ad · dv** | su\_sq\_ad\_dv | 36b | E\[(X−μ)²\]; Welford for streaming |
| **StdDev** | **su · sq · ad · dv · sr** | su\_sq\_ad\_dv\_sr | 45b | σ \= √Var(X) |
| **Softmax** | **fb · ad · dv** | fb\_ad\_dv | 27b | eˣⁱ/Σeˣʲ; log-sum-exp stable |
| **CrossEntropy** | **ln · mu · ng · ad** | ln\_mu\_ng\_ad | 35b | −Σpᵢ·log(qᵢ); binary or categorical |
| **KLDivergence** | **dv · ln · mu · ad** | dv\_ln\_mu\_ad | 35b | Σp·log(p/q); forward KL |
| **FFT** | **ff2** | ff2 | 8b | Cooley-Tukey radix-2; O(N log N) |
| **NTT** | **ff2 · mo** | ff2\_mo | 17b | NTT in ℤ\_p; ω is primitive N-th root |
| **InvNTT** | **if2b · mo** | if2b\_mo | 17b | Inverse NTT; exact; multiply by N⁻¹ |
| **Convolution** | **cv2 · ff2 · mu · if2b** | cv2\_ff2\_mu\_if2b | 33b | NTT-based convolution; exact finite field |
| **WalshHadamard** | **xa · ad** | xa\_ad | 18b | WHT; ±1 butterfly; no multiply |
| **SHA256Hash** | **h2** | h2 | 8b | Full SHA-256; 64 rounds; 256-bit digest |
| **Feistel4** | **f4** | f4 | 8b | 4-round Feistel; G(s,a)=Feistel₄(s⊕a) |
| **HMAC** | **h2 · xa · h2** | h2\_xa\_h2 | 25b | HMAC-SHA256; inner and outer pad |
| **MatMul** | **mm3** | mm3 | 8b | Matrix multiply F·x; state transition; O(n³) or Strassen |
| **LeastSquares** | **sv2 · mi2 · mt3** | sv2\_mi2\_mt3 | 24b | min‖Ax−b‖₂ via SVD |
| **KalmanPredict** | **mm3 · mt3 · ad** | mm3\_mt3\_ad | 25b | x̂⁻=Fx̂; P⁻=FPFᵀ+Q |
| **KalmanUpdate** | **mm3 · mi2 · su · ad** | mm3\_mi2\_su\_ad | 34b | K=P⁻Hᵀ(HP⁻Hᵀ+R)⁻¹; x̂=x̂⁻+K·ε |

# **14 — Isomorphisms and Structural Equivalences**

Isomorphisms define navigable bridges between representations. A codon assigned to an isomorphism encodes a domain-crossing operation. The system can traverse from one representation to its equivalent without losing locality. Direction ↔ means bijective; → means surjective. ≅ means structural isomorphism. The last three entries (jg, jh, ji) are new in this edition, formalising the scroll metaphor and ground state insight.

| Codon | Name | Domain A | Domain B | Dir | Formula | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **im** | RNS ↔ CRT | Value x | Residue tuple (r₁…rₖ) | ↔ | φ ↔ CRT | Split/merge; exact inverse; O(k) |
| **in** | Feistel Invertibility | Forward (L,R) | Reverse (L₀,R₀) | ↔ | F⁻¹=F | XOR structure guarantees inversion |
| **io** | NTT ↔ INTT | Time domain | Frequency domain ℤ\_p | ↔ | X=NTT(x) | Exact; no float drift; butterfly |
| **ip** | Quaternion ↔ Rotation | Unit quaternion | SO(3) rotation | → | v′=qvq\* | 2-to-1 (±q same rotation); double cover |
| **iq** | Quaternion ↔ RNS-4 | (w,x,y,z) | (r₁,r₂,r₃,r₄) | ≅ | structural iso | 4-tuple over coprime moduli ≅ quaternion components |
| **ir** | SHA-256 ↔ Address | Algorithm trace τ | 64-bit seed σ | → | σ=H₆₄(τ) | Deterministic; collision-resistant; irreversible |
| **is** | Trace ↔ Coordinate | Execution trace | Navigation coordinate | ≅ | σ(f₁)=σ(f₂) | Same trace ⟹ same coordinate; impl-independent |
| **it** | Navigate ↔ Execute | f(x) call | Virtual layer lookup | ≅ | f(x)=Observe(Navigate(φ(σ(f)⊕x))) | O(k) navigate \= O(?) execute |
| **iu** | Time ↔ k-component | Timestep t | Quaternion k-axis | ≅ | q(f,t)=…+t·k | Temporal evolution \= rotation on S³ |
| **iv** | Complexity ↔ Norm | Kolmogorov κ(O) | Quaternion norm drift | ≅ | |qₙ…q₁|→drift | Approaching κ(O) ⟺ norm drifts from 1 |
| **iw** | Logic AND ↔ Set ∩ | Boolean AND | Set intersection | ≅ | a∧b ↔ A∩B | De Morgan duals preserved |
| **ix** | Logic OR ↔ Set ∪ | Boolean OR | Set union | ≅ | a∨b ↔ A∪B | Distributive law preserved |
| **iy** | Convolution ↔ NTT | Pointwise multiply | Convolution in time | ↔ | f★g=INTT(NTT(f)·NTT(g)) | Convolution theorem in ℤ\_p |
| **iz** | Rotation ↔ Nav Step | q(g)·q(f)⁻¹ | Function-space traverse | ≅ | Navigate(f→g) | Traversal \= rotation; non-commutative |
| **ja** | Sandwich ↔ Observe | qvq\* | Apply orientation | ≅ | Observe\_O(v′) | Geometric action \= virtual layer observe |
| **jb** | SLERP ↔ Path | t∈\[0,1\] | Arc on S³ | ≅ | shortest arc | Smooth interpolation through function space; geodesic of prediction |
| **jc** | Double Cover ↔ B(L,G) | q and −q | Two paths same result | ≅ | f₁≠f₂, f₁(x)=f₂(x) | Boundary structure mirrors ±q symmetry |
| **jd** | XOR ↔ GF(2) Add | a⊕b | a+b in GF(2) | ≅ | field isomorphism | XOR is addition in binary field |
| **je** | Shift ↔ Poly Mult | a \<\< n | a·xⁿ in GF(2)\[x\] | ≅ | shift \= x-multiply | Polynomial ring isomorphism |
| **jf** | Norm ↔ Magnitude | ‖v‖ in ℝⁿ | |q| in ℍ | ≅ | both \= √(Σcᵢ²) | Euclidean norm generalises to quaternion |
| **jg** | Ground State ↔ Dimension Opener | f(g₀) trivial | σ(f) anchor | ≅ | g₀ → first coordinate → orbit | Ground state opens the column dimension; consensus-valid anchor |
| **jh** | Column Law ↔ Scroll | Codon chain (fixed) | Temporal orbit (evolving) | ≅ | cells change; law persists | The scroll metaphor formalised: column law is the fixed structure |
| **ji** | Depth ↔ Timestamp | Recursion depth D | Run-counter coordinate | ≅ | t=D → navigate, not loop | Deep trees compress to future timestamps; O(k) regardless of D |

# **15 — Address Lookup Protocol**

To encode an algorithm and locate it in the address space:

1\.  **SELECT**  primitives from Sections 2–12 and construct the codon chain (ordered, left-to-right, MSB \= first applied).

2\.  **NORMALIZE**  apply reduction rules via cn before hashing. xa·xa cancels; nt·nt cancels; mt3·mt3 cancels; qc2·qc2 cancels. Normalization is mandatory for semantic addressability.

3\.  **PACK**  the normalized chain into bits \[255…192\] of the seed (MSB-first, each codon at its v2 bit-width: 9b for arithmetic/bitwise/control; 8b for all others).

4\.  **IDENTIFY GROUND STATE**  for the algorithm — the input g₀ for which f(g₀) is trivially correct. This costs \~0 to compute and opens the column dimension.

5\.  **XOR COMPOSE**  the input register: s \= σ(f) ⊕ G ⊕ x ⊕ t. Write into bits \[191…128\].

6\.  **SET RUN-COUNTER**  in bits \[127…96\]. Encodes depth D, model order p, or iteration count. This is a coordinate, not a loop count — D=10⁶ costs O(k), identical to D=1.

7\.  **SEED FEISTEL-4**  G(s, a) \= Feistel₄(s ⊕ a). The column law embedded in s governs which value is generated at address a.

8\.  **RNS DECOMPOSE**  φ(s) \= (s mod m₁, s mod m₂). Channels are independent and can be processed in parallel.

9\.  **CRT RECONSTRUCT**  merge residue channels back to the full output value. Cost O(k).

10\. **OBSERVE**  apply quaternion orientation v′ \= q(f)·v·q(f)\* if the geometric layer is active. Monitor |q| via qnm for drift.

11\. **VERIFY CHECKSUM**  ck checks that XOR of bytes \[255…8\] matches byte \[7…0\]. Mismatch \= column corruption.

**Chain Reduction Rules:**

xa·xa → \[\]  |  nt·nt → \[\]  |  mt3·mt3 → \[\]  |  qc2·qc2 → \[\]  |  by·by → \[\]  |  ng·ng → \[\]  |  rc·rc → \[\]  |  sw2·sw2 → \[\]

Commutative codons (order does not change address): ad  mu  xa  an  or  nd  nr  dp2  mn  mx  eq  ne  lx

Non-commutative chains (order must be preserved): mm3  qm2  fe2  rl  rr  cv2  ca·rt  co2

**PART II**

**Predictive Algorithm Codonic Encoding**

*Time Series · Finance · Branch Prediction · Statistical · Signal/Control · Neural · Ensemble · Monte Carlo*

# **16 — The Predict-Update Skeleton**

Every predictive algorithm in this document encodes to the same three-phase codon structure:

State Update  |  Predict  |  Correct

State Update absorbs the new observation into the current state. Predict projects the state forward. Correct computes the residual and adjusts. The codon chains make this visible: Kalman correct, LSTM gate update, and ARMA state update are structurally isomorphic — only the primitive weights differ.

The run-counter field (seed bits \[127–96\]) encodes the execution timestamp specific to each algorithm: AR order p, history register width k, MCMC chain length, number of ensemble learners T, or Monte Carlo sample count N.

**Cross-domain isomorphisms:** EMA decay (mu·su·mu·ad·st) ≅ Ornstein-Uhlenbeck drift step. ARMA state loop ≅ bimodal shift register. Kalman innovation ≅ RLS weight update. These are not analogies — they are the same codon chain operating on different parameter spaces. The isomorphisms are not constructed: they emerge from the geometry. The geodesic on S³ connecting two algorithm coordinates is short when the algorithms share primitive structure and ground states.

# **17 — Shared Predictor Primitives**

These codons appear across all predictive domains. Bit widths and hex addresses are updated to registry v2. Note: xa, sl, ad, su, mu now encode at 9 bits; mm3, mt3, mi2, dp2, fma now encode at 8 bits.

| Codon | Name | Role in Prediction | Bits | Hex | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| **xa** | XOR Mix | State scatter / hash mixing | 9 | 0x020 | Core Feistel step; mixes history bits into state address |
| **su** | Residual | Error / innovation term | 9 | 0x002 | ε\_t \= x\_t − x̂\_t; difference between observation and prediction |
| **mu** | Scale | Gain application | 9 | 0x003 | K·ε or α·x; multiply residual by learned or computed gain |
| **ad** | Accumulate | State integration | 9 | 0x001 | Σ accumulation; integrate residuals into state |
| **lo** | Iterate | Time-step loop | 9 | 0x065 | Loop over observation window; run-counter \= window length |
| **ld** | History Load | Lag access | 8 | 0x080 | Load x\_{t-k}; lag k stored as chain param |
| **st** | State Write | State commit | 8 | 0x081 | Commit updated state to address; feeds next iteration |
| **mm3** | Matrix Evolve | State transition | 8 | 0x0C1 | F·x; linear state transition; covariance propagation |
| **mt3** | Matrix Transpose | Kalman gain transpose | 8 | 0x0C2 | P·Hᵀ; used in Kalman gain computation |
| **mi2** | Matrix Inverse | Innovation covariance invert | 8 | 0x0C3 | S⁻¹ in Kalman; (H·P·Hᵀ+R)⁻¹ |
| **dp2** | Dot Product | Linear combination / projection | 8 | 0x0C0 | wᵀ·x; perceptron prediction; inner product of weights and history |
| **fma** | Fused Mul-Add | Neural gate computation | 8 | 0x094 | a·b+c; LSTM/GRU gate: fma(W,x,b); no intermediate rounding |
| **sl** | Shift Left | History register advance | 9 | 0x027 | Universal history shift; sl·xa·mo encodes bimodal predictor step |
| **ff2** | FFT / NTT | Spectral transform | 8 | 0x0C8 | Patch tokenisation in transformers; sl·or before attention chain |

# **18 — Time Series Prediction**

Bit totals shown inline with each chain. Run-counter encodes model order or window length. All chains fit within the 64-bit field.

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| AR(p) | **lo · ld · mu · ad**  35b | **dp2**  8b | **su · mu · ad · st**  35b | p (AR order) | x̂\_t \= Σ φᵢx\_{t-i}; run-counter \= p; hex addr 0x0065+0x0080+0x0003+0x0001 |
| MA(q) | **lo · ld · mu · ad**  35b | **dp2**  8b | **su · mu · ad · st**  35b | q (MA order) | x̂\_t \= Σ θᵢε\_{t-i}; same chain as AR, different param semantics |
| ARMA(p,q) | **lo · ld · mu · ad**  35b | **dp2 · ad**  17b | **su · mu · ad · st**  35b | max(p,q) | Combined AR+MA; run-counter \= max order |
| ARIMA(p,d,q) | **su · lo · ld · mu · ad**  44b | **dp2 · ad**  17b | **su · mu · ad · st**  35b | d+max(p,q) | su prefix \= differencing; d extra steps |
| EMA | **mu · su · mu · ad**  36b | **mu**  9b | **su · mu · ad · st**  35b | α (smoothing) | S\_t \= α·x\_t+(1−α)·S\_{t-1}; ≅ OU drift step (isomorphism ji) |
| Holt-Winters | **mu · su · mu · ad · mu**  45b | **mu · ad**  18b | **su · mu · ad · st**  35b | season length | Triple exponential smoothing; trend \+ seasonal |
| STL | **ff2 · mi2 · su**  25b | **mm3**  8b | **su · ad · st**  26b | season periods | Season-Trend decomposition via LOESS; ff2 for periodicity |
| Prophet | **mu · ad · fm**  26b | **mm3 · ad**  17b | **su · mu · st**  26b | changepoints | Piecewise linear \+ Fourier seasonality; fb instead of ex |
| GARCH(p,q) | **pw · mu · ad · pw · mu · ad**  54b | **mu · ad**  18b | **su · pw · mu · ad · st**  44b | max(p,q) | Volatility model; pw \= squared residuals; run-counter \= max order |

# **19 — Financial Prediction**

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| MACD | **mu · su · mu · ad**  36b | **su**  9b | **su · mu · ad**  27b | periods (12,26,9) | Fast EMA − Slow EMA; signal line via EMA of difference |
| RSI | **su · ab · ad · dv**  36b | **dv · ad**  18b | **su · mu · ad · st**  35b | period (14) | RS \= AvgGain/AvgLoss; RSI \= 100−100/(1+RS) |
| Bollinger Bands | **su · sq · ad · dv · sr**  45b | **mu · ad**  18b | **su · mu · ad · st**  35b | period (20) | μ±k·σ; standard deviation bands |
| Black-Scholes | **fb · su · sr · dv · mu**  45b | **mu · ad**  18b | **su · mu · ad · st**  35b | expiry T | Option price; fb \= exp analog; sr \= √T |
| Pairs Trading | **su · dv**  18b | **dp2**  8b | **su · mu · ad · st**  35b | lookback | Spread \= log(P₁/P₂); mean reversion; cointegration |
| Kalman Filter (fin.) | **mm3 · mt3 · ad**  25b | **mm3 · dp2**  16b | **mm3 · mi2 · su · ad · st**  42b | state dim n | Dynamic beta estimation; state \= \[α, β, μ\] |

# **20 — Branch Prediction**

Branch predictors are microarchitectural state machines. The shift-register advance (sl) is the universal history-advance primitive. XOR mixing (xa) combines program counter and history. The bimodal predictor is structurally isomorphic to the ARMA state loop — both are sl·xa·(accumulate) chains.

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| Bimodal (2-bit sat.) | **sl · xa · mo**  27b | **dp2**  8b | **su · mu · st**  26b | history width k | shift register advance; xa mixes; mo saturates counter |
| GShare | **sl · xa · mm3**  26b | **dp2**  8b | **su · st**  17b | history width k | XOR history with PC; global \+ local correlation |
| TAGE | **mm3 · sl · xa · ad**  35b | **dp2**  8b | **su · mu · ad · st**  35b | history length k | Tagged geometric history; k \= run-counter |
| Perceptron | **fma · rc**  17b | **dp2**  8b | **su · mu · ad · st**  35b | weight vector w | Neural branch predictor; threshold on dot product |
| LTAGE | **mm3 · sl · xa · ad · lo2**  43b | **dp2 · ad**  17b | **su · mu · ad · st**  35b | loop count N | TAGE \+ loop detector; lo2 for loop exit condition |

# **21 — Statistical and Probabilistic Prediction**

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| Naive Bayes | **mu · ad · dv**  27b | **dp2**  8b | **su · ad · st**  26b | feature count d | P(y|x) ∝ P(y)·ΠP(xᵢ|y); log-space for stability |
| Logistic Regression | **dp2 · rc · ad**  26b | **dp2**  8b | **su · mu · ad · st**  35b | weight vector | sigmoid(wᵀx); rc \= sigmoid here |
| Bayesian Update | **mu · ad**  18b | **mu · ad**  18b | **dv · mu · ad · st**  35b | prior params | P(θ|x) ∝ P(x|θ)·P(θ); conjugate prior update |
| Hidden Markov (Viterbi) | **mm3 · lo**  17b | **mm3 · dp2**  16b | **su · mu · st**  26b | states × obs | Dynamic programming; mx instead of ad for Viterbi |
| Particle Filter | **mu · ad · dv**  27b | **dp2**  8b | **su · mu · ad · st**  35b | particles N | Sequential Monte Carlo; run-counter \= N |
| Bootstrap | **lo · ld · ad · dv**  35b | **dp2**  8b | **su · ad · st**  26b | resamples B | Non-parametric; resample with replacement; run-counter \= B |

# **22 — Signal Processing and Control Systems**

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| PID Controller | **su · mu · ad · su**  36b | **mu · ad**  18b | **su · st**  17b | Kp, Ki, Kd | P+I+D terms; integration \= ad loop; su for error |
| Kalman Smoother | **mm3 · mt3 · ad**  25b | **mm3 · dp2**  16b | **mm3 · mi2 · su · ad · st**  42b | state dim n | RTS smoother; backward pass after Kalman filter |
| LMS (Widrow-Hoff) | **dp2**  8b | **dp2**  8b | **su · mu · ad · st**  35b | step size μ | Stochastic gradient; w \+= μ·ε·x; online learning |
| RLS | **mm3 · mi2 · mt3**  24b | **dp2**  8b | **mm3 · mi2 · su · ad · st**  42b | forgetting λ | Recursive least squares; ≅ Kalman innovation (isomorphism) |
| Wiener Filter | **ff2 · mi2 · mu · if2b**  33b | **dp2**  8b | **su · st**  17b | frequency bins | Optimal linear filter; spectral division |
| Notch Filter | **su · mu · ad**  27b | **mu · ad**  18b | **su · mu · st**  26b | freq ω₀ | Remove single frequency; IIR notch; biquad coeffs |

# **23 — Neural Forecasting**

Neural forecasting chains are dominated by fma (fused multiply-add), which encodes the matrix-weight-plus-bias computation common to all neural gate operations. TimesFM is encoded with its specific patch tokenisation sequence (sl·or before attention chain) as observed in the forked implementation.

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| LSTM | **fma · rc · fma**  25b | **fma · rc**  17b | **fma · su · mu · ad · st**  43b | hidden dim h | 4 gates: input, forget, cell, output; fma \= W·x+b; rc \= sigmoid |
| GRU | **fma · rc · fma**  25b | **fma · rc**  17b | **fma · su · mu · ad · st**  43b | hidden dim h | 2 gates: reset, update; fewer params than LSTM |
| Transformer Attention | **mm3 · dp2 · dv · ff2 · fm**  41b | **mm3 · dp2**  16b | **su · fma · st**  25b | heads h, dim d | QKᵀ/√d → softmax → V; ff2 for patch tokenisation |
| Mamba (SSM) | **sl · xa · mm3**  26b | **mm3 · dp2**  16b | **su · fma · st**  25b | state dim d | Selective state space; sl for sequence scan; hardware-efficient |
| WaveNet | **cv2 · rc · mu**  26b | **dp2**  8b | **su · mu · ad · st**  35b | receptive field | Dilated causal convolution; rc \= gated activation |
| TimesFM | **sl · or · ff2 · mm3 · dv · fm**  51b | **mm3 · dp2 · dv**  25b | **su · fma · st**  25b | patch size p | Google TimesFM; patch tokenisation sl·or before attention |

# **24 — Ensemble Prediction**

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| Random Forest | **lo · ld · if2 · st**  33b | **dp2**  8b | **su · ad · dv · st**  35b | trees T | Bootstrap \+ feature sampling; run-counter \= T; majority vote via ad·dv |
| Gradient Boosting | **su · dp2**  17b | **dp2**  8b | **su · mu · ad · st**  35b | rounds M | Residual fitting; each round corrects previous; run-counter \= M |
| AdaBoost | **mu · dp2**  17b | **dp2**  8b | **su · mu · ad · st**  35b | learners T | Weighted residuals; exponential loss; run-counter \= T |
| Stacking | **lo · dp2 · st**  25b | **mm3 · dp2**  16b | **su · mu · ad · st**  35b | base models K | Meta-learner on base predictions; run-counter \= K |
| Bagging | **lo · ld · dp2**  25b | **dp2 · ad**  17b | **su · dv · st**  26b | bags B | Bootstrap aggregating; run-counter \= B |

# **25 — Monte Carlo and Sampling**

Monte Carlo methods encode sampling as run-counter depth: N samples \= run-counter N. The navigation cost is O(k) regardless of sample count. The ground state for all MC methods is the prior distribution (run-counter=0 or run-counter=1).

| Algorithm | State Update | Predict | Correct | Run-Counter Encodes | Notes |
| ----- | ----- | ----- | ----- | ----- | ----- |
| MCMC (Metropolis) | **lo · gd · dv · mu**  36b | **dp2**  8b | **su · mu · ad · st**  35b | chain length N | Accept/reject ratio; run-counter \= N; gd for ratio test |
| Gibbs Sampling | **lo · ld · mu · ad**  35b | **dp2**  8b | **su · st**  17b | dimensions d | Conditional sampling; lo over dimensions; run-counter \= N |
| Importance Sampling | **mu · dv · ad**  27b | **dp2 · mu**  17b | **su · ad · st**  26b | samples N | Weighted resampling; dv normalises weights; run-counter \= N |
| Black-Scholes MC | **fb · sr · mu · ad**  36b | **mu · ad**  18b | **su · dv · st**  26b | paths N | Geometric Brownian Motion paths; fb \= exp; sr \= √dt; run-counter \= N |
| Thompson Sampling | **mu · ad · dv**  27b | **dp2**  8b | **su · ad · st**  26b | arms K | Beta-Bernoulli bandit; posterior sample; run-counter \= K |

*Vanderburgh, K. (2026)  ·  Virtual Layer Complete Reference  ·  v2.0  ·  Registry corrected, 85/85 tests pass*
