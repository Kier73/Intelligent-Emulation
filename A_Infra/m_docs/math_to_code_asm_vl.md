# Math → Code → Assembly → VL
> Mathematical notation mapped to C/Python, x86 assembly, and Virtual Layer codon.
> Target languages: C / Python · Intel x86-64 · VL v3
> Notation: `r` = register · `m` = memory · `imm` = immediate · `CC` = condition code

---

## Arithmetic

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Addition** | $a + b$ | `a + b` | `ADD rax, rbx` | `ad` `0x001` |
| **Subtraction** | $a - b$ | `a - b` | `SUB rax, rbx` | `su` `0x002` |
| **Multiplication** | $a \times b$ | `a * b` | `IMUL rax, rbx` | `mu` `0x003` |
| **Division** | $a \div b$ | `a / b` | `IDIV rbx` // rax=quot, rdx=rem | `dv` `0x004` |
| **Modulo** | $a \bmod m$ | `a % m` | `IDIV rbx` // remainder in `rdx` | `mo` `0x005` |
| **Power** | $a^b$ | `pow(a, b)` | `FPU: FLD a; FLD b; FYL2X; F2XM1` // via x87 | `pw` `0x006` |
| **Square** | $a^2$ | `a * a` | `IMUL rax, rax` | `sq` `0x007` |
| **Square root** | $\sqrt{a}$ | `math.sqrt(a)` | `SQRTSD xmm0, xmm0` // SSE2 | `sr` `0x008` |
| **Absolute value** | $\|a\|$ | `abs(a)` | `NEG rax; CMOVS rax, rbx` // branchless | `ab` `0x009` |
| **Negation** | $-a$ | `-a` | `NEG rax` | `ng` `0x00A` |
| **Reciprocal** | $a^{-1}$ | `1.0 / a` | `RCPSS xmm0, xmm0` // fast approx | `rc` `0x00B` |
| **Floor** | $\lfloor x \rfloor$ | `math.floor(x)` | `ROUNDSD xmm0, xmm0, 1` // SSE4.1 | `fl` `0x00C` |
| **Ceiling** | $\lceil x \rceil$ | `math.ceil(x)` | `ROUNDSD xmm0, xmm0, 2` // SSE4.1 | `cl` `0x00D` |
| **Round** | $\text{round}(x)$ | `round(x)` | `ROUNDSD xmm0, xmm0, 0` // SSE4.1 | `rn` `0x00E` |
| **Truncate** | $\text{trunc}(x)$ | `int(x)` | `ROUNDSD xmm0, xmm0, 3` // toward zero | `tr` `0x00F` |
| **GCD** | $\gcd(a, b)$ | `math.gcd(a, b)` | loop: `MOV rdx, rax; MOV rax, rbx; XOR rbx, rdx; ...` // Euclidean | `gd` `0x010` |
| **Min** | $\min(a, b)$ | `min(a, b)` | `CMP rax, rbx; CMOVG rax, rbx` | `mn` `0x012` |
| **Max** | $\max(a, b)$ | `max(a, b)` | `CMP rax, rbx; CMOVL rax, rbx` | `mx` `0x013` |
| **Sign** | $\text{sgn}(a)$ | `1 if a>0 else -1 if a<0 else 0` | `SAR rbx, 63; NEG rax; SBB rax, -1` | `sg` `0x014` |
| **Floor division** | $\lfloor a/b \rfloor$ | `a // b` | `IDIV rbx` // quotient in `rax` | `di` `0x016` |
| **Factorial** | $n!$ | `math.factorial(n)` | loop: `IMUL rax, rcx; DEC rcx; JNZ` | `fc` `0x017` |
| **Combination** | $\binom{n}{k}$ | `comb(n, k)` | — // computed via factorial chain | `cb` `0x01D` |
| **Hypotenuse** | $\sqrt{a^2 + b^2}$ | `math.hypot(a, b)` | `MULSD; ADDSD; SQRTSD` | `hy` `0x01E` |
| **Sum** | $\sum_{i=0}^{n} x_i$ | `sum(x)` | loop `ADD` [Sigma ∑](#sigma-∑) | `sm` `0x01C` |

---

## Bitwise

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **XOR** | $a \oplus b$ | `a ^ b` | `XOR rax, rbx` | `xa` `0x020` |
| **AND** | $a \wedge b$ | `a & b` | `AND rax, rbx` | `an` `0x021` |
| **OR** | $a \vee b$ | `a \| b` | `OR rax, rbx` | `or` `0x022` |
| **NOT** | $\neg a$ | `~a` | `NOT rax` | `nt` `0x023` |
| **NAND** | $\neg(a \wedge b)$ | `~(a & b)` | `AND rax, rbx; NOT rax` | `nd` `0x024` |
| **NOR** | $\neg(a \vee b)$ | `~(a \| b)` | `OR rax, rbx; NOT rax` | `nr` `0x025` |
| **XNOR** | $\neg(a \oplus b)$ | `~(a ^ b)` | `XOR rax, rbx; NOT rax` | `xn` `0x026` |
| **AND-NOT** | $a \wedge \neg b$ | `a & ~b` | `ANDN rax, rbx, rcx` // BMI1 | `an` `+` `nt` |
| **Shift left** | $a \ll n$ | `a << n` | `SHL rax, cl` | `sl` `0x027` |
| **Shift right** (logical) | $a \gg n$ | `a >> n` | `SHR rax, cl` | `sh` `0x028` |
| **Shift right** (arithmetic) | $(a \gg n)_{\text{signed}}$ | `a >> n` // signed | `SAR rax, cl` | `sa` `0x029` |
| **Rotate left** | $\text{ROL}(a, n)$ | `(a<<n)\|(a>>(64-n))` | `ROL rax, cl` | `rl` `0x02A` |
| **Rotate right** | $\text{ROR}(a, n)$ | `(a>>n)\|(a<<(64-n))` | `ROR rax, cl` | `rr` `0x02B` |
| **Popcount** | $\text{popcount}(a)$ | `bin(a).count('1')` | `POPCNT rax, rbx` | `pc` `0x02C` |
| **Leading zeros** | $\text{CLZ}(a)$ | `bit_length(a) ^ 63` | `LZCNT rax, rbx` | `lz` `0x02D` |
| **Trailing zeros** | $\text{CTZ}(a)$ | — | `TZCNT rax, rbx` | `tz` `0x02E` |
| **MSB position** | $\lfloor \log_2 a \rfloor$ | `a.bit_length() - 1` | `BSR rax, rbx` | `ms` `0x02F` |
| **Bit test** | $(a \gg n) \& 1$ | `(a >> n) & 1` | `BT rax, rcx` // sets CF | `bt` `0x030` |
| **Bit set** | $a \| (1 \ll n)$ | `a \| (1 << n)` | `BTS rax, rcx` | `bs` `0x031` |
| **Bit clear** | $a \& \neg(1 \ll n)$ | `a & ~(1 << n)` | `BTR rax, rcx` | `bc` `0x032` |
| **Bit flip** | $a \oplus (1 \ll n)$ | `a ^ (1 << n)` | `BTC rax, rcx` | `bf` `0x033` |
| **Byte swap** | $\text{bswap}(a)$ | `int.from_bytes(a.to_bytes(8,'little'),'big')` | `BSWAP rax` | `by` `0x034` |
| **Bit deposit** (scatter) | $\text{PDEP}(a, \text{mask})$ | `_pdep_u64(a, mask)` | `PDEP rax, rbx, rcx` // BMI2 | `bd` `0x039` |
| **Bit extract** (gather) | $\text{PEXT}(a, \text{mask})$ | `_pext_u64(a, mask)` | `PEXT rax, rbx, rcx` // BMI2 | `be` `0x03A` |
| **Bit reverse** | — | `int(f'{a:064b}'[::-1], 2)` | — // no native; use BSWAP + bit shuffle | `bv` `0x03B` |
| **Bitmask (n ones)** | $(1 \ll n) - 1$ | `(1 << n) - 1` | `BZHI rax, imm; DEC rax` // BMI2 | `bm` `0x03C` |
| **Bit zip** (Morton) | $\text{Morton}(a, b)$ | — | `PDEP rax, rax, 0xAAAA...` + `PDEP rbx, rbx, 0x5555...` + `OR` | `bz` `0x03D` |
| **Lowest set bit** | $a \& (-a)$ | `a & -a` | `BLSI rax, rbx` // BMI1 | — |
| **Reset lowest bit** | $a \& (a-1)$ | `a & (a-1)` | `BLSR rax, rbx` // BMI1 | — |
| **Bitfield extract** | $\text{bits}[hi:lo]$ | `(a >> lo) & ((1<<(hi-lo+1))-1)` | `BEXTR rax, rbx, rcx` // BMI1 | `bx` `0x036` |
| **Zero high bits** | $a \& ((1 \ll n)-1)$ | `a & ((1 << n) - 1)` | `BZHI rax, rbx, rcx` // BMI2 | — |
| **CRC-32** | $\text{CRC32}(a, b)$ | `zlib.crc32(data)` | `CRC32 rax, rbx` | `cr4` `0x12E` |

---

## Boolean / Comparison

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Equal** | $a \equiv b$ | `a == b` | `CMP rax, rbx; SETE al` | `eq` `0x040` |
| **Not equal** | $a \neq b$ | `a != b` | `CMP rax, rbx; SETNE al` | `ne` `0x041` |
| **Less than** | $a < b$ | `a < b` | `CMP rax, rbx; SETL al` | `lt` `0x042` |
| **Less or equal** | $a \leq b$ | `a <= b` | `CMP rax, rbx; SETLE al` | `le` `0x043` |
| **Greater than** | $a > b$ | `a > b` | `CMP rax, rbx; SETG al` | `gt` `0x044` |
| **Greater or equal** | $a \geq b$ | `a >= b` | `CMP rax, rbx; SETGE al` | `ge` `0x045` |
| **Logical AND** | $a \wedge b$ (bool) | `a and b` | `TEST rax, rbx; SETNE al` | `ln` `0x046` |
| **Logical OR** | $a \vee b$ (bool) | `a or b` | `OR rax, rbx; SETNE al` | `lo2` `0x047` |
| **Logical NOT** | $\neg a$ (bool) | `not a` | `TEST rax, rax; SETE al` | `ln2` `0x049` |
| **Conditional** | $c \;?\; a : b$ | `a if c else b` | `TEST rcx, rcx; CMOVNZ rax, rbx` // branchless | `if2` `0x04A` |
| **Implication** | $a \Rightarrow b$ | `(not a) or b` | `NOT rax; OR rax, rbx; SETNE al` | `im2` `0x04E` |
| **Biconditional** | $a \Leftrightarrow b$ | `a == b` // on bools | `XOR rax, rbx; SETE al` | `bi2` `0x04F` |
| **All** | $\forall_i a_i$ | `all(a)` | loop `TEST; JZ` break early | `al` `0x04B` |
| **Any** | $\exists_i a_i$ | `any(a)` | loop `TEST; JNZ` break early | `ay` `0x04C` |
| **Range check** | $a \leq x \leq b$ | `a <= x <= b` | `CMP; SETGE; CMP; SETLE; AND` | `le` + `ge` |
| **Clamp** | $\max(a, \min(x, b))$ | `max(a, min(x, b))` | `CMP; CMOVL; CMP; CMOVG` | `mn` + `mx` |

---

## Control Flow

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Unconditional jump** | $\text{goto}\ L$ | — | `JMP label` | `jp` `0x060` |
| **Jump if zero** | $\text{if}\ a=0 \text{ goto}\ L$ | `if a == 0:` | `TEST rax, rax; JZ label` | `jz` `0x061` |
| **Jump if nonzero** | $\text{if}\ a \neq 0 \text{ goto}\ L$ | `if a != 0:` | `TEST rax, rax; JNZ label` | `jn` `0x062` |
| **Jump if less** | $\text{if}\ a < b \text{ goto}\ L$ | `if a < b:` | `CMP rax, rbx; JL label` | `jl` `0x063` |
| **Jump if greater** | $\text{if}\ a > b \text{ goto}\ L$ | `if a > b:` | `CMP rax, rbx; JG label` | `jg` `0x064` |
| **Loop** | $\text{repeat}\ n\ \text{times}$ | `for i in range(n):` | `MOV rcx, n; loop: ...; DEC rcx; JNZ loop` | `lo` `0x065` |
| **While** | $\text{while}\ c$ | `while c:` | `loop: TEST; JZ end; ...; JMP loop` | `wh` `0x066` |
| **Call** | $\text{call}\ f$ | `f()` | `CALL f` // push RIP; jump | `ca` `0x068` |
| **Return** | $\text{return}\ v$ | `return v` | `RET` // pop RIP; jump | `rt` `0x069` |
| **Tail call** | $\text{tailcall}\ f$ | — | `JMP f` // no stack growth | `tc` `0x06A` |
| **Halt** | — | `sys.exit()` | `HLT` | `hl` `0x06D` |
| **No-op** | — | `pass` | `NOP` `0x90` | `nop` `0x06E` |
| **Switch** | $\text{switch}(v)$ | `match v:` | `JMP [table + rax*8]` // jump table | `sw` `0x06F` |
| **Y-combinator** | $Y = \lambda f.(\lambda x. f(x\ x))(\lambda x. f(x\ x))$ | `functools.reduce(...)` | — // depth encoded in run-counter | `yx` `0x06C` |
| **Yield** | $\text{yield}\ v$ | `yield v` | — // coroutine context switch | `yn` `0x077` |
| **Spawn** | $\text{fork}()$ | `threading.Thread(...)` | — // OS call | `sp2` `0x079` |
| **Barrier** | $\text{sync}$ | `threading.Barrier` | `MFENCE` // full memory fence | `sy` `0x07E` |

---

## Memory

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Load** | $r \leftarrow M[a]$ | `x = mem[a]` | `MOV rax, [rbx]` | `ld` `0x080` |
| **Store** | $M[a] \leftarrow v$ | `mem[a] = v` | `MOV [rbx], rax` | `st` `0x081` |
| **Move** | $\text{dst} \leftarrow \text{src}$ | `dst = src` | `MOV rax, rbx` | `mv` `0x082` |
| **Swap** | $a \leftrightarrow b$ | `a, b = b, a` | `XCHG rax, rbx` // atomic spinlock | `sw2` `0x083` |
| **Push** | $\text{stack} \leftarrow v$ | — | `PUSH rax` // `*--RSP = rax` | `pu` `0x084` |
| **Pop** | $v \leftarrow \text{stack}$ | — | `POP rax` // `rax = *RSP++` | `po` `0x085` |
| **Allocate** | $p = \text{alloc}(n)$ | `p = bytearray(n)` | — // `syscall mmap` or `malloc` | `al2` `0x087` |
| **Free** | $\text{free}(p)$ | `del p` | — // `syscall munmap` | `fr` `0x088` |
| **Memory copy** | $\text{dst}[0:n] \leftarrow \text{src}[0:n]$ | `memoryview(dst)[:n] = src[:n]` | `REP MOVSB` // or `MOVSQ` | `mc` `0x089` |
| **Memory zero** | $M[a:a+n] \leftarrow 0$ | `memset(p, 0, n)` | `REP STOSB` // with `XOR rax, rax` | `mz` `0x08A` |
| **Fetch-Execute** | $\text{fetch}(a); \text{exec}$ | — | `CALL [rax]` // indirect call | `fe3` `0x08B` |
| **Memory barrier** | — | — | `MFENCE` / `SFENCE` / `LFENCE` | `mb2` `0x08C` |
| **Prefetch** | $\text{hint}: M[a] \to \text{cache}$ | — | `PREFETCHT0 [rax]` | `ca2` `0x08D` |
| **Non-temporal store** | $M[a] \leftarrow v$ (bypass cache) | — | `MOVNTI [rbx], rax` | — |
| **Atomic CAS** | $\text{if}\ M[a]=\text{exp}\ \text{then}\ M[a]=\text{new}$ | — | `LOCK CMPXCHG [rbx], rcx` | — |

---

## Float / IEEE-754

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Float add** | $a +_{f} b$ | `a + b` // float | `ADDSD xmm0, xmm1` | `fa` `0x090` |
| **Float sub** | $a -_{f} b$ | `a - b` // float | `SUBSD xmm0, xmm1` | `fs` `0x091` |
| **Float mul** | $a \times_{f} b$ | `a * b` // float | `MULSD xmm0, xmm1` | `fm` `0x092` |
| **Float div** | $a \div_{f} b$ | `a / b` // float | `DIVSD xmm0, xmm1` | `fd` `0x093` |
| **Fused mul-add** | $a \cdot b + c$ | `math.fma(a, b, c)` | `VFMADD213SD xmm0, xmm1, xmm2` // AVX/FMA | `fma` `0x094` |
| **Fused mul-sub** | $a \cdot b - c$ | `a*b - c` | `VFMSUB213SD xmm0, xmm1, xmm2` // AVX/FMA | `fms` `0x095` |
| **Float sqrt** | $\sqrt{a}_{f}$ | `math.sqrt(a)` | `SQRTSD xmm0, xmm1` | `fq` `0x096` |
| **Float neg** | $-a_{f}$ | `-a` // float | `XOR xmm0, [sign_bit]` // sign bit flip | `fn2` `0x097` |
| **Float pow** | $x^y_{f}$ | `x ** y` | — // exp(y * log(x)) chain | `fp` `0x098` |
| **IsFinite** | $a \notin \{\text{NaN}, \pm\infty\}$ | `math.isfinite(a)` | `UCOMISD; SETNP; SETNZ; AND` | `fi5` `0x099` |
| **IsNaN** | $a = \text{NaN}$ | `math.isnan(a)` | `UCOMISD xmm0, xmm0; SETP al` // NaN ≠ itself | `fn4` `0x09A` |
| **IsInf** | $a = \pm\infty$ | `math.isinf(a)` | `CMP; SETE` // compare to inf bits | `fi6` `0x09B` |
| **Float floor** | $\lfloor a \rfloor_{f}$ | `math.floor(a)` | `ROUNDSD xmm0, xmm0, 1` // SSE4.1 | `ff3` `0x09C` |
| **Float mod** | $a \bmod_{f} b$ | `math.fmod(a, b)` | `DIVSD; ROUNDSD; MULSD; SUBSD` | `fm5` `0x09E` |

---

## Transcendental

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Natural exponential** | $e^x$ | `math.exp(x)` | `FLDL2E; FMUL; F2XM1; ...` // x87 | `ex4` `0x0F0` |
| **Natural log** | $\ln x$ | `math.log(x)` | `FYL2X` // x87: y·log₂(x), y=ln2 | `lg` `0x0F1` |
| **Log base 2** | $\log_2 x$ | `math.log2(x)` | `FYL2X` // x87: y=1.0 | `lg2` `0x0F2` |
| **Log base 10** | $\log_{10} x$ | `math.log10(x)` | `FYL2X` // x87: y=log10(2) | `lg3` `0x0F3` |
| **Sine** | $\sin x$ | `math.sin(x)` | `FSIN` // x87 | `sn` `0x0F4` |
| **Cosine** | $\cos x$ | `math.cos(x)` | `FCOS` // x87 | `cs2` `0x0F5` |
| **Tangent** | $\tan x$ | `math.tan(x)` | `FPTAN` // x87: pushes 1.0 | `tn` `0x0F6` |
| **Arctangent** | $\arctan x$ | `math.atan(x)` | `FPATAN` // x87: atan2(y, x) | `at` `0x0F7` |
| **Atan2** | $\text{atan2}(y, x)$ | `math.atan2(y, x)` | `FPATAN` // x87: ST(0)=atan2(ST(1), ST(0)) | `at2` `0x0F8` |
| **Hyperbolic sine** | $\sinh x = \frac{e^x - e^{-x}}{2}$ | `math.sinh(x)` | — // ex4 chain | `sh2` `0x0F9` |
| **Hyperbolic cosine** | $\cosh x = \frac{e^x + e^{-x}}{2}$ | `math.cosh(x)` | — // ex4 chain | `ch4` `0x0FA` |
| **Hyperbolic tangent** | $\tanh x$ | `math.tanh(x)` | — // ex4 chain; saturates ±1 | `th` `0x0FB` |
| **Error function** | $\text{erf}(x) = \frac{2}{\sqrt{\pi}}\int_0^x e^{-t^2} dt$ | `math.erf(x)` | — // software | `er` `0x0FC` |
| **Gamma function** | $\Gamma(x)$ | `math.gamma(x)` | — // Lanczos approx | `gm3` `0x0FD` |
| **Riemann zeta** | $\zeta(s)$ | — | — // Euler-Maclaurin | `zt` `0x0FF` |

---

## Linear Algebra

| Meaning | Expression | C / Python (NumPy) | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Dot product** | $\mathbf{a} \cdot \mathbf{b} = \sum_i a_i b_i$ | `np.dot(a, b)` | `VDPPS xmm0, xmm1, xmm2, 0xF1` // SSE4.1 | `dp2` `0x0C0` |
| **Matrix multiply** | $\mathbf{C} = \mathbf{A}\mathbf{B}$ | `A @ B` | `VFMADD213PD` loop // AVX/FMA | `mm3` `0x0C1` |
| **Transpose** | $\mathbf{A}^\top$ | `A.T` | `VUNPCKLPD; VUNPCKHPD; VPERM2F128` | `mt3` `0x0C2` |
| **Matrix inverse** | $\mathbf{A}^{-1}$ | `np.linalg.inv(A)` | — // Gauss-Jordan over blocks | `mi2` `0x0C3` |
| **Determinant** | $\det(\mathbf{A})$ | `np.linalg.det(A)` | — // LU decomp | `dt` `0x0C4` |
| **Eigenvalues** | $\mathbf{A}\mathbf{v} = \lambda\mathbf{v}$ | `np.linalg.eig(A)` | — // QR iteration | `ev2` `0x0C5` |
| **SVD** | $\mathbf{A} = \mathbf{U}\Sigma\mathbf{V}^\top$ | `np.linalg.svd(A)` | — // Golub-Reinsch | `sv2` `0x0C6` |
| **Trace** | $\text{tr}(\mathbf{A}) = \sum_i a_{ii}$ | `np.trace(A)` | loop `ADDSD xmm0, [stride]` | `tr4` `0x0C7` |
| **FFT / NTT** | $\hat{X}_k = \sum_{n=0}^{N-1} x_n e^{-2\pi i kn/N}$ | `np.fft.fft(x)` | — // Cooley-Tukey; SIMD butterfly | `ff2` `0x0C8` |
| **Inverse FFT** | $x_n = \frac{1}{N}\sum_k \hat{X}_k e^{2\pi i kn/N}$ | `np.fft.ifft(x)` | — // + scale by N⁻¹ | `if2b` `0x0C9` |
| **Convolution** | $f \star g$ | `np.convolve(f, g)` | — // via NTT: `ff2·mu·if2b` | `cv2` `0x0CA` |
| **Walsh-Hadamard** | $\hat{f}(S) = \sum_{T} (-1)^{\|S \cap T\|} f(T)$ | — | — // ±1 butterfly; `XOR`+`ADD` only | `wh2` `0x0CB` |
| **Kronecker product** | $\mathbf{A} \otimes \mathbf{B}$ | `np.kron(A, B)` | — // blocked matmul | `kr` `0x0CC` |
| **Outer product** | $\mathbf{v} \otimes \mathbf{w} = \mathbf{v}\mathbf{w}^\top$ | `np.outer(v, w)` | `VDPPS` per row // or scatter | `op` `0x0CD` |
| **LU decompose** | $\mathbf{A} = \mathbf{L}\mathbf{U}$ | `scipy.linalg.lu(A)` | — // partial pivoting | `lu` `0x0CE` |
| **QR decompose** | $\mathbf{A} = \mathbf{Q}\mathbf{R}$ | `np.linalg.qr(A)` | — // Householder | `qrd` `0x0CF` |

---

## Cryptographic / Hashing

| Meaning | Expression | C / Python | x86 (Intel) | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **SHA-256** | $H(m) = \text{SHA256}(m)$ | `hashlib.sha256(m).digest()` | `SHA256RNDS2; SHA256MSG1; SHA256MSG2` // SHA-NI | `h2` `0x0E0` |
| **SHA-512** | $H(m) = \text{SHA512}(m)$ | `hashlib.sha512(m).digest()` | — // software 80-round | `h5` `0x0E1` |
| **Feistel round** | $F(L, R, K)$ | — | `XOR rax, rbx; ADD rax, rcx; ROL rax, 8` | `fe2` `0x0E2` |
| **Feistel-4** | $G(s, a) = \text{Feistel}_4(s \oplus a)$ | — // core VL primitive | 4× `XOR; ADD; ROL` | `f4` `0x0E3` |
| **RNS decompose** | $\varphi(x) = (x \bmod m_1,\ x \bmod m_2)$ | `(x % m1, x % m2)` | `MOV rcx, rax; IDIV m1; ...` | `rs` `0x0E4` |
| **CRT reconstruct** | $x \leftarrow (r_1, r_2)$ | `crt([r1,r2],[m1,m2])` | — // Garner's algorithm | `cr` `0x0E5` |
| **XOR cipher** | $c = k \oplus m$ | `bytes(a^b for a,b in zip(key,msg))` | `XOR rax, rbx` // stream step | `xo` `0x0E6` |
| **AES-256-GCM** | — | `Cipher(AES(key), GCM(iv))` | `AESENC; AESENCLAST; PCLMULQDQ` // AES-NI | `ae2` `0x0E7` |
| **SHA-3 / Keccak** | $H(m) = \text{Keccak256}(m)$ | `hashlib.sha3_256(m)` | — // 24 Keccak rounds | `h3` `0x0E8` |
| **BLAKE3** | $H(m) = \text{BLAKE3}(m)$ | `blake3.blake3(m).digest()` | — // tree-mode; SIMD-parallel | `hb` `0x0E9` |
| **ChaCha20** | — | `ChaCha20(key, nonce)` | — // 20-round ARX cipher | `ch3` `0x0EB` |
| **EC scalar multiply** | $k \cdot P$ | `cryptography` + Curve25519 | — // Montgomery ladder | `ec2` `0x0ED` |
| **Commitment** | $C = H(\text{value} \| \text{nonce})$ | `sha256(value + nonce)` | `SHA256RNDS2` // SHA-NI | `cm4` `0x0EF` |

---

## Probabilistic

| Meaning | Expression | C / Python | x86 | VL Codon |
|:---:|:---:|:---:|:---:|:---:|
| **Shannon entropy** | $H(X) = -\sum_i p_i \log_2 p_i$ | `scipy.stats.entropy(p, base=2)` | — // loop `FYL2X` | `en2` `0x113` |
| **KL divergence** | $D_{\text{KL}}(P \| Q) = \sum_i p_i \log \frac{p_i}{q_i}$ | `scipy.special.kl_div(p, q).sum()` | — | `kl3` `0x115` |
| **Softmax** | $y_i = \frac{e^{x_i}}{\sum_j e^{x_j}}$ | `scipy.special.softmax(x)` | — // `VEXPPS + HADDPS + VDIVPS` | `sm2` `0x117` |
| **Normal PDF** | $\mathcal{N}(\mu, \sigma^2)$ | `scipy.stats.norm(mu, sigma).pdf(x)` | — | `gn2` `0x11B` |
| **Sample** | $x \sim P$ | `np.random.choice(xs, p=ps)` | — // CDF inversion | `sp3` `0x11A` |

---

## VL Seed / Address Protocol (Quick Reference)

| Field | Bits | Content | Assembled via |
|:---:|:---:|:---:|:---:|
| **Algorithm Codon Chain** | [255…192] | Packed codon symbols MSB-first | `cs` (chain serialize) |
| **Input / State Register** | [191…128] | $\sigma(f) \oplus G \oplus x \oplus t$ | `xa · xa · xa · xa` |
| **Run Counter / Timestamp** | [127…96] | Depth D (coordinate, not loop count) | set directly |
| **Nonce / Salt** | [95…64] | Domain separator | `rd` (RDRAND) |
| **Quaternion k-component** | [63…32] | Temporal axis $t \in S^3$ | `qm2` chain |
| **Protocol Version** | [31…16] | `0x0300` (v3) | const |
| **Flags** | [15…8] | Reserved `0x00` | const |
| **Checksum** | [7…0] | XOR of bytes [255…8] | `ck` verify |

---

## Examples

---

#### Sigma ∑
Used whenever a paper sums over a dataset — loss, attention scores, normalizers. In VL, the run-counter encodes $n$; the loop body is one codon step, not a runtime iteration.

$$\sum_{i=0}^{n} x_i$$

```c
// v1 — explicit loop (mirrors notation)
float sum = 0.0f;
for (int i = 0; i <= n; i++) {
    sum += x[i];          // ad per step
}
```

```asm
; x86-64 — scalar
xorps    xmm0, xmm0       ; sum = 0.0
xor      ecx, ecx         ; i = 0
.loop:
    addss    xmm0, [rbx + rcx*4]  ; sum += x[i]
    inc      ecx
    cmp      ecx, edi             ; edi = n
    jle      .loop

; x86-64 — vectorized (4 floats/cycle with SSE)
xorps    xmm0, xmm0
.vloop:
    addps    xmm0, [rbx + rcx*4]  ; 4 elements at once
    add      rcx, 4
    cmp      rcx, rdi
    jl       .vloop
; horizontal add: HADDPS twice
```

```
VL:  lo · ld · ad            ; run-counter = n
     0x065 · 0x080 · 0x001   ; 9 + 8 + 9 = 26 bits
```

---

#### Dot Product ·
Core of every linear prediction: $\hat{y} = \mathbf{w}^\top \mathbf{x}$. A single VL codon (`dp2`) collapses the entire loop-multiply-accumulate pattern.

$$\mathbf{a} \cdot \mathbf{b} = \sum_{i=0}^{n} a_i b_i$$

```c
// v1 — explicit
float dot = 0.0f;
for (int i = 0; i < n; i++) {
    dot += a[i] * b[i];   // fma(a[i], b[i], dot)
}
```

```c
// v2 — idiomatic NumPy
dot = np.dot(a, b)        // one call
```

```asm
; x86-64 SSE4.1 — 4-wide packed float
xorps    xmm0, xmm0
.loop:
    movaps   xmm1, [rax + rcx*4]   ; load 4 floats of a
    mulps    xmm1, [rbx + rcx*4]   ; a[i..i+3] * b[i..i+3]
    addps    xmm0, xmm1            ; accumulate
    add      rcx, 4
    cmp      rcx, rdi
    jl       .loop
HADDPS   xmm0, xmm0               ; horizontal sum
HADDPS   xmm0, xmm0
```

```
VL:  dp2          ; single codon
     0x0C0        ; 8 bits
```

---

#### Fused Multiply-Add (FMA)
The single most critical float gate. A 4-gate LSTM is literally `fma·fma·fma·fma` (32 bits in VL). Without FMA, intermediate rounding corrupts the accumulation.

$$a \cdot b + c$$

```c
// v1 — unfused (two roundings, loses precision)
float result = a * b + c;

// v2 — fused (one rounding, IEEE-754 exact)
#include <math.h>
float result = fmaf(a, b, c);  // or fma() for double
```

```asm
; x86-64 AVX/FMA
; dest = dest * src1 + src2 (213 variant)
VFMADD213SS  xmm0, xmm1, xmm2    ; xmm0 = xmm0*xmm1 + xmm2
; dest = src1 * src2 + dest (132 variant — accumulate into dest)
VFMADD132SS  xmm0, xmm2, xmm1    ; xmm0 = xmm0*xmm1 + xmm2
```

```
VL:  fma          ; ternary: (a, b, c) → a·b+c
     0x094        ; 8 bits; core gate for LSTM/GRU/transformer
```

---

#### Feistel-4 (VL Core Navigation)
The generative fetch primitive. Given seed $s$ and address $a$, produces the deterministic value at that coordinate in the virtual address space. `xa` (XOR) is the entry gate.

$$G(s, a) = \text{Feistel}_4(s \oplus a)$$

```c
// One round of Feistel
uint64_t feistel_round(uint64_t L, uint64_t R, uint64_t K) {
    return R ^ (L + K + ROL64(L * K, 17));
}

// 4-round Feistel for G(s, a)
uint64_t feistel4(uint64_t s, uint64_t a) {
    uint64_t L = s ^ a;      // xa: XOR compose
    uint64_t R = s;
    for (int i = 0; i < 4; i++) {
        uint64_t newL = R;
        R = feistel_round(L, R, round_keys[i]);
        L = newL;
    }
    return L ^ R;
}
```

```asm
; x86-64 — one Feistel round core
; Input: rax = L, rbx = R, rcx = K
mov    rdx, rax           ; rdx = L
imul   rdx, rcx           ; rdx = L * K
rol    rdx, 17            ; ROL(L*K, 17)
add    rax, rcx           ; L + K
add    rax, rdx           ; L + K + ROL(L*K, 17)
xor    rbx, rax           ; R ^= f(L, K)  → new R
; swap L, R for next round
```

```
VL:  xa · rs · f4 · cr         ; full navigation chain (VirtualFetch)
     0x020 · 0x0E4 · 0x0E3 · 0x0E5  ; 9+8+8+8 = 33 bits
```

---

#### Sigmoid (Activation Function)
The S-curve gate. Derivable as a chain over existing arithmetic primitives; no dedicated codon needed.

$$\sigma(x) = \frac{1}{1 + e^{-x}}$$

```c
// v1 — direct
float sigmoid(float x) {
    return 1.0f / (1.0f + expf(-x));
}

// v2 — via tanh identity (numerically symmetric)
float sigmoid_tanh(float x) {
    return 0.5f + 0.5f * tanhf(x * 0.5f);
}
```

```asm
; x86-64 with x87 FPU
; Input: ST(0) = x
FCHS                     ; ST(0) = -x
FLDL2E                   ; push log2(e)
FMUL                     ; -x * log2(e)
F2XM1                    ; 2^(-x*log2e) - 1
FLD1                     ; push 1.0
FADD                     ; e^(-x)
FLD1                     ; push 1.0
FADD                     ; 1 + e^(-x)
FLD1                     ; push 1.0
FDIVR                    ; 1 / (1 + e^(-x))
```

```
VL:  ng · ex4 · ad · rc        ; chain: -x → e^(-x) → 1+e^(-x) → reciprocal
     0x00A · 0x0F0 · 0x001 · 0x00B  ; 9+8+9+9 = 35 bits
```

---

#### Kalman Predict–Update
The isomorphism `jj` in the VL registry: Bayes update and Kalman correct are the **same codon chain** on different parameter spaces. The chain is `mm3·mt3·ad` (predict) then `mm3·mi2·su·ad` (update).

$$
\hat{\mathbf{x}}^- = \mathbf{F}\hat{\mathbf{x}}, \quad
\mathbf{P}^- = \mathbf{F}\mathbf{P}\mathbf{F}^\top + \mathbf{Q}
$$

$$
\mathbf{K} = \mathbf{P}^- \mathbf{H}^\top (\mathbf{H}\mathbf{P}^-\mathbf{H}^\top + \mathbf{R})^{-1}, \quad
\hat{\mathbf{x}} = \hat{\mathbf{x}}^- + \mathbf{K}\boldsymbol{\varepsilon}
$$

```python
# Kalman predict
x_pred = F @ x                     # mm3
P_pred = F @ P @ F.T + Q           # mm3 · mt3 · ad

# Kalman update
epsilon = z - H @ x_pred           # su (innovation)
S = H @ P_pred @ H.T + R           # mm3 · mt3 · ad
K = P_pred @ H.T @ np.linalg.inv(S)  # mm3 · mi2
x = x_pred + K @ epsilon           # mu · ad
P = (I - K @ H) @ P_pred           # mm3 · su · mm3
```

```
VL Predict:  mm3 · mt3 · ad      ; F·x ; F·P·Fᵀ+Q
             0x0C1·0x0C2·0x001   ; 8+8+9 = 25 bits; run-counter = state dim n

VL Update:   mm3 · mi2 · su · ad ; K ; ε ; x̂
             0x0C1·0x0C3·0x002·0x001 ; 8+8+9+9 = 34 bits
```

---

#### Softmax
Output layer of every neural classifier. The VL codon `sm2` collapses the entire chain — exp, sum, divide — into one primitive. This is the same pattern as the table entry `Softmax` in Named Algorithm Codon Chains.

$$y_i = \frac{e^{x_i}}{\sum_{j=1}^{n} e^{x_j}}$$

```c
// v1 — naive (overflow on large x)
void softmax(float x[], float y[], int n) {
    float sum = 0.0f;
    for (int j = 0; j < n; j++) sum += expf(x[j]);
    for (int i = 0; i < n; i++) y[i] = expf(x[i]) / sum;
}

// v2 — numerically stable (log-sum-exp trick)
void softmax_stable(float x[], float y[], int n) {
    float max_x = x[0];
    for (int i = 1; i < n; i++) if (x[i] > max_x) max_x = x[i];
    float sum = 0.0f;
    for (int i = 0; i < n; i++) { y[i] = expf(x[i] - max_x); sum += y[i]; }
    for (int i = 0; i < n; i++) y[i] /= sum;
}
```

```asm
; x86-64 AVX — vectorized exp + horizontal sum
; (assumes exp table or hardware approximation)
; 1. subtract max for stability: VSUBPS ymm0, ymm0, max_broadcast
; 2. vectorized exp: VEXPPS ymm0, ymm0   (SVML)
; 3. horizontal sum: VHADDPS + extract
; 4. broadcast denom: VBROADCASTSS ymm1, [sum]
; 5. divide: VDIVPS ymm0, ymm0, ymm1
```

```
VL:  sm2          ; single codon; stable eˣⁱ/Σeˣʲ
     0x117        ; 8 bits; paired with lg4 (0x118) for log-softmax
```

---

#### Derivative ∇ (Numerical Gradient)
Used for surface normals on procedural geometry. Extend in both directions by $\varepsilon$; the difference is the slope. (Imagine extending both feet across a slope — the height difference *is* the derivative.)

$$\nabla f(x, y) \approx \left( \frac{f(x+\varepsilon, y) - f(x-\varepsilon, y)}{2\varepsilon},\; \frac{f(x, y+\varepsilon) - f(x, y-\varepsilon)}{2\varepsilon} \right)$$

```c
float e = 0.001f;
vec2 grad = {
    (f(p.x + e, p.y) - f(p.x - e, p.y)),   // Change along X
    (f(p.x, p.y + e) - f(p.x, p.y - e))    // Change along Y
};
grad.x /= 2.0f * e;
grad.y /= 2.0f * e;
```

```asm
; Evaluate f at (x+e), (x-e) — two separate calls
; Difference: SUBSS xmm2, xmm3
; Scale:      DIVSS xmm2, xmm4   ; xmm4 = 2.0*e
```

```
VL:  ad · ld · su · dv         ; (+ε load) − (−ε load) / 2ε
     chain cost: 9+8+9+9 = 35 bits per axis
```

---

#### XOR Navigation Seed Composition
The entry gate into every VL address. Four XORs compose the four independent information sources into a single seed coordinate. Order is commutative (`xa` is listed as commutative in the registry).

$$s = \sigma(f) \oplus G \oplus x \oplus t$$

```c
uint64_t s = sigma_f ^ G ^ x ^ t;   // four-XOR composition
```

```asm
; x86-64
mov    rax, sigma_f
xor    rax, G_val
xor    rax, x_val
xor    rax, t_val       ; rax = σ(f) ⊕ G ⊕ x ⊕ t
```

```
VL:  xa · xa · xa · xa   ; NavSeed chain
     0x020 × 4           ; 4 × 9 = 36 bits
     Note: xa·xa cancels to [] — chain must be written xa·xa·xa·xa
     (the four operands are different; identity is only for same-operand pairs)
```

---

## Self-Inverse Pairs (reduction rules)

Any self-inverse pair cancels to the empty chain when applied twice to the **same operand**. Equivalent to `NOP` at the ISA level.

| VL Pair | Math | x86 Equivalent | Reduction |
|:---:|:---:|:---:|:---:|
| `xa · xa` | $(a \oplus b) \oplus b = a$ | `XOR rax, rbx; XOR rax, rbx` → `NOP` | `→ []` |
| `nt · nt` | $\neg\neg a = a$ | `NOT rax; NOT rax` → `NOP` | `→ []` |
| `ng · ng` | $-(-a) = a$ | `NEG rax; NEG rax` → `NOP` | `→ []` |
| `rc · rc` | $(a^{-1})^{-1} = a$ | `RCPSS; RCPSS` → `NOP` (approx) | `→ []` |
| `by · by` | bswap(bswap(a)) = a | `BSWAP rax; BSWAP rax` → `NOP` | `→ []` |
| `mt3 · mt3` | $(\mathbf{A}^\top)^\top = \mathbf{A}$ | transpose twice | `→ []` |
| `bv · bv` | bit-reverse twice | — | `→ []` |
| `sw2 · sw2` | swap(swap(a,b)) = (a,b) | `XCHG; XCHG` → `NOP` | `→ []` |
| `fn2 · fn2` | $-(-x_{f}) = x$ | `XORPS; XORPS` → `NOP` | `→ []` |
| `wh2 · wh2` | WHT(WHT(x)) = N·x | — // scale | `→ []` (after scaling) |
