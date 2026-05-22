

**VIRTUAL LAYER**

Complete Codonic Encoding Reference

*v3.0 — Registry-Free Compiler Edition*

Self-Describing Algebraic Codon Encoding  ·  Deterministic Address Compilation  ·  Signal-Addressed LRU Cache

Vanderburgh, K. (2026)

152 Codons  ·  OperationSchema  ·  CodonCompiler  ·  sinecache

# **Part I — Foundations**

## **1.1  The Core Thesis**

A codon is not a name. It is a set of algebraic properties. The name and the hex identifier in any registry are a cache — a precomputed convenience — not the ground truth.

The ground truth is this: given an operation's algebraic properties, the same deterministic pipeline always produces the same signal address. No registry is required. No hex table is required. Any operation, from any domain, can be encoded and addressed by its properties alone.

This has three consequences:

* The registry is optional. Operations not in any table get stable addresses automatically.

* The compiler is self-describing. Every step of the compilation pipeline is itself a codon chain with a stable address.

* Extension is free. A 300-codon registry, a domain-specific primitive library, or a novel operation class all participate in the same address space without modification to the encoder.

## **1.2  OperationSchema — The Minimum Description**

An OperationSchema is the minimum information content that uniquely identifies an operation's algebraic role. Six fields are required:

| Field | Type | Meaning |
| :---- | :---- | :---- |
| category | str | Functional group: arithmetic, bitwise, boolean, control, memory, float, higher\_order, meta, linalg, quaternion, crypto |
| arity | str | Input count: nullary | unary | binary | ternary | variadic |
| bits | int | Packed bit-width in chain field: 8 (most groups) or 9 (arithmetic, bitwise, control) |
| self\_inv | bool | True if op·op → \[\] (XOR, NOT, conjugate, swap, etc.) |
| inv\_partner | str? | Name of inverse codon if one exists (None if unknown or non-invertible) |
| local\_rank | int | Tiebreaker within a property class. Required to distinguish operations that are algebraically identical in all other fields (e.g. relu vs. softplus — both: float, unary, 8b, not self-inv). |

**Note**  local\_rank is the minimum addition beyond the v2 registry. The test suite showed relu and softplus — both float/unary/8b/not-self-inv — collide without it. local\_rank=0 is the default for operations with no close algebraic siblings.

## **1.3  Self-Inverse Algebra and Chain Reduction**

The fundamental reduction rule: two adjacent identical self-inverse codons cancel to the empty chain. This is not a simplification — it is the algebraic identity of the operation.

xa · xa → \[\]     (XOR cancels)

nt · nt → \[\]     (NOT cancels)

mt3 · mt3 → \[\]   (transpose cancels)

qc2 · qc2 → \[\]   (conjugate cancels)

by · by → \[\]     (byte-swap cancels)

ng · ng → \[\]     (negation cancels)

rc · rc → \[\]     (reciprocal cancels)

sw2 · sw2 → \[\]   (swap cancels)

bf · bf → \[\]     (bit-flip cancels)

wh2 · wh2 → \[\]   (Walsh-Hadamard cancels)

xo · xo → \[\]     (XOR cipher cancels)

fn2 · fn2 → \[\]   (float negation cancels)

lx · lx → \[\]     (logical XOR cancels)

ln2 · ln2 → \[\]   (logical NOT cancels)

Reduction runs to fixpoint: xa·xa·xa reduces to xa (one pair cancels, one remains). Cancellation only applies to adjacent identical self-inverse pairs — non-adjacent or non-matching codons are unaffected.

Semantic addressability follows directly: **two chains that reduce to the same normal form produce the same packed integer and therefore the same signal address**. xa·xa·h2·mo and h2·mo are the same algorithm.

## **1.4  The 256-Bit Seed Layout**

Every algorithm invocation compiles to a 256-bit seed — the complete machine state at one address.

| Bits | Size | Field | Description |
| :---- | :---- | :---- | :---- |
| \[255…192\] | 64 bits | **Algorithm Codon Chain** | Packed codon symbols, MSB-first. Each codon at its declared bit-width (v2: 8–9 bits). Read MSB-first. |
| \[191…128\] | 64 bits | **Input / State Register** | s \= σ(f) ⊕ G ⊕ x ⊕ t. XOR-combined navigation input encoding which cell of the infinite grid this seed addresses. |
| \[127…96\] | 32 bits | **Run Counter / Timestamp** | Depth D or iteration count. Advancing the run-counter is a coordinate change — D=10⁶ costs O(k) identically to D=1. |
| \[95…64\] | 32 bits | **Nonce / Salt** | Random or deterministic nonce for domain separation. Prevents same-seed collisions across independent invocation contexts. |
| \[63…32\] | 32 bits | **Quaternion k-component** | Temporal axis of quaternion address q(f). Encodes t on S³. Tracks rotation in function space over time. |
| \[31…16\] | 16 bits | **Protocol Version** | Currently 0x0200. Reserved for protocol negotiation. |
| \[15…8\] | 8 bits | **Flags** | Extended flags byte. Currently 0x00. Reserved. |
| \[7…0\] | 8 bits | **Checksum** | XOR of bytes \[255…8\]. Validates column integrity. Mismatch indicates chain corruption. |

# **Part II — The Compiler**

## **2.1  Address Lookup Protocol**

The compiler is a deterministic pipeline from codon chain to signal address. Every step is named and expressible as a codon chain. The compiler encodes itself.

**Step 1\.  Select and order primitives.**  Construct the codon chain, left-to-right, MSB \= first applied.

**Step 2\.  Normalize.**  Apply reduction rules via cn to fixpoint. Mandatory for semantic addressability.

**Step 3\.  Pack.**  Pack normalized chain into bits \[255…192\], MSB-first, each codon at its v2 bit-width.

**Step 4\.  Ground state.**  Identify g₀ — the input for which f(g₀) is trivially correct. Opens the column dimension.

**Step 5\.  σ(f).**  Compute σ(f) \= H₆₄(packed\_chain). SHA-256 of chain bytes, first 8 bytes → 64-bit address.

**Step 6\.  Generative fetch.**  G \= Feistel₄(σ(f) ⊕ x). The column law in σ governs which value is generated at address x.

**Step 7\.  NavSeed.**  s \= σ(f) ⊕ G ⊕ x ⊕ t. Four-XOR navigation seed composition.

**Step 8\.  RNS Decompose.**  φ(s) \= (s mod M₁, s mod M₂). M₁ \= Goldilocks (2⁶⁴−2³²+1), M₂ \= Mersenne-63 (2⁶³−1).

**Step 9\.  CRT Reconstruct.**  address \= CRT(r₁, r₂) via Garner's algorithm. O(k), magnitude-independent.

**Step 10\.  Observe (optional).**  Apply quaternion orientation v′ \= q(f)·v·q(f)\*. Monitor |q| via qnm for drift toward κ(O).

**Step 11\.  Verify checksum.**  ck: XOR of bytes \[255…8\] must match byte \[7…0\]. Mismatch \= column corruption.

## **2.2  The Compiler as Codon Chains**

Each step of the compiler pipeline is itself a codon chain with a stable, self-addressable address. This is not a curiosity — it is the basis for metacircular compilation and extensibility.

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| normalize() | lo · ld · ld · eq · if2 · xa · st | 58b | — | loop, load pair, compare, conditional cancel, store |
| pack\_chain() | lo · ld · sl · or · st | 43b | — | loop, load hex\_id, shift-left by width, OR-accumulate, store |
| sigma() / AlgoSeed | h2 · mo | 17b | — | SHA-256 then 64-bit modulo truncation |
| VirtualFetch | xa · rs · f4 · cr | 33b | — | XOR, RNS decompose, Feistel-4, CRT reconstruct |
| NavSeed | xa · xa · xa | 27b→9b | — | 3-XOR; xa·xa cancels → single xa after normalization |
| Full compiler | h2 · mo · xa · rs · f4 · cr · xa | 59b | — | AlgoSeed ∘ VirtualFetch ∘ NavSeed; fits in 64-bit field |
| Navigate | xa · rs · f4 · cr · qr2 | 41b | — | VirtualFetch extended with quaternion rotation |
| AlgoSeed | h2 · mo | 17b | — | Algorithm address from execution trace or symbolic chain |

**Note**  NavSeed is three XOR operations (σ⊕G⊕x⊕t). xa·xa cancels, leaving a single xa. The compiler automatically reduces this: whether you write it as xa·xa·xa or xa, σ is identical.

## **2.3  Feistel-4 and Navigation Primitives**

G(s, a) \= Feistel₄(s ⊕ a) is the generative fetch primitive. It is a 4-round balanced Feistel on a 128-bit block using SHA-256 as the round function. **Encryption and decryption are both O(k).** The same key always produces the same address for the same input.

Feistel-4 roundtrip:  encode(x) → address → decode(address) → x  (exact, lossless)

Subkey derivation:    K\_i \= HMAC-SHA256(master\_key, i)  for i in \[0, 3\]

Round function F:     SHA-256(half || subkey) → 32-bit output

Round step:           L, R \= R, L ⊕ F(R, K\_i)

The Goldilocks prime M₁ \= 2⁶⁴ − 2³² \+ 1 and Mersenne-63 prime M₂ \= 2⁶³ − 1 are selected because:

* Reduction mod M₁ requires only additions and subtractions — no division.

* M₁ and M₂ are coprime, satisfying the CRT condition.

* Their product M₁·M₂ ≈ 2¹²⁷ provides a vast, uniform address space.

## **2.4  Registry-Free General Encoding**

The GeneralEncoder derives a signal address from an OperationSchema alone, with no registry lookup. The pipeline is identical to CodonCompiler but the input is the operation's property fingerprint:

fingerprint \= SHA-256(json.dumps(schema, sort\_keys=True))\[:8\]   \# σ\_meta(op)

G           \= Feistel₄(fingerprint ⊕ property\_int)              \# generative fetch

s           \= fingerprint ⊕ G ⊕ property\_int                   \# NavSeed

r₁, r₂      \= RNS(s)                                           \# decompose

address     \= CRT(r₁, r₂)                                      \# reconstruct

property\_int is a lossless integer packing of the six schema fields into non-overlapping bit ranges. No two valid schemas with distinct fields produce the same property\_int.

**Note**  Operations with algebraically identical schemas (same category, arity, bits, self\_inv, inv\_partner) will collide unless local\_rank differs. This is correct behavior: the system is telling you the operations are indistinguishable by their algebra. Assign a nonzero local\_rank to disambiguate.

# **Part III — Complete Codon Registry**

152 codons across 11 functional groups. Each entry carries the full OperationSchema fields required for registry-free encoding. Self-inverse pairs are marked ✓ — they participate in chain reduction.

Bit-width rule: Arithmetic, Bitwise, and Control groups encode at 9 bits. All other groups encode at 8 bits. Maximum chain depth in the 64-bit field: seven 9-bit codons (63 bits) or eight 8-bit codons (64 bits).

## **Arithmetic  ·  9-bit  ·  0x001–0x01C**

All arithmetic is modular in ℤ\_p. Ground state for addition: 0\. Ground state for multiplication: 1\. The ground states are free to compute and universally verifiable.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| ad | Addition | binary | 9 | 0x001 | — | — | 0 | a+b mod p; commutative, associative |
| su | Subtraction | binary | 9 | 0x002 | — | — | 0 | a−b mod p; non-commutative |
| mu | Multiplication | binary | 9 | 0x003 | — | — | 1 | a×b mod p; commutative, associative |
| dv | Division | binary | 9 | 0x004 | — | — | 1 | a×b⁻¹ mod p; b≠0 |
| mo | Modulo | binary | 9 | 0x005 | — | — | — | a mod m |
| pw | Power | binary | 9 | 0x006 | — | — | 1 | aᵇ mod p; Fermat shortcut |
| sq | Square | unary | 9 | 0x007 | — | — | — | a²; shorthand for pw(a,2) |
| sr | Square Root | unary | 9 | 0x008 | — | — | — | √a mod p; Tonelli-Shanks |
| ab | Absolute Value | unary | 9 | 0x009 | — | — | — | |a|; sign strip |
| ng | Negation | unary | 9 | 0x00A | ✓ | ng | — | −a mod p; additive inverse; self-inverse |
| rc | Reciprocal | unary | 9 | 0x00B | ✓ | rc | — | a⁻¹ mod p; self-inverse |
| fl | Floor | unary | 9 | 0x00C | — | cl | — | ⌊a⌋; truncate toward −∞ |
| cl | Ceiling | unary | 9 | 0x00D | — | fl | — | ⌈a⌉; truncate toward \+∞ |
| rn | Round | unary | 9 | 0x00E | — | — | — | Nearest integer; banker's rounding |
| tr | Truncate | unary | 9 | 0x00F | — | — | — | Truncate toward zero |
| gd | GCD | binary | 9 | 0x010 | — | — | — | gcd(a,b); Euclidean algorithm |
| lm | LCM | binary | 9 | 0x011 | — | — | — | lcm(a,b) \= ab/gcd(a,b) |
| mn | Min | binary | 9 | 0x012 | — | — | \+∞ | min(a,b) |
| mx | Max | binary | 9 | 0x013 | — | — | −∞ | max(a,b) |
| sg | Sign | unary | 9 | 0x014 | — | — | — | sgn(a) → {−1,0,1} |
| cm | Compare | binary | 9 | 0x015 | — | — | — | sgn(a−b) → {−1,0,1} |
| di | Divide-Integer | binary | 9 | 0x016 | — | — | — | ⌊a/b⌋; floor division |
| fc | Factorial | unary | 9 | 0x017 | — | — | — | a\!; Stirling for large values |
| pm | Permutation | binary | 9 | 0x018 | — | — | — | P(n,r) \= n\!/(n−r)\! |
| fi | Fibonacci | unary | 9 | 0x019 | — | — | — | F; matrix exponentiation O(log n) |
| fb | Fibonacci Big | unary | 9 | 0x01A | — | — | — | Extended; arbitrary precision |
| lp | Linear Program | variadic | 9 | 0x01B | — | — | — | Simplex method; LP in ℤ |
| sm | Sum | variadic | 9 | 0x01C | — | — | 0 | Σ accumulation; running sum |

## **Bitwise  ·  9-bit  ·  0x020–0x038**

xa (XOR) is the single most critical primitive: every Feistel round, every NavSeed composition, every hash mixing step, and the Walsh-Hadamard transform. Bitwise primitives form the low-level structure of state mixing.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| xa | XOR | binary | 9 | 0x020 | ✓ | xa | 0 | a⊕b; self-inverse; commutative. Core Feistel step. |
| an | AND | binary | 9 | 0x021 | — | — | 1 | a\&b; bitwise conjunction |
| or | OR | binary | 9 | 0x022 | — | — | 0 | a|b; bitwise disjunction |
| nt | NOT | unary | 9 | 0x023 | ✓ | nt | — | \~a; one's complement; self-inverse |
| nd | NAND | binary | 9 | 0x024 | — | — | — | \~(a\&b) |
| nr | NOR | binary | 9 | 0x025 | — | — | — | \~(a|b) |
| xn | XNOR | binary | 9 | 0x026 | — | — | — | \~(a⊕b); 1 where bits equal |
| sl | Shift Left | binary | 9 | 0x027 | — | sh | — | a\<\<n; multiply by 2ⁿ. Universal history register advance. |
| sh | Shift Right | binary | 9 | 0x028 | — | sl | — | a\>\>n; divide by 2ⁿ; logical |
| sa | Arithmetic Shift Right | binary | 9 | 0x029 | — | — | — | a\>\>\>n; sign-extending |
| rl | Rotate Left | binary | 9 | 0x02A | — | rr | — | Circular left rotate; rl·rr \= id |
| rr | Rotate Right | binary | 9 | 0x02B | — | rl | — | Circular right rotate |
| pc | Popcount | unary | 9 | 0x02C | — | — | — | Count set bits; Hamming weight |
| lz | Leading Zeros | unary | 9 | 0x02D | — | — | — | Count leading zeros; CLZ |
| tz | Trailing Zeros | unary | 9 | 0x02E | — | — | — | Count trailing zeros; CTZ |
| ms | Most Significant Bit | unary | 9 | 0x02F | — | — | — | Position of MSB; ⌊log₂ a⌋ |
| bt | Bit Test | binary | 9 | 0x030 | — | — | — | (a\>\>n)&1; test bit n |
| bs | Bit Set | binary | 9 | 0x031 | — | bc | — | a|(1\<\<n); set bit n |
| bc | Bit Clear | binary | 9 | 0x032 | — | bs | — | a&\~(1\<\<n); clear bit n |
| bf | Bit Flip | binary | 9 | 0x033 | ✓ | bf | — | a⊕(1\<\<n); self-inverse |
| by | Byte Swap | unary | 9 | 0x034 | ✓ | by | — | Reverse byte order; self-inverse; endian swap |
| bp | Bit Permute | binary | 9 | 0x035 | — | — | — | Permute bits by index vector |
| bx | Bit Extract | ternary | 9 | 0x036 | — | — | — | Extract bits \[hi:lo\] |
| bi | Bit Insert | ternary | 9 | 0x037 | — | — | — | Insert bits at \[hi:lo\] |
| bg | Byte Gather | binary | 9 | 0x038 | — | — | — | Gather non-contiguous bytes; PSHUFB analog |

## **Boolean  ·  8-bit  ·  0x040–0x04D**

Boolean primitives produce 1-bit results for conditional chains, filter operations, and branch predictor state machines.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| eq | Equal | binary | 8 | 0x040 | — | — | — | a==b → {0,1} |
| ne | Not Equal | binary | 8 | 0x041 | — | — | — | a≠b → {0,1} |
| lt | Less Than | binary | 8 | 0x042 | — | gt | — | a\<b → {0,1} |
| le | Less or Equal | binary | 8 | 0x043 | — | ge | — | a≤b → {0,1} |
| gt | Greater Than | binary | 8 | 0x044 | — | lt | — | a\>b → {0,1} |
| ge | Greater or Equal | binary | 8 | 0x045 | — | le | — | a≥b → {0,1} |
| ln | Logical AND | binary | 8 | 0x046 | — | — | 1 | a∧b; short-circuit |
| lo2 | Logical OR | binary | 8 | 0x047 | — | — | 0 | a∨b; short-circuit |
| lx | Logical XOR | binary | 8 | 0x048 | ✓ | lx | 0 | a⊕b on booleans; self-inverse |
| ln2 | Logical NOT | unary | 8 | 0x049 | ✓ | ln2 | — | ¬a; self-inverse |
| if2 | Conditional | ternary | 8 | 0x04A | — | — | — | c?a:b; branch-free via mask |
| al | All | variadic | 8 | 0x04B | — | — | 1 | ∀i: aᵢ=1; reduction AND |
| ay | Any | variadic | 8 | 0x04C | — | — | 0 | ∃i: aᵢ=1; reduction OR |
| nn | None | variadic | 8 | 0x04D | — | — | — | ∀i: aᵢ=0; reduction NOR |

## **Control  ·  9-bit  ·  0x060–0x072**

Control flow encodes the structural topology of a computation. lo (loop) and yx (Y-combinator) use the run-counter as a depth coordinate — navigation cost is O(k) regardless of depth value.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| jp | Jump | unary | 9 | 0x060 | — | — | — | Unconditional branch to address |
| jz | Jump If Zero | binary | 9 | 0x061 | — | — | — | Branch if a==0 |
| jn | Jump If Nonzero | binary | 9 | 0x062 | — | — | — | Branch if a≠0 |
| jl | Jump If Less | ternary | 9 | 0x063 | — | — | — | Branch if a\<b |
| jg | Jump If Greater | ternary | 9 | 0x064 | — | — | — | Branch if a\>b |
| lo | Loop | binary | 9 | 0x065 | — | — | — | Loop n times; run-counter \= n |
| wh | While | binary | 9 | 0x066 | — | — | — | While condition; run-counter \= max iterations |
| do | Do-While | binary | 9 | 0x067 | — | — | — | Do-while; executes at least once |
| ca | Call | unary | 9 | 0x068 | — | rt | — | Call subroutine; push return address |
| rt | Return | unary | 9 | 0x069 | — | ca | — | Return from call; pop return address |
| tc | Tail Call | unary | 9 | 0x06A | — | — | — | Tail-call optimization; no stack growth |
| rx | Return Value | unary | 9 | 0x06B | — | — | — | Return with value |
| yx | Y-Combinator | unary | 9 | 0x06C | — | — | — | Fixed-point combinator; recursive depth \= run-counter |
| hl | Halt | nullary | 9 | 0x06D | — | — | — | Terminate execution |
| nop | No-Op | nullary | 9 | 0x06E | — | — | — | No operation; identity element of chains |
| sw | Switch | binary | 9 | 0x06F | — | — | — | Multi-way branch on value |
| co | Coroutine | binary | 9 | 0x070 | — | — | — | Cooperative multitasking; yield/resume |
| ex2 | Exception | unary | 9 | 0x071 | — | — | — | Raise exception signal |
| eh | Exception Handle | binary | 9 | 0x072 | — | — | — | Catch and handle exception |

## **Memory  ·  8-bit  ·  0x080–0x08B**

Memory primitives are the interface between the codon chain and the generative address space. fe3 (fetch-execute) is the core self-referential primitive — it fetches from the virtual layer address space and executes the result.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| ld | Load | unary | 8 | 0x080 | — | st | — | Load value from address |
| st | Store | binary | 8 | 0x081 | — | ld | — | Store value to address |
| mv | Move | binary | 8 | 0x082 | — | — | — | Copy from src to dst address |
| sw2 | Swap | binary | 8 | 0x083 | ✓ | sw2 | — | Exchange two values; self-inverse |
| pu | Push | unary | 8 | 0x084 | — | po | — | Push to stack; decrement SP |
| po | Pop | nullary | 8 | 0x085 | — | pu | — | Pop from stack; increment SP |
| pk | Peek | nullary | 8 | 0x086 | — | — | — | Read top of stack without pop |
| al2 | Allocate | unary | 8 | 0x087 | — | fr | — | Allocate n bytes; returns address |
| fr | Free | unary | 8 | 0x088 | — | al2 | — | Free allocated block |
| mc | Memory Copy | ternary | 8 | 0x089 | — | — | — | Bulk copy src→dst, n bytes |
| mz | Memory Zero | binary | 8 | 0x08A | — | — | — | Zero n bytes at address |
| fe3 | Fetch-Execute | binary | 8 | 0x08B | — | — | — | Generative fetch then execute; virtual layer core |

## **Float  ·  8-bit  ·  0x090–0x097**

fma (fused multiply-add) is the single most important float primitive: it is the core gate computation for LSTM, GRU, and all transformer attention variants. A 4-gate LSTM encodes as fma·fma·fma·fma (32 bits total).

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| fa | Float Add | binary | 8 | 0x090 | — | — | 0.0 | IEEE-754 addition |
| fs | Float Sub | binary | 8 | 0x091 | — | — | 0.0 | IEEE-754 subtraction |
| fm | Float Mul | binary | 8 | 0x092 | — | — | 1.0 | IEEE-754 multiplication |
| fd | Float Div | binary | 8 | 0x093 | — | — | 1.0 | IEEE-754 division; b≠0 |
| fma | Fused Mul-Add | ternary | 8 | 0x094 | — | — | — | a·b+c; no intermediate rounding; core LSTM/GRU gate |
| fms | Fused Mul-Sub | ternary | 8 | 0x095 | — | — | — | a·b−c; no intermediate rounding |
| fq | Float Sqrt | unary | 8 | 0x096 | — | — | — | √a; IEEE-754; Newton-Raphson |
| fn2 | Float Neg | unary | 8 | 0x097 | ✓ | fn2 | — | −a; sign bit flip; self-inverse |

## **Higher-Order  ·  8-bit  ·  0x0A0–0x0A7**

Higher-order primitives encode structural operations on functions. co2 (compose) makes pipeline construction explicit. pp (partial apply) encodes curried computations.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| mp | Map | binary | 8 | 0x0A0 | — | — | — | Apply f to each element; run-counter \= sequence length |
| fd2 | Fold Left | ternary | 8 | 0x0A1 | — | — | — | Left fold/reduce; foldl f z xs |
| fu2 | Fold Right | ternary | 8 | 0x0A2 | — | — | — | Right fold; foldr f z xs |
| fi3 | Filter | binary | 8 | 0x0A3 | — | — | — | Keep elements where predicate holds |
| co2 | Compose | binary | 8 | 0x0A4 | — | — | nop | f∘g; function composition; pipeline construction |
| pp | Partial Apply | binary | 8 | 0x0A5 | — | — | — | Curry first argument; reduces arity by 1 |
| cu | Curry | unary | 8 | 0x0A6 | — | — | — | Convert f(a,b) to f(a)(b) |
| fx | Fix / Recurse | unary | 8 | 0x0A7 | — | — | — | Fixed-point; recursive calls encoded as run-counter depth |

## **Meta  ·  8-bit  ·  0x0B0–0x0B5**

Meta primitives operate on the chain itself. cn (chain normalize) is mandatory before hashing for semantic addressability. ck verifies the 256-bit seed checksum.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| to2 | Type Of | unary | 8 | 0x0B0 | — | — | — | Returns type tag of value |
| so2 | Size Of | unary | 8 | 0x0B1 | — | — | — | Returns size in bits of type |
| vf | Verify | binary | 8 | 0x0B2 | — | — | — | Assert condition; halt on failure |
| cn | Chain Normalize | unary | 8 | 0x0B3 | — | — | — | Apply reduction rules; canonicalize chain before hashing |
| cs | Chain Serialize | unary | 8 | 0x0B4 | — | — | — | Serialize chain to bit string |
| ck | Chain Check | unary | 8 | 0x0B5 | — | — | — | Verify checksum against seed byte \[7…0\] |

## **Linear Algebra  ·  8-bit  ·  0x0C0–0x0CB**

mm3 (matrix multiply) is the state transition primitive. ff2 (FFT/NTT) enables exact convolution in ℤ\_p. rs and cr are the RNS/CRT pair — the decomposition and reconstruction step underlying all navigation operations.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| dp2 | Dot Product | binary | 8 | 0x0C0 | — | — | — | wᵀ·x; inner product; projection |
| mm3 | Matrix Multiply | binary | 8 | 0x0C1 | — | mi2 | I | F·x; state transition; O(n³) or Strassen |
| mt3 | Matrix Transpose | unary | 8 | 0x0C2 | ✓ | mt3 | — | Aᵀ; self-inverse on symmetric matrices |
| mi2 | Matrix Inverse | unary | 8 | 0x0C3 | — | mm3 | — | A⁻¹; Gauss-Jordan; O(n³) |
| dt | Determinant | unary | 8 | 0x0C4 | — | — | — | det(A); LU decomposition |
| ev2 | Eigenvalues | unary | 8 | 0x0C5 | — | — | — | Av=λv; QR algorithm or power iteration |
| sv2 | SVD | unary | 8 | 0x0C6 | — | — | — | A=UΣVᵀ; O(mn²) for m≥n |
| tr4 | Trace | unary | 8 | 0x0C7 | — | — | — | Σᵢ aᵢᵢ; sum of diagonal |
| ff2 | FFT / NTT | unary | 8 | 0x0C8 | — | if2b | — | Cooley-Tukey radix-2; ℤ\_p for NTT; O(N log N) |
| if2b | Inverse FFT / INTT | unary | 8 | 0x0C9 | — | ff2 | — | Inverse NTT; multiply by N⁻¹; exact in ℤ\_p |
| cv2 | Convolution | binary | 8 | 0x0CA | — | — | — | f★g; via NTT in ℤ\_p; exact finite field |
| wh2 | Walsh-Hadamard | unary | 8 | 0x0CB | ✓ | wh2 | — | WHT; ±1 butterfly; no multiply; self-inverse |

## **Quaternion  ·  8-bit  ·  0x0D0–0x0DB**

Quaternion primitives encode operations on S³. Navigation between two algorithm coordinates is q(g)·q(f)⁻¹. Isomorphisms between algorithms are short arcs on S³. qnm monitors |q| drift from 1, signaling approach to the coherence depth κ(O).

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| qn2 | Quaternion Norm | unary | 8 | 0x0D0 | — | — | — | |q|=√(w²+x²+y²+z²) |
| qu2 | Quaternion Unit | unary | 8 | 0x0D1 | — | — | — | q/|q|; normalize to S³ |
| qc2 | Quaternion Conjugate | unary | 8 | 0x0D2 | ✓ | qc2 | — | q\*=w−xi−yj−zk; self-inverse |
| qi2 | Quaternion Inverse | unary | 8 | 0x0D3 | — | qm2 | — | q⁻¹=q\*/|q|² |
| qm2 | Quaternion Multiply | binary | 8 | 0x0D4 | — | qi2 | (1,0,0,0) | Hamilton product; non-commutative |
| qa2 | Quaternion Add | binary | 8 | 0x0D5 | — | — | (0,0,0,0) | Component-wise addition |
| qs2 | SLERP | ternary | 8 | 0x0D6 | — | — | — | Spherical linear interp on S³; geodesic; shortest arc |
| qr2 | Quaternion Rotate | binary | 8 | 0x0D7 | — | — | — | Rotate vector v by q: v′=qvq\* |
| qe2 | Quaternion Exp | unary | 8 | 0x0D8 | — | ql2 | — | exp(q) in ℍ |
| ql2 | Quaternion Log | unary | 8 | 0x0D9 | — | qe2 | — | log(q) in ℍ |
| qv2 | Quaternion Vector | binary | 8 | 0x0DA | — | — | — | Sandwich product full: qvq\* |
| qnm | Quaternion Norm Monitor | unary | 8 | 0x0DB | — | — | — | Monitor |q| for drift from 1; detects κ(O) approach |

## **Crypto  ·  8-bit  ·  0x0E0–0x0E7**

h2 (SHA-256) produces σ(f) from the execution trace or symbolic chain. f4 (Feistel-4) is the generative fetch primitive. rs and cr are the RNS/CRT split and merge over the Goldilocks and Mersenne-63 primes.

| Codon | Primitive | Arity | Bits | Hex | Self-Inv | Inv-Partner | Identity | Notes |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| h2 | SHA-256 | unary | 8 | 0x0E0 | — | — | — | Full SHA-256; 64 rounds; H("")=e3b0c4… |
| h5 | SHA-512 | unary | 8 | 0x0E1 | — | — | — | Full SHA-512; 80 rounds; 512-bit digest |
| fe2 | Feistel Round | binary | 8 | 0x0E2 | — | — | — | Single Feistel round F(L,R,K) |
| f4 | Feistel-4 | binary | 8 | 0x0E3 | — | — | — | G(s,a)=Feistel₄(s⊕a); generative fetch; core navigation |
| rs | RNS Decompose | unary | 8 | 0x0E4 | — | cr | — | φ(x)=(x mod M₁, x mod M₂); M₁=Goldilocks, M₂=Mersenne-63 |
| cr | CRT Reconstruct | binary | 8 | 0x0E5 | — | rs | — | x←(r₁,r₂) → full value; O(k); Garner's algorithm |
| xo | XOR Cipher | binary | 8 | 0x0E6 | ✓ | xo | — | Stream cipher step; key⊕plaintext; self-inverse |
| ae2 | AES-256-GCM | binary | 8 | 0x0E7 | — | — | — | AES-256-GCM; authenticated encryption |

# **Part IV — Usage Guide**

## **4.1  Installation and Import**

The sinecache package is a single directory containing five modules. No external dependencies beyond the Python standard library.

from sinecache import SineSignal, SignalCache, CodonCompiler, cached

from sinecache import CodonCompiler, normalize, pack\_chain, sigma

from sinecache import rns\_decompose, crt\_reconstruct, generative\_fetch

from sinecache import REGISTRY, NAMED\_CHAINS, lookup, chain\_bit\_count

from sinecache import Seed, build\_seed

## **4.2  Core Usage Patterns**

### **Pattern 1 — Drop-in memoization decorator**

The simplest entry point. Zero configuration. Any function decorated with @cached gets a signal-addressed LRU cache automatically.

from sinecache import cached

@cached

def expensive(x):

    return x \*\* 2

result \= expensive(42)      \# computed and cached

result \= expensive(42)      \# hot-tier hit, O(1)

### **Pattern 2 — SignalCache with factory functions**

Factory functions are the key to removing the memory wall. When a hot-tier entry is evicted by LRU pressure, its signal address is retained in the cold tier. On a cold hit, the factory recomputes the value. Eviction is not loss — it is demotion to a mathematically navigable coordinate.

from sinecache import SignalCache

cache \= SignalCache(hot\_capacity=256)

def compute(key):

    \# expensive computation

    return result

cache.put('my\_key', compute('my\_key'), factory=compute)

\# Hot hit:  O(1), value in memory

\# Cold hit: factory(key) called, result promoted to hot

result \= cache.get('my\_key')

\# Always returns a value — never asks 'is this in memory?'

result \= cache.get\_or\_compute('my\_key', factory=compute)

### **Pattern 3 — CodonCompiler as address engine**

Replace the default Feistel cipher with a CodonCompiler to gain algorithm-addressed caching. Any codon chain or named algorithm becomes a first-class cache key.

from sinecache import SignalCache, CodonCompiler

cc    \= CodonCompiler(key=b'my-domain-key')

cache \= SignalCache(hot\_capacity=512, cipher=cc)

\# Algorithm name as key

cache.put('KalmanPredict', result, factory=run\_kalman)

\# Inspect the signal at that algorithm's address

addr  \= cache.address\_of('KalmanPredict')

chars \= cache.signal\_chars\_at('KalmanPredict', length=12)

### **Pattern 4 — Compiling a chain directly**

Use CodonCompiler.compile() or report() to inspect the full compilation pipeline for any codon chain or named algorithm.

from sinecache import CodonCompiler

cc \= CodonCompiler()

\# Compile a chain

addr \= cc.compile(\['h2', 'xa', 'h2'\])      \# HMAC chain

\# Full compilation report — every intermediate value

r \= cc.report(\['VirtualFetch'\])

print(r\['sigma\_f'\])      \# σ(f) \= H₆₄(packed\_chain)

print(r\['G\_fetch'\])      \# G \= Feistel₄(σ ⊕ x)

print(r\['address'\])      \# final signal address

print(r\['seed\_valid'\])   \# 256-bit seed checksum ✓

### **Pattern 5 — Registry-free general encoding**

Use GeneralEncoder for operations not in any registry. Any operation described by its algebraic properties gets a stable, reproducible address.

from meta\_encoder import GeneralEncoder, OperationSchema

enc \= GeneralEncoder()

\# Describe an operation by its properties alone

relu \= OperationSchema(

    category   \= 'float',

    arity      \= 'unary',

    bits       \= 8,

    self\_inv   \= False,

    local\_rank \= 0,

)

addr \= enc.address\_of(relu)    \# stable across all calls

\# Extend the 300-codon registry without modifying the encoder

\# The address is a property of the operation, not of the table

## **4.3  Signal Lifetime and the Context Manager**

The signal is the address space. When the signal is inactive, addresses cannot be assigned. The context manager enforces this as a first-class lifecycle contract.

with SignalCache(hot\_capacity=512) as cache:

    cache.put('key', value, factory=fn)

    result \= cache.get\_or\_compute('key', factory=fn)

    \# signal is ACTIVE — addresses exist

\# signal is INACTIVE — address space is closed

\# All addresses assigned during the context are released

## **4.4  Extending to a 300-Codon Registry**

The minimum extension to support an arbitrary registry size is to provide category, arity, bits, self\_inv, inv\_partner, and local\_rank for each entry. No hex\_ids. No hardcoded table. The address is derived from the properties.

from meta\_encoder import OperationSchema, GeneralEncoder

MY\_300\_REGISTRY \= \[

    \# name,             category,    arity,    bits, self\_inv, inv, rank

    ('tensor\_contract', 'linalg',   'binary',   8,  False,  None,  0),

    ('galois\_mul',      'crypto',   'binary',   8,  False,  'galois\_inv', 0),

    ('galois\_inv',      'crypto',   'unary',    8,  True,   'galois\_mul', 0),

    ('relu',            'float',    'unary',    8,  False,  None,  0),

    ('softplus',        'float',    'unary',    8,  False,  None,  1), \# local\_rank=1

    \# ... 295 more

\]

enc \= GeneralEncoder()

addresses \= {

    name: enc.address\_of(OperationSchema(cat, arity, bits, si, inv))

    for name, cat, arity, bits, si, inv, \_ in MY\_300\_REGISTRY

}

**Note**  relu and softplus collide without local\_rank — they are algebraically identical (float/unary/8b/not-self-inv). Assign local\_rank=1 to softplus. This is the system telling you they share a structural identity; local\_rank is a semantic tiebreaker, not a workaround.

## **4.5  Depth as Coordinate**

The run-counter is not a loop count. It is a coordinate. Navigating to depth D=10⁶ costs the same O(k) as depth D=1 — the counter is embedded in the 256-bit seed as an axis, not an iteration variable.

cc \= CodonCompiler()

\# These are different addresses — different depths in function space

addr\_d1  \= cc.compile(\['KalmanPredict'\], t=1)

addr\_d6  \= cc.compile(\['KalmanPredict'\], t=1\_000\_000)

\# Cost of computing addr\_d6 \== cost of computing addr\_d1

\# No loop, no iteration — it is a coordinate change

## **4.6  Chain Reduction Rules Reference**

All self-inverse pairs that cancel when adjacent in a chain:

xa·xa   → \[\]    mt3·mt3 → \[\]    qc2·qc2 → \[\]    by·by → \[\]

nt·nt   → \[\]    ng·ng   → \[\]    rc·rc   → \[\]    sw2·sw2 → \[\]

bf·bf   → \[\]    wh2·wh2 → \[\]    xo·xo   → \[\]    fn2·fn2 → \[\]

lx·lx   → \[\]    ln2·ln2 → \[\]

Commutative codons (reordering does not change address):

ad  mu  xa  an  or  nd  nr  dp2  mn  mx  eq  ne  lx

Non-commutative chains (order must be preserved):

mm3  qm2  fe2  rl·rr  cv2  ca·rt  co2

# **Part V — Named Algorithm Chains**

Named chains are complete algorithm encodings as single addressable units. The run-counter field encodes the algorithm-specific depth or iteration parameter. All chains fit within the 64-bit codon field.

## **5.1  Navigation and Core Chains**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| VirtualFetch | xa · rs · f4 · cr | 33b | — | G(s,a): seed⊕addr→RNS→Feistel₄→CRT; core navigation |
| AlgoSeed | h2 · mo | 17b | — | σ(f)=H₆₄(τ(f)); 64-bit address from chain |
| NavSeed | xa · xa · xa | 27b→9b | — | s=σ⊕G⊕x⊕t; three-XOR; reduces to single xa |
| Navigate | xa · rs · f4 · cr · qr2 | 41b | — | Full Level-2 navigation with quaternion rotation |
| Observe | qm2 · qr2 · qc2 | 24b | — | Sandwich product: apply orientation qvq\* |
| SLERP | qs2 | 8b | — | Spherical linear interp; S³ shortest arc |
| LERP | ad · mu | 18b | — | (1−t)a+tb; linear; not unit-preserving |
| NLERP | ad · mu · qn2 · dv | 35b | — | Normalize LERP result; faster than SLERP |
| Full Compiler | h2 · mo · xa · rs · f4 · cr · xa | 59b | — | AlgoSeed ∘ VirtualFetch ∘ NavSeed XOR |

## **5.2  Statistical and Mathematical**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| Mean | ad · dv | 18b | — | Σxᵢ/n; running or batch |
| Variance | su · sq · ad · dv | 36b | — | E\[(X−μ)²\]; Welford for streaming |
| StdDev | su · sq · ad · dv · sr | 45b | — | σ=√Var(X) |
| Softmax | fb · ad · dv | 27b | — | eˣⁱ/Σeˣʲ; log-sum-exp stable |
| CrossEntropy | ln · mu · ng · ad | 35b | — | −Σpᵢ·log(qᵢ) |
| KLDivergence | dv · ln · mu · ad | 35b | — | Σp·log(p/q); forward KL |
| WalshHadamard | xa · ad | 18b | — | WHT; ±1 butterfly; no multiply |
| FFT | ff2 | 8b | — | Cooley-Tukey radix-2; O(N log N) |
| NTT | ff2 · mo | 17b | — | NTT in ℤ\_p; ω is primitive N-th root |
| InvNTT | if2b · mo | 17b | — | Inverse NTT; exact; multiply by N⁻¹ |
| Convolution | cv2 · ff2 · mu · if2b | 33b | — | NTT-based convolution; exact finite field |

## **5.3  Cryptographic**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| SHA256Hash | h2 | 8b | — | Full SHA-256; 64 rounds; 256-bit digest |
| Feistel4 | f4 | 8b | — | 4-round Feistel; G(s,a)=Feistel₄(s⊕a) |
| HMAC | h2 · xa · h2 | 25b | — | HMAC-SHA256; inner and outer pad |

## **5.4  Linear Algebra and Control**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| MatMul | mm3 | 8b | state dim n | Matrix multiply F·x; state transition |
| LeastSquares | sv2 · mi2 · mt3 | 24b | — | min‖Ax−b‖₂ via SVD |
| KalmanPredict | mm3 · mt3 · ad | 25b | state dim n | x̂⁻=Fx̂; P⁻=FPFᵀ+Q |
| KalmanUpdate | mm3 · mi2 · su · ad | 34b | state dim n | K=P⁻Hᵀ(HP⁻Hᵀ+R)⁻¹; x̂=x̂⁻+K·ε |
| KalmanFilter | mm3 · mt3 · ad · mm3 · dp2 · mm3 · mi2 · su · ad · st | — | state dim n | Full predict+update cycle |
| PID | su · mu · ad · su · mu · ad · su · st | — | Kp,Ki,Kd | P+I+D terms; integration via ad loop |
| RLS | mm3 · mi2 · mt3 · dp2 · mm3 · mi2 · su · ad · st | — | forgetting λ | Recursive least squares; ≅ Kalman innovation |

## **5.5  Time Series**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| AR(p) | lo · ld · mu · ad · dp2 · su · mu · ad · st | — | p (AR order) | x̂\_t=Σφᵢx\_{t-i} |
| MA(q) | lo · ld · mu · ad · dp2 · su · mu · ad · st | — | q (MA order) | x̂\_t=Σθᵢε\_{t-i} |
| EMA | mu · su · mu · ad · mu · su · mu · ad · st | — | α (smoothing) | S\_t=α·x\_t+(1−α)·S\_{t-1}; ≅ OU drift step |
| GARCH(p,q) | pw · mu · ad · pw · mu · ad · mu · ad · su · pw · mu · ad · st | — | max(p,q) | Volatility; pw=squared residuals |

## **5.6  Neural Forecasting**

| Algorithm | Codon Chain | Bits | Run-Counter | Notes |
| :---- | :---- | :---- | :---- | :---- |
| LSTM | fma · rc · fma · fma · rc · fma · su · mu · ad · st | — | hidden dim h | 4 gates: input, forget, cell, output |
| GRU | fma · rc · fma · fma · rc · fma · su · mu · ad · st | — | hidden dim h | 2 gates: reset, update |
| TransformerAttn | mm3 · dp2 · dv · ff2 · fm · mm3 · dp2 · su · fma · st | — | heads h | QKᵀ/√d → softmax → V |
| Mamba (SSM) | sl · xa · mm3 · mm3 · dp2 · su · fma · st | — | state dim d | Selective state space; sl for sequence scan |
| WaveNet | cv2 · rc · mu · dp2 · su · mu · ad · st | — | receptive field | Dilated causal convolution |

# **Appendix — Isomorphisms and Design Notes**

## **A.1  Key Isomorphisms**

Isomorphisms define navigable bridges between representations. Short geodesics on S³ connect structurally similar algorithms.

| Tag | Domain A | Domain B | Dir | Notes |
| :---- | :---- | :---- | ----- | :---- |
| im | Value x | Residue (r₁,r₂) | ↔ | RNS/CRT split/merge; exact inverse; O(k) |
| in | Forward (L,R) | Reverse (L₀,R₀) | ↔ | Feistel invertibility; XOR structure guarantees inversion |
| io | Time domain | Frequency domain ℤ\_p | ↔ | NTT ↔ INTT; exact; no float drift |
| ip | Unit quaternion | SO(3) rotation | → | v′=qvq\*; 2-to-1 double cover (±q same rotation) |
| ir | Algorithm trace τ | 64-bit seed σ | → | σ=H₆₄(τ); deterministic; collision-resistant |
| it | f(x) call | Virtual layer lookup | ≅ | f(x)=Observe(Navigate(φ(σ(f)⊕x))); O(k) navigate |
| iu | Timestep t | Quaternion k-axis | ≅ | Temporal evolution \= rotation on S³ |
| iv | Kolmogorov κ(O) | Quaternion norm drift | ≅ | Approaching κ(O) ⟺ |q| drifts from 1 |
| iy | Pointwise multiply | Convolution in time | ↔ | Convolution theorem in ℤ\_p via NTT |
| jb | t∈\[0,1\] | Arc on S³ | ≅ | SLERP \= smooth interp through function space; geodesic of prediction |
| jg | f(g₀) trivial | σ(f) anchor | ≅ | Ground state opens the column dimension; consensus-valid anchor |
| jh | Codon chain (fixed) | Temporal orbit (evolving) | ≅ | Column law is the fixed structure; cells change, law persists |
| ji | Recursion depth D | Run-counter coordinate | ≅ | Deep trees compress to timestamps; O(k) regardless of D |

## **A.2  Design Notes**

### **Why local\_rank?**

The relu/softplus collision in testing is the formal proof that six algebraic fields are insufficient for a dense operation library. local\_rank is the minimum addition: a single integer tiebreaker within a property class. It carries no algebraic meaning — it is a semantic disambiguation tag. The collision itself is informative: it means the two operations are structurally identical from the algebra's perspective and their distinction is purely semantic. Assign local\_rank=0 as default; increment only for collisions.

### **Why the signal?**

The sinusoidal signal is not a metaphor. It is an infinite, deterministic function that exists independently of any allocation. The address space is a property of the signal's existence, not of any data structure. The Feistel cipher is the navigator — it maps any key to a coordinate in the signal. The cache is not a store. It is a hot tier over a navigable cold tier. Eviction is demotion, not deletion.

### **Self-reference and stability**

The compiler is self-describing: every step of the pipeline is a codon chain with its own stable address. The encoder encodes itself. This is not a fixed point in the strict mathematical sense — encoding the encoder's address produces a different address (otherwise addresses would not be injective). Self-consistency means: the same chain always produces the same address, regardless of call order or context. That is the property that matters for caching.

### **The 300-codon case**

A registry of 300 codons is handled identically to the 152-codon registry. The encoder does not need to know the size. Each new codon needs only its six property fields. Collisions (operations with identical properties) are disambiguated by local\_rank. The Goldilocks+Mersenne-63 address space (≈2¹²⁷) is effectively infinite relative to any practical registry size.
