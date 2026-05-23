# **x86 CPU Instruction Set Reference**

 Covers: 8086/8088 â†’ i486 â†’ Pentium â†’ x86-64 â†’ BMI/CET/XSAVE/TSX extensions
 Notation: `r` \= register Â· `m` \= memory address Â· `imm` \= immediate value

---

## **1 â€” Original 8086/8088 Instruction Set (81 instructions)**

Available in 32-bit mode operating on 32-bit registers (EAX, EBX, â€¦) instead of 16-bit (AX, BX, â€¦).

| Mnemonic | Meaning | Notes | Opcode |
| ----- | ----- | ----- | ----- |
| AAA | ASCII Adjust AL after Addition | Used with unpacked BCD | `0x37` |
| AAD | ASCII Adjust AX Before Division | Datasheet documents base-10 only | `0xD5` |
| AAM | ASCII Adjust AX After Multiplication | Only base-10 variant documented | `0xD4` |
| AAS | ASCII Adjust AL after Subtraction |  | `0x3F` |
| ADC | Add with Carry | `r += (r/m/imm + CF)` | `0x10â€“0x15, 0x80â€“0x81/2, 0x83/2` |
| ADD | Add | `r += r/m/imm` | `0x00â€“0x05, 0x80/0â€“0x81/0, 0x83/0` |
| AND | Logical AND | `r &= r/m/imm` | `0x20â€“0x25, 0x80â€“0x81/4, 0x83/4` |
| CALL | Call Procedure | Push EIP; jump to target | `0x9A, 0xE8, 0xFF/2, 0xFF/3` |
| CBW | Convert Byte to Word | `AX = sign_extend(AL)` | `0x98` |
| CLC | Clear Carry Flag | `CF = 0` | `0xF8` |
| CLD | Clear Direction Flag | `DF = 0` | `0xFC` |
| CLI | Clear Interrupt Flag | `IF = 0` | `0xFA` |
| CMC | Complement Carry Flag | `CF = !CF` | `0xF5` |
| CMP | Compare Operands | Sets flags; `r - r/m/imm` | `0x38â€“0x3D, 0x80â€“0x81/7, 0x83/7` |
| CMPSB | Compare Bytes in Memory | Usable with REP/REPNE prefix | `0xA6` |
| CMPSW | Compare Words | Usable with REP/REPNE prefix | `0xA7` |
| CWD | Convert Word to Doubleword | `DX:AX = sign_extend(AX)` | `0x99` |
| DAA | Decimal Adjust AL after Addition | Packed BCD | `0x27` |
| DAS | Decimal Adjust AL after Subtraction | Packed BCD | `0x2F` |
| DEC | Decrement by 1 |  | `0x48â€“0x4F, 0xFE/1, 0xFF/1` |
| DIV | Unsigned Divide | `AX = DX:AX / r/m; DX = remainder` | `0xF7/6, 0xF6/6` |
| ESC | Escape to FPU | Used with x87 FPU | `0xD8â€“0xDF` |
| HLT | Halt | Enter halt state | `0xF4` |
| IDIV | Signed Divide | `AX = DX:AX / r/m; DX = remainder` | `0xF7/7, 0xF6/7` |
| IMUL | Signed Multiply (1-operand) | `DX:AX = AX * r/m` | `0xF7/5, 0xF6/5` |
| IN | Input from Port | `AL = port[imm/DX]` | `0xE4, 0xE5, 0xEC, 0xED` |
| INC | Increment by 1 |  | `0x40â€“0x47, 0xFE/0, 0xFF/0` |
| INT | Call to Interrupt |  | `0xCC, 0xCD` |
| INTO | Call to Interrupt if Overflow |  | `0xCE` |
| IRET | Return from Interrupt |  | `0xCF` |
| Jcc | Jump if Condition | JA, JAE, JB, JBE, JC, JE, JG, JGE, JL, JLE, JNA, JNAE, JNB, JNBE, JNC, JNE, JNG, JNGE, JNL, JNLE, JNO, JNP, JNS, JNZ, JO, JP, JPE, JPO, JS, JZ | `0x70â€“0x7F` |
| JCXZ | Jump if CX is Zero | Use JECXZ for ECX (same opcode, 32-bit) | `0xE3` |
| JMP | Jump | Unconditional | `0xE9â€“0xEB, 0xFF/4, 0xFF/5` |
| LAHF | Load FLAGS into AH |  | `0x9F` |
| LDS | Load DS:r with Far Pointer | `r = m; DS = 2+m` | `0xC5` |
| LEA | Load Effective Address |  | `0x8D` |
| LES | Load ES:r with Far Pointer | `r = m; ES = 2+m` | `0xC4` |
| LOCK | Assert BUS LOCK\# Signal | For multiprocessing atomicity | `0xF0` |
| LODSB | Load String Byte | `AL = *SIÂ±Â±`; REP-capable | `0xAC` |
| LODSW | Load String Word | `AX = *SIÂ±Â±`; REP-capable | `0xAD` |
| LOOP / LOOPx | Loop Control | LOOPE, LOOPNE, LOOPNZ, LOOPZ; `if (x && --CX) goto lbl` | `0xE0â€“0xE2` |
| MOV | Move | `r = r/m/imm; m = r/imm` | `0xA0â€“0xA3, 0x8C, 0x8E` |
| MOVSB | Move Byte String | REP-capable | `0xA4` |
| MOVSW | Move Word String | REP-capable | `0xA5` |
| MUL | Unsigned Multiply | `DX:AX = AX * r/m` | `0xF7/4, 0xF6/4` |
| NEG | Two's Complement Negation | `r/m = 0 - r/m` | `0xF6/3â€“0xF7/3` |
| NOP | No Operation | Equivalent to `XCHG EAX, EAX` | `0x90` |
| NOT | Logical NOT | `r/m ^= -1` | `0xF6/2â€“0xF7/2` |
| OR | Logical OR | \`r | \= r/m/imm\` |
| OUT | Output to Port | `port[imm/DX] = AL/AX` | `0xE6, 0xE7, 0xEE, 0xEF` |
| POP | Pop from Stack | `r/m/sreg = *SP++` | `0x07, 0x17, 0x1F, 0x58â€“0x5F, 0x8F/0` |
| POPF | Pop FLAGS from Stack | `FLAGS = *SP++` | `0x9D` |
| PUSH | Push onto Stack | `*--SP = r/m/sreg` | `0x06, 0x0E, 0x16, 0x1E, 0x50â€“0x57, 0xFF/6` |
| PUSHF | Push FLAGS onto Stack | `*--SP = FLAGS` | `0x9C` |
| RCL | Rotate Left through Carry |  | `0xC0â€“0xC1/2, 0xD0â€“0xD3/2` |
| RCR | Rotate Right through Carry |  | `0xC0â€“0xC1/3, 0xD0â€“0xD3/3` |
| REPxx | Repeat String Operation | REP, REPE, REPNE, REPNZ, REPZ | `0xF2, 0xF3` |
| RET | Return from Procedure | Assembler alias; translates to RETN or RETF |  |
| RETF | Return from Far Procedure |  | `0xCA, 0xCB` |
| RETN | Return from Near Procedure |  | `0xC2, 0xC3` |
| ROL | Rotate Left |  | `0xC0â€“0xC1/0, 0xD0â€“0xD3/0` |
| ROR | Rotate Right |  | `0xC0â€“0xC1/1, 0xD0â€“0xD3/1` |
| SAHF | Store AH into FLAGS |  | `0x9E` |
| SAL | Shift Arithmetic Left | `r/m <<= 1 / CL` | `0xC0â€“0xC1/4, 0xD0â€“0xD3/4` |
| SAR | Shift Arithmetic Right (signed) | `(signed) r/m >>= 1 / CL` | `0xC0â€“0xC1/7, 0xD0â€“0xD3/7` |
| SBB | Subtract with Borrow | `r -= (r/m/imm + CF)` | `0x18â€“0x1D, 0x80â€“0x81/3, 0x83/3` |
| SCASB | Scan String Byte | `AL - *ES:DIÂ±Â±`; REPE/REPNE-capable | `0xAE` |
| SCASW | Scan String Word | `AX - *ES:DIÂ±Â±`; REPE/REPNE-capable | `0xAF` |
| SHL | Shift Left (unsigned) | Same opcode as SAL | `0xC0â€“0xC1/4, 0xD0â€“0xD3/4` |
| SHR | Shift Right (unsigned) |  | `0xC0â€“0xC1/5, 0xD0â€“0xD3/5` |
| STC | Set Carry Flag | `CF = 1` | `0xF9` |
| STD | Set Direction Flag | `DF = 1` | `0xFD` |
| STI | Set Interrupt Flag | `IF = 1` | `0xFB` |
| STOSB | Store Byte to String | `*ES:DIÂ±Â± = AL`; REP-capable | `0xAA` |
| STOSW | Store Word to String | `*ES:DIÂ±Â± = AX`; REP-capable | `0xAB` |
| SUB | Subtract | `r -= r/m/imm` | `0x28â€“0x2D, 0x80â€“0x81/5, 0x83/5` |
| TEST | Logical Compare (AND) | Sets flags; `r & r/m/imm` | `0x84, 0x85, 0xA8, 0xA9, 0xF6/0, 0xF7/0` |
| WAIT | Wait until FPU not Busy | Waits for BUSY\# pin inactive | `0x9B` |
| XCHG | Exchange Data | `r :=: r/m`; used for spinlocks | `0x86, 0x87, 0x91â€“0x97` |
| XLAT | Table Lookup Translation | `AL = [BX + AL]` | `0xD7` |
| XOR | Exclusive OR | `r ^= r/m/imm` | `0x30â€“0x35, 0x80â€“0x81/6, 0x83/6` |

---

## **2 â€” 80186 / 80188 Additions**

Also present in NEC V20/V30 processors. **Note:** PUSHA, POPA, and BOUND are not available in 64-bit mode.

| Mnemonic | Opcode | Description | Ring |
| ----- | ----- | ----- | ----- |
| PUSHA | `60` | Push all general-purpose registers (AX, CX, DX, BX, SP, BP, SI, DI) | 3 |
| POPA | `61` | Pop all general-purpose registers | 3 |
| BOUND reg, m16&16 | `62 /r` | Array bounds check; generates \#BR on failure | 3 |
| PUSH imm | `68 iw / 6A ib` | Push immediate word (or sign-extended byte) | 3 |
| IMUL reg, r/m, imm | `69 /r iw / 6B /r ib` | 3-operand non-widening multiply with immediate | 3 |
| INSB | `6C` | 8-bit input from I/O port to string | 0 |
| INSW | `6D` | 16-bit input from I/O port to string | 0 |
| OUTSB | `6E` | 8-bit output from string to I/O port | 0 |
| OUTSW | `6F` | 16-bit output from string to I/O port | 0 |
| ROL r/m, imm8 | `C0 /0 ib / C1 /0 ib` | Rotate left by immediate | 3 |
| ROR r/m, imm8 | `C0 /1 ib / C1 /1 ib` | Rotate right by immediate | 3 |
| RCL r/m, imm8 | `C0 /2 ib / C1 /2 ib` | Rotate left through carry, immediate count | 3 |
| RCR r/m, imm8 | `C0 /3 ib / C1 /3 ib` | Rotate right through carry, immediate count | 3 |
| SHL r/m, imm8 | `C0 /4 ib / C1 /4 ib` | Shift left by immediate | 3 |
| SHR r/m, imm8 | `C0 /5 ib / C1 /5 ib` | Unsigned shift right by immediate | 3 |
| SAR r/m, imm8 | `C0 /7 ib / C1 /7 ib` | Signed shift right by immediate | 3 |
| ENTER imm16, imm8 | `C8 iw ib` | Create stack frame of given size | 3 |
| LEAVE | `C9` | Release stack frame created by ENTER | 3 |

---

## **3 â€” 80286 Additions (Protected Mode)**

Some instructions are only available in protected mode; ring column reflects minimum privilege required.

| Mnemonic | Opcode | Description | Real Mode | Ring |
| ----- | ----- | ----- | ----- | ----- |
| LGDT m16&32 | `0F 01 /2` | Load Global Descriptor Table Register | Yes | 0 |
| LIDT m16&32 | `0F 01 /3` | Load Interrupt Descriptor Table Register | Yes | 0 |
| LMSW r/m16 | `0F 01 /6` | Load Machine Status Word (low bits of CR0) | Yes | 0 |
| CLTS | `0F 06` | Clear task-switched flag in CR0 | Yes | 0 |
| LLDT r/m16 | `0F 00 /2` | Load Local Descriptor Table Register | \#UD | 0 |
| LTR r/m16 | `0F 00 /3` | Load Task Register | \#UD | 0 |
| SGDT m16&32 | `0F 01 /0` | Store GDTR to memory | Yes | Usually 3 |
| SIDT m16&32 | `0F 01 /1` | Store IDTR to memory | Yes | Usually 3 |
| SMSW r/m16 | `0F 01 /4` | Store Machine Status Word | Yes | Usually 3 |
| SLDT r/m16 | `0F 00 /0` | Store LDTR | \#UD | Usually 3 |
| STR r/m16 | `0F 00 /1` | Store Task Register | \#UD | Usually 3 |
| ARPL r/m16, r16 | `63 /r` | Adjust RPL field of selector | \#UD | 3 |
| LAR r, r/m16 | `0F 02 /r` | Load Access Rights byte from segment descriptor | \#UD | 3 |
| LSL r, r/m16 | `0F 03 /r` | Load Segment Limit | \#UD | 3 |
| VERR r/m16 | `0F 00 /4` | Verify segment for reading; sets ZF=1 if readable | \#UD | 3 |
| VERW r/m16 | `0F 00 /5` | Verify segment for writing; sets ZF=1 if writable | \#UD | 3 |
| LOADALL | `0F 05` | Load all CPU registers from 102-byte structure (undocumented) | Yes | 0 |
| STOREALL | `F1 0F 04` | Store all CPU registers to 102-byte structure (undocumented) | Yes | 0 |

---

## **4 â€” 80386 Additions**

### **4a â€” New Mnemonics for 32-bit Variants of Existing Instructions**

| Mnemonic | Opcode | Description | 16-bit Counterpart |
| ----- | ----- | ----- | ----- |
| LODSD | `AD` | Load string doubleword: `EAX := DS:[rSIÂ±Â±]` | LODSW |
| STOSD | `AB` | Store string doubleword: `ES:[rDIÂ±Â±] := EAX` | STOSW |
| MOVSD | `A5` | Move string doubleword | MOVSW |
| CMPSD | `A7` | Compare string doubleword | CMPSW |
| SCASD | `AF` | Scan string doubleword | SCASW |
| INSD | `6D` | Input doubleword from I/O port to string | INSW |
| OUTSD | `6F` | Output doubleword from string to I/O port | OUTSW |
| CWDE | `98` | Sign-extend AX to EAX | CBW |
| CDQ | `99` | Sign-extend EAX to EDX:EAX | CWD |
| JECXZ rel8 | `E3 cb` | Jump if ECX is zero | JCXZ |
| PUSHAD | `60` | Push all 32-bit general-purpose registers | PUSHA |
| POPAD | `61` | Pop all 32-bit general-purpose registers | POPA |
| PUSHFD | `9C` | Push 32-bit EFLAGS | PUSHF |
| POPFD | `9D` | Pop 32-bit EFLAGS | POPF |
| IRETD | `CF` | 32-bit interrupt return | IRET |

### **4b â€” New Opcodes Introduced in 80386**

| Mnemonic | Opcode | Description | Ring |
| ----- | ----- | ----- | ----- |
| BT r/m, r/imm8 | `0F A3 /r` / `0F BA /4 ib` | Bit Test | 3 |
| BTS r/m, r/imm8 | `0F AB /r` / `0F BA /5 ib` | Bit Test and Set | 3 |
| BTR r/m, r/imm8 | `0F B3 /r` / `0F BA /6 ib` | Bit Test and Reset | 3 |
| BTC r/m, r/imm8 | `0F BB /r` / `0F BA /7 ib` | Bit Test and Complement | 3 |
| BSF r, r/m | `0F BC /r` | Bit Scan Forward (lowest set bit index) | 3 |
| BSR r, r/m | `0F BD /r` | Bit Scan Reverse (highest set bit index) | 3 |
| SHLD r/m, r, imm8/CL | `0F A4 /r ib` / `0F A5 /r` | Shift Left Double | 3 |
| SHRD r/m, r, imm8/CL | `0F AC /r ib` / `0F AD /r` | Shift Right Double | 3 |
| MOVZX reg, r/m8/16 | `0F B6 /r` / `0F B7 /r` | Move with Zero-Extension | 3 |
| MOVSX reg, r/m8/16 | `0F BE /r` / `0F BF /r` | Move with Sign-Extension | 3 |
| SETcc r/m8 | `0F 9x /0` | Set byte to 1 if condition true, 0 otherwise | 3 |
| Jcc rel16/32 | `0F 8x cw/cd` | Near conditional jump | 3 |
| IMUL r, r/m | `0F AF /r` | Two-operand non-widening signed multiply | 3 |
| FS:: | `64` | FS segment-override prefix | 3 |
| GS:: | `65` | GS segment-override prefix | 3 |
| PUSH FS/GS | `0F A0` / `0F A8` | Push FS or GS segment register | 3 |
| POP FS/GS | `0F A1` / `0F A9` | Pop FS or GS segment register | 3 |
| LFS r, m | `0F B4 /r` | Load far pointer into FS:reg | 3 |
| LGS r, m | `0F B5 /r` | Load far pointer into GS:reg | 3 |
| LSS r, m | `0F B2 /r` | Load far pointer into SS:reg | 3 |
| MOV reg, CRx | `0F 20 /r` | Move from control register | 0 |
| MOV CRx, reg | `0F 22 /r` | Move to control register | 0 |
| MOV reg, DRx | `0F 21 /r` | Move from debug register | 0 |
| MOV DRx, reg | `0F 23 /r` | Move to debug register | 0 |
| MOV reg, TRx | `0F 24 /r` | Move from test register (discontinued in Pentium) | 0 |
| MOV TRx, reg | `0F 26 /r` | Move to test register (discontinued in Pentium) | 0 |
| ICEBP / INT01 / INT1 | `F1` | In-circuit emulation breakpoint | 3 |
| UMOV r/m, r | `0F 10â€“13 /r` | User Move (ICE only, 386/486) | â€” |
| XBTS reg, r/m | `0F A6 /r` | Bitfield extract (early 386 B0 stepping only) | â€” |
| IBTS r/m, reg | `0F A7 /r` | Bitfield insert (early 386 B0 stepping only) | â€” |
| LOADALLD / LOADALL386 | `0F 07` | Load all CPU registers from ES:EDI (undocumented) | 0 |

### **SETcc / Jcc Condition Codes**

| x (nibble) | cc | EFLAGS Condition |
| ----- | ----- | ----- |
| 0 | O | OF=1 (Overflow) |
| 1 | NO | OF=0 (Not Overflow) |
| 2 | C, B, NAE | CF=1 (Carry / Below) |
| 3 | NC, NB, AE | CF=0 (Not Carry / Above or Equal) |
| 4 | Z, E | ZF=1 (Zero / Equal) |
| 5 | NZ, NE | ZF=0 (Not Zero / Not Equal) |
| 6 | NA, BE | CF=1 OR ZF=1 (Below or Equal) |
| 7 | A, NBE | CF=0 AND ZF=0 (Above) |
| 8 | S | SF=1 (Sign) |
| 9 | NS | SF=0 (Not Sign) |
| A | P, PE | PF=1 (Parity Even) |
| B | NP, PO | PF=0 (Parity Odd) |
| C | L, NGE | SFâ‰ OF (Less) |
| D | NL, GE | SF=OF (Greater or Equal) |
| E | LE, NG | ZF=1 OR SFâ‰ OF (Less or Equal) |
| F | NLE, G | ZF=0 AND SF=OF (Greater) |

---

## **5 â€” 80486 Additions**

| Mnemonic | Opcode | Description | Ring |
| ----- | ----- | ----- | ----- |
| BSWAP r32 | `0F C8+r` | Byte-order swap (bigâ†”little endian) | 3 |
| CMPXCHG r/m8, r8 | `0F B0 /r` | Compare and Exchange | 3 |
| CMPXCHG r/m, r16/32 | `0F B1 /r` | Compare and Exchange (16/32-bit) | 3 |
| XADD r/m, r8 | `0F C0 /r` | Exchange and Add | 3 |
| XADD r/m, r16/32 | `0F C1 /r` | Exchange and Add (16/32-bit) | 3 |
| INVLPG m8 | `0F 01 /7` | Invalidate TLB entry for address | 0 |
| WBINVD | `0F 09` | Write Back and Invalidate Cache | 0 |
| INVD | `0F 08` | Invalidate Internal Caches (no writeback\!) | 0 |

---

## **6 â€” Post-486 / Pre-SSE Integer & System Instructions**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| RDMSR | `0F 32` | Read Model-Specific Register (index in ECX) | 0 | Pentium / K5 |
| WRMSR | `0F 30` | Write Model-Specific Register | 0 | Pentium / K5 |
| RSM | `0F AA` | Resume from System Management Mode | âˆ’2 (SMM) | 486SL / Pentium |
| CPUID | `0F A2` | CPU Identification; leaf in EAX | Usually 3 | Pentium / 5x86 |
| CMPXCHG8B m64 | `0F C7 /1` | Compare and Exchange 8 bytes (EDX:EAX â†” m64) | 3 | Pentium / K5 |
| RDTSC | `0F 31` | Read 64-bit Time Stamp Counter â†’ EDX:EAX | Usually 3 | Pentium / K5 |
| RDPMC | `0F 33` | Read Performance Monitoring Counter | Usually 3 | Pentium MMX / PPro |
| CMOVcc reg, r/m | `0F 4x /r` | Conditional Move (same condition codes as SETcc) | 3 | Pentium Pro / K7 |
| NOP r/m / NOPL r/m | `0F 1F /0` | Official multi-byte NOP | 3 | Pentium Pro |
| UD2 / UD2A | `0F 0B` | Guaranteed \#UD (Invalid Opcode) exception | (3) | 80186 / Pentium |
| UD1 reg, r/m | `0F B9 /r` | Undefined (generates \#UD) | (3) | AMD K5 |
| UD0 / OIO | `0F FF /r` | Undefined (generates \#UD) | (3) | 80186 / Cyrix |
| SYSCALL | `0F 05` | Fast system call (AMD; mandatory in x86-64) | 3 | AMD K6 / x86-64 |
| SYSRET | `0F 07` | Return from fast system call | 0 | AMD K6 / x86-64 |
| SYSENTER | `0F 34` | Fast system call (Intel) | 3 | Pentium II / K7 |
| SYSEXIT | `0F 35` | Return from SYSENTER | 0 | Pentium II |

---

## **7 â€” x86-64 Only Instructions**

Only encodable in 64-bit long mode.

| Mnemonic | Encoding | Description | Ring |
| ----- | ----- | ----- | ----- |
| CDQE | `REX.W 98` | Sign-extend EAX â†’ RAX | 3 |
| CQO | `REX.W 99` | Sign-extend RAX â†’ RDX:RAX | 3 |
| CMPSQ | `REX.W A7` | Compare String Quadword | 3 |
| CMPXCHG16B m128 | `REX.W 0F C7 /1` | Compare and Exchange 16 bytes (atomic with LOCK) | 3 |
| IRETQ | `REX.W CF` | 64-bit Return from Interrupt | 3 |
| JRCXZ rel8 | `E3 cb` | Jump if RCX is zero | 3 |
| LODSQ | `REX.W AD` | Load String Quadword | 3 |
| MOVSXD r64, r/m32 | `REX.W 63 /r` | Move with Sign-Extension from 32 to 64 bits | 3 |
| MOVSQ | `REX.W A5` | Move String Quadword | 3 |
| POPFQ | `9D` | Pop RFLAGS register | 3 |
| PUSHFQ | `9C` | Push RFLAGS register | 3 |
| SCASQ | `REX.W AF` | Scan String Quadword | 3 |
| STOSQ | `REX.W AB` | Store String Quadword | 3 |
| SWAPGS | `0F 01 F8` | Exchange GS base with KernelGSBase MSR | 0 |
| UDB | `D6` | Undefined â€” \#UD in 64-bit mode only (assigned 2025\) | (3) |

---

## **8 â€” Bit Manipulation Extensions (BMI / ABM)**

VEX-encoded instructions are not available in Real Mode or Virtual-8086 mode. Available in 32-bit and 64-bit variants (VEX.W controls operand width).

### **ABM â€” Advanced Bit Manipulation**

| Mnemonic | Opcode | Description | Introduced |
| ----- | ----- | ----- | ----- |
| POPCNT r, r/m | `F3 0F B8 /r` | Population count (number of set bits) | K10 / Nehalem |
| LZCNT r, r/m | `F3 0F BD /r` | Count leading zeros; returns operand size if src=0 | K10 / Haswell |

### **BMI1 â€” Bit Manipulation Instruction Set 1**

| Mnemonic | Opcode | Description | Introduced |
| ----- | ----- | ----- | ----- |
| TZCNT r, r/m | `F3 0F BC /r` | Count trailing zeros | Haswell / Piledriver |
| ANDN ra, rb, r/m | `VEX.LZ.0F38 F2 /r` | `ra = r/m AND NOT(rb)` | Haswell / Piledriver |
| BEXTR ra, r/m, rb | `VEX.LZ.0F38 F7 /r` | Bitfield extract (start in rb\[7:0\], length in rb\[15:8\]) | Haswell / Piledriver |
| BLSI reg, r/m | `VEX.LZ.0F38 F3 /3` | Extract lowest set bit | Haswell / Piledriver |
| BLSMSK reg, r/m | `VEX.LZ.0F38 F3 /2` | Create mask up to and including lowest set bit | Haswell / Piledriver |
| BLSR reg, r/m | `VEX.LZ.0F38 F3 /1` | Reset lowest set bit | Haswell / Piledriver |

### **BMI2 â€” Bit Manipulation Instruction Set 2**

| Mnemonic | Opcode | Description | Introduced |
| ----- | ----- | ----- | ----- |
| BZHI ra, r/m, rb | `VEX.LZ.0F38 F5 /r` | Zero high bits starting at position in rb | Haswell / Excavator |
| MULX ra, rb, r/m | `VEX.LZ.F2.0F38 F6 /r` | Widening unsigned multiply without flags (uses EDX/RDX) | Haswell / Excavator |
| PDEP ra, rb, r/m | `VEX.LZ.F2.0F38 F5 /r` | Parallel Bit Deposit (scatter bits per mask) | Haswell / Excavator |
| PEXT ra, rb, r/m | `VEX.LZ.F3.0F38 F5 /r` | Parallel Bit Extract (gather bits per mask) | Haswell / Excavator |
| RORX reg, r/m, imm8 | `VEX.LZ.F2.0F3A F0 /r ib` | Rotate right by immediate without affecting flags | Haswell / Excavator |
| SARX ra, r/m, rb | `VEX.LZ.F3.0F38 F7 /r` | Arithmetic shift right without updating flags | Haswell / Excavator |
| SHRX ra, r/m, rb | `VEX.LZ.F2.0F38 F7 /r` | Logical shift right without updating flags | Haswell / Excavator |
| SHLX ra, r/m, rb | `VEX.LZ.66.0F38 F7 /r` | Shift left without updating flags | Haswell / Excavator |

---

## **9 â€” TSX â€” Transactional Synchronization Extensions**

| Mnemonic | Opcode | Description | Introduced |
| ----- | ----- | ----- | ----- |
| XBEGIN rel16/32 | `C7 F8 cw/cd` | Start transaction; branch to label on abort | Haswell (deprecated desktop/laptop from Ice Lake) |
| XABORT imm8 | `C6 F8 ib` | Abort transaction with 8-bit error code | Haswell |
| XEND | `NP 0F 01 D5` | End (commit) transaction | Haswell |
| XTEST | `NP 0F 01 D6` | Test if executing inside a transaction; sets ZF=0 if so | Haswell |
| XACQUIRE | `F2` | HLE prefix: start hardware lock elision (discontinued after Coffee Lake) | Haswell |
| XRELEASE | `F3` | HLE prefix: end hardware lock elision | Haswell |
| XSUSLDTRK | `F2 0F 01 E8` | Suspend load address tracking | Sapphire Rapids |
| XRESLDTRK | `F2 0F 01 E9` | Resume load address tracking | Sapphire Rapids |

---

## **10 â€” CET â€” Control-Flow Enforcement Technology**

### **10a â€” Shadow Stack (CET\_SS)**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| INCSSPD r32 | `F3 0F AE /5` | Increment shadow stack pointer (32-bit) | 3 | Tiger Lake / Zen 3 |
| INCSSPQ r64 | `F3 REX.W 0F AE /5` | Increment shadow stack pointer (64-bit) | 3 | Tiger Lake / Zen 3 |
| RDSSPD r32 | `F3 0F 1E /1` | Read shadow stack pointer (low 32 bits) | 3 | Tiger Lake / Zen 3 |
| RDSSPQ r64 | `F3 REX.W 0F 1E /1` | Read shadow stack pointer (full 64 bits) | 3 | Tiger Lake / Zen 3 |
| SAVEPREVSSP | `F3 0F 01 EA` | Save previous shadow stack pointer | 3 | Tiger Lake / Zen 3 |
| RSTORSSP m64 | `F3 0F 01 /5` | Restore saved shadow stack pointer | 3 | Tiger Lake / Zen 3 |
| WRSSD m32, r32 | `NP 0F 38 F6 /r` | Write 4 bytes to shadow stack | 3 | Tiger Lake / Zen 3 |
| WRSSQ m64, r64 | `NP REX.W 0F 38 F6 /r` | Write 8 bytes to shadow stack | 3 | Tiger Lake / Zen 3 |
| WRUSSD m32, r32 | `66 0F 38 F5 /r` | Write 4 bytes to user shadow stack | 0 | Tiger Lake / Zen 3 |
| WRUSSQ m64, r64 | `66 REX.W 0F 38 F5 /r` | Write 8 bytes to user shadow stack | 0 | Tiger Lake / Zen 3 |
| SETSSBSY | `F3 0F 01 E8` | Mark shadow stack busy | 3 | Tiger Lake / Zen 3 |
| CLRSSBSY m64 | `F3 0F AE /6` | Clear shadow stack busy flag | 3 | Tiger Lake / Zen 3 |

### **10b â€” Indirect Branch Tracking (CET\_IBT)**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| ENDBR32 | `F3 0F 1E FB` | Mark valid indirect branch target (32-bit mode) | 3 | Tiger Lake |
| ENDBR64 | `F3 0F 1E FA` | Mark valid indirect branch target (64-bit mode) | 3 | Tiger Lake |
| NOTRACK | `3E` | Prefix: suppress IBT check on indirect CALL/JMP | 3 | Tiger Lake |

---

## **11 â€” XSAVE â€” Extended State Save/Restore**

Used for context switching; supports extensible save areas for SIMD, AVX, MPX, etc.

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| XSAVE / XSAVE64 mem | `NP 0F AE /4` | Save state components in EDX:EAX bitmap | 3 | Penryn / Bulldozer |
| XRSTOR / XRSTOR64 mem | `NP 0F AE /5` | Restore state components from memory | 3 | Penryn / Bulldozer |
| XGETBV | `NP 0F 01 D0` | Read Extended Control Register (XCR) | 3 | Penryn / Bulldozer |
| XSETBV | `NP 0F 01 D1` | Write Extended Control Register | 0 | Penryn / Bulldozer |
| XSAVEOPT / XSAVEOPT64 mem | `NP 0F AE /6` | Optimized XSAVE (skips unmodified components) | 3 | Sandy Bridge / Steamroller |
| XSAVEC / XSAVEC64 mem | `NP 0F C7 /4` | XSAVE with compaction | 3 | Skylake / Goldmont / Zen 1 |
| XSAVES / XSAVES64 mem | `NP 0F C7 /5` | XSAVE with compaction, including supervisor state | 0 | Skylake / Goldmont / Zen 1 |
| XRSTORS / XRSTORS64 mem | `NP 0F C7 /3` | Restore supervisor and user state components | 0 | Skylake / Goldmont / Zen 1 |

---

## **12 â€” Miscellaneous ISA Extensions (Non-SIMD)**

### **Memory & Cache**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| PREFETCHNTA m8 | `0F 18 /0` | Prefetch with non-temporal access hint | 3 | Pentium III |
| PREFETCHT0 m8 | `0F 18 /1` | Prefetch to all cache levels | 3 | Pentium III |
| PREFETCHT1 m8 | `0F 18 /2` | Prefetch to all levels except L1 | 3 | Pentium III |
| PREFETCHT2 m8 | `0F 18 /3` | Prefetch to all levels except L1 and L2 | 3 | Pentium III |
| PREFETCHW m8 | `0F 0D /1` | Prefetch with intent to write | 3 | K6-2 / Broadwell |
| PREFETCHWT1 m8 | `0F 0D /2` | Prefetch to L2 with write intent | 3 | Knights Landing |
| PREFETCHIT0 m8 | `0F 18 /7` | Instruction prefetch to all cache levels | 3 | Zen 5 / Granite Rapids |
| PREFETCHIT1 m8 | `0F 18 /6` | Instruction prefetch skipping L1 | 3 | Zen 5 / Granite Rapids |
| SFENCE | `NP 0F AE F8+x` | Store Fence | 3 | Pentium III |
| LFENCE | `NP 0F AE E8+x` | Load Fence \+ dispatch serialization (Intel) | 3 | Pentium 4 / K8 |
| MFENCE | `NP 0F AE F0+x` | Memory Fence (loads \+ stores) | 3 | Pentium 4 / K8 |
| CLFLUSH m8 | `NP 0F AE /7` | Flush cache line to memory | 3 | SSE2 / Geode LX |
| CLFLUSHOPT m8 | `66 0F AE /7` | Optimized cache line flush | 3 | Skylake / Goldmont |
| CLWB m8 | `66 0F AE /6` | Cache line writeback without invalidation | 3 | Skylake-X / Zen 2 |
| WBNOINVD | `F3 0F 09` | Write back all cache without invalidation | 0 | Zen 2 / Ice Lake-SP |
| MOVNTI m, r | `NP 0F C3 /r` | Non-temporal memory store | 3 | Pentium 4 |
| MOVBE r, m / m, r | `0F 38 F0â€“F1 /r` | Load/store with byte-order swap | 3 | Bonnell / Haswell |
| MOVDIRI m, r | `NP 0F 38 F9 /r` | Direct Store (non-cached) of 32/64-bit value | 3 | Tiger Lake / Zen 5 |
| MOVDIR64B reg, m512 | `66 0F 38 F8 /r` | Direct Store of 64 bytes atomically | 3 | Tiger Lake / Zen 5 |

### **Synchronization & I/O**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| PAUSE | `F3 90` | Hint for spin-wait loops; short delay | 3 | Pentium 4 |
| MONITOR / MONITOR EAX,ECX,EDX | `NP 0F 01 C8` | Set up memory monitor for MWAIT | Usually 0 | Prescott / K10 |
| MWAIT / MWAIT EAX,ECX | `NP 0F 01 C9` | Wait for write to monitored address | Usually 0 | Prescott / K10 |

### **System / Identification**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| RDTSCP | `0F 01 F9` | Read TSC and processor core ID â†’ EDX:EAX \+ ECX | Usually 3 | K8 / Nehalem |
| RDPID r32 | `F3 0F C7 /7` | Read processor core ID | 3 | Goldmont Plus / Zen 2 |
| CRC32 r, r/m | `F2 0F 38 F0â€“F1 /r` | CRC-32C (Castagnoli) accumulate | 3 | Nehalem / Bulldozer |
| GETSEC | `NP 0F 37` | SMX function dispatch (leaf in EAX) | Usually 0 | Conroe/Merom |
| INVPCID reg, m128 | `66 0F 38 82 /r` | Invalidate TLB by Process-Context ID | 0 | Haswell / Zen 3 |
| RDFSBASE / RDGSBASE r | `F3 0F AE /0â€“1` | Read FS/GS base address | 3 | Ivy Bridge / Steamroller |
| WRFSBASE / WRGSBASE r | `F3 0F AE /2â€“3` | Write FS/GS base address | 3 | Ivy Bridge / Steamroller |

### **Carry-less / Overflow Arithmetic**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| ADCX r, r/m | `66 0F 38 F6 /r` | Add with carry (CF in, CF out); leaves OF unchanged | 3 | Broadwell / Zen 1 |
| ADOX r, r/m | `F3 0F 38 F6 /r` | Add with overflow (OF in, OF out); leaves CF unchanged | 3 | Broadwell / Zen 1 |

### **Supervisor Mode Access Prevention (SMAP)**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| CLAC | `NP 0F 01 CA` | Clear EFLAGS.AC (allow supervisor access to user pages) | 0 | Broadwell / Zen 1 |
| STAC | `NP 0F 01 CB` | Set EFLAGS.AC (block supervisor access to user pages) | 0 | Broadwell / Zen 1 |

### **Memory Protection Keys (PKU)**

| Mnemonic | Opcode | Description | Ring | Introduced |
| ----- | ----- | ----- | ----- | ----- |
| RDPKRU | `NP 0F 01 EE` | Read user page key register â†’ EAX | 3 | Skylake-X / Comet Lake |
| WRPKRU | `NP 0F 01 EF` | Write EAX to user page key register \+ MFENCE | 3 | Skylake-X / Comet Lake |

---

## **Appendix A â€” Instruction Prefix Summary**

| Prefix | Byte | Effect |
| ----- | ----- | ----- |
| LOCK | `F0` | Assert bus lock for atomic RMW operations |
| REPNE / REPNZ | `F2` | Repeat while ZF=0 (also XACQUIRE HLE hint) |
| REP / REPE / REPZ | `F3` | Repeat while ZF=1 (also XRELEASE HLE hint) |
| CS: | `2E` | Segment override (also branch-not-taken hint) |
| SS: | `36` | Segment override |
| DS: | `3E` | Segment override (also NOTRACK IBT prefix) |
| ES: | `26` | Segment override |
| FS: | `64` | Segment override |
| GS: | `65` | Segment override |
| Operand Size | `66` | Toggle between 16/32-bit operand size |
| Address Size | `67` | Toggle between 16/32-bit address size |
| REX (64-bit) | `40â€“4F` | Enable 64-bit operand size (REX.W), extend registers (REX.R/X/B) |
| VEX (2/3-byte) | `C5 / C4` | Enable AVX/BMI encoding; encodes additional operand |
| EVEX (4-byte) | `62` | Enable AVX-512 / APX encoding |

---

## **Appendix B â€” Multi-byte NOP Encodings (Intel Recommended)**

| Length | Hex Sequence |
| ----- | ----- |
| 1 | `90` |
| 2 | `66 90` |
| 3 | `0F 1F 00` |
| 4 | `0F 1F 40 00` |
| 5 | `0F 1F 44 00 00` |
| 6 | `66 0F 1F 44 00 00` |
| 7 | `0F 1F 80 00 00 00 00` |
| 8 | `0F 1F 84 00 00 00 00 00` |
| 9 | `66 0F 1F 84 00 00 00 00 00` |

For \>9 bytes, chain multiple NOPs.

---

# **x86 SIMD, x87 FPU & Cryptographic Instruction Sets**

 (List of x86 SIMD instructions, x87, List of x86 cryptographic instructions), Intel SDM, AMD APM.
 Notation: `(V)` prefix \= instruction exists in both legacy SSE and VEX/EVEX-prefixed AVX forms.

---

## **Register Hierarchy Quick Reference**

| Width | Register File | Introduced |
| ----- | ----- | ----- |
| 64-bit | MM0â€“MM7 (aliased on x87 ST(0)â€“ST(7)) | MMX (1997) |
| 128-bit | XMM0â€“XMM15 (XMM0â€“XMM7 in 32-bit mode) | SSE (1999) |
| 256-bit | YMM0â€“YMM15 (lower 128 \= XMM) | AVX (2011) |
| 512-bit | ZMM0â€“ZMM31 (lower 256 \= YMM, lower 128 \= XMM) | AVX-512 (2016) |
| 80-bit stack | ST(0)â€“ST(7) | x87 8087 (1980) |
| Opmask | K0â€“K7 | AVX-512 (2016) |

---

## **Part I â€” x87 FPU Instructions**

The x87 FPU uses a register **stack** (ST(0) is top-of-stack). All x87 opcodes fall in the escape range `D8hâ€“DFh`. Instructions prefixed `FN` are "non-waiting" variants that bypass pending-exception checks.

### **Data Transfer**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FLD m32/m64/m80 | `D9 /0, DD /0, DB /5` | Load floating-point value onto stack |
| FLD ST(i) | `D9 C0+i` | Push copy of ST(i) onto stack |
| FST m32/m64 | `D9 /2, DD /2` | Store ST(0) to memory (no pop) |
| FST ST(i) | `DD D0+i` | Copy ST(0) to ST(i) |
| FSTP m32/m64/m80 | `D9 /3, DD /3, DB /7` | Store ST(0) to memory and pop stack |
| FSTP ST(i) | `DD D8+i` | Copy ST(0) to ST(i) and pop |
| FILD m16/m32/m64 | `DF /0, DB /0, DF /5` | Convert integer in memory to FP and push |
| FIST m16/m32 | `DF /2, DB /2` | Store ST(0) as integer to memory |
| FISTP m16/m32/m64 | `DF /3, DB /3, DF /7` | Store ST(0) as integer and pop |
| FISTTP m16/m32/m64 | `DF /1, DB /1, DD /1` | Store ST(0) truncated to integer and pop (SSE3+) |
| FBLD m80 BCD | `DF /4` | Load BCD value and convert to FP, push |
| FBSTP m80 BCD | `DF /6` | Store ST(0) as BCD and pop |
| FXCH ST(i) | `D9 C8+i` | Swap ST(0) with ST(i) |
| FCMOVB ST(0), ST(i) | `DA C0+i` | Conditional move if below (CF=1) |
| FCMOVNB ST(0), ST(i) | `DB C0+i` | Conditional move if not below |
| FCMOVE ST(0), ST(i) | `DA C8+i` | Conditional move if equal (ZF=1) |
| FCMOVNE ST(0), ST(i) | `DB C8+i` | Conditional move if not equal |
| FCMOVBE ST(0), ST(i) | `DA D0+i` | Conditional move if below or equal |
| FCMOVNBE ST(0), ST(i) | `DB D0+i` | Conditional move if not below or equal |
| FCMOVU ST(0), ST(i) | `DA D8+i` | Conditional move if unordered (PF=1) |
| FCMOVNU ST(0), ST(i) | `DB D8+i` | Conditional move if not unordered |

### **Arithmetic**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FADD m32/m64 | `D8 /0, DC /0` | Add memory to ST(0) |
| FADD ST(0), ST(i) / ST(i), ST(0) | `D8 C0+i / DC C0+i` | Add ST(0) and ST(i) |
| FADDP ST(i), ST(0) | `DE C0+i` | Add and pop |
| FIADD m16/m32 | `DE /0, DA /0` | Add integer to ST(0) |
| FSUB m32/m64 | `D8 /4, DC /4` | Subtract memory from ST(0) |
| FSUBR m32/m64 | `D8 /5, DC /5` | Subtract ST(0) from memory |
| FSUB / FSUBP / FSUBR / FSUBRP | various | Registerâ€“register subtract variants |
| FISUB m16/m32 | `DE /4, DA /4` | Subtract integer from ST(0) |
| FMUL m32/m64 | `D8 /1, DC /1` | Multiply ST(0) by memory |
| FMUL / FMULP | various | Registerâ€“register multiply variants |
| FIMUL m16/m32 | `DE /1, DA /1` | Multiply ST(0) by integer |
| FDIV m32/m64 | `D8 /6, DC /6` | Divide ST(0) by memory |
| FDIVR m32/m64 | `D8 /7, DC /7` | Divide memory by ST(0) |
| FDIV / FDIVP / FDIVR / FDIVRP | various | Registerâ€“register divide variants |
| FIDIV m16/m32 | `DE /6, DA /6` | Divide ST(0) by integer |
| FABS | `D9 E1` | Absolute value of ST(0) |
| FCHS | `D9 E0` | Change sign of ST(0) |
| FRNDINT | `D9 FC` | Round ST(0) to integer (using FPU rounding mode) |
| FSCALE | `D9 FD` | Scale ST(0) by 2^ST(1) |
| FSQRT | `D9 FA` | Square root of ST(0) |
| FPREM | `D9 F8` | Partial remainder (round-to-zero) |
| FPREM1 | `D9 F5` | Partial remainder (round-to-nearest; IEEE 754 conformant; 80387+) |
| FXTRACT | `D9 F4` | Separate exponent and mantissa |

### **Comparison**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FCOM m32/m64 | `D8 /2, DC /2` | Compare ST(0) with memory; set condition codes |
| FCOM ST(i) | `D8 D0+i` | Compare ST(0) with ST(i) |
| FCOMP / FCOMPP | `D8 D8+i / DE D9` | Compare and pop one or both operands |
| FICOM / FICOMP | `DE /2, DA /2, DE /3, DA /3` | Compare with integer |
| FUCOM / FUCOMP / FUCOMPP | `DD E0+i / DD E8+i / DA E9` | Unordered compare (does not raise exception on NaN) |
| FCOMI ST(0), ST(i) | `DB F0+i` | Compare and set EFLAGS directly (PPro+) |
| FCOMIP ST(0), ST(i) | `DF F0+i` | Compare, set EFLAGS, and pop |
| FUCOMI / FUCOMIP | `DB E8+i / DF E8+i` | Unordered compare, set EFLAGS |
| FTST | `D9 E4` | Test ST(0) against 0.0 |
| FXAM | `D9 E5` | Examine ST(0); classify as zero/NaN/normal/etc. |

### **Transcendental**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FSIN | `D9 FE` | Sine of ST(0) (radians) |
| FCOS | `D9 FF` | Cosine of ST(0) |
| FSINCOS | `D9 FB` | Compute sin and cos simultaneously: ST(0)=sin; push cos |
| FPTAN | `D9 F2` | Partial tangent: ST(0) \= tan(ST(0)); push 1.0 |
| FPATAN | `D9 F3` | Partial arctangent: ST(0) \= atan2(ST(1), ST(0)); pop |
| F2XM1 | `D9 F0` | Compute 2^ST(0) \- 1 (ST(0) must be in range \[âˆ’1, 1\]) |
| FYL2X | `D9 F1` | ST(0) \= ST(1) \* log2(ST(0)); pop |
| FYL2XP1 | `D9 F9` | ST(0) \= ST(1) \* log2(ST(0)+1); pop (accurate near x=0) |

### **Constants**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FLDZ | `D9 EE` | Push 0.0 |
| FLD1 | `D9 E8` | Push 1.0 |
| FLDPI | `D9 EB` | Push Ï€ |
| FLDL2E | `D9 EA` | Push log2(e) |
| FLDL2T | `D9 E9` | Push log2(10) |
| FLDLG2 | `D9 EC` | Push log10(2) |
| FLDLN2 | `D9 ED` | Push loge(2) |

### **Control & State Management**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| FINIT / FNINIT | `9B DB E3 / DB E3` | Initialize FPU (FINIT waits, FNINIT does not) |
| FLDCW m16 | `D9 /5` | Load FPU Control Word |
| FSTCW / FNSTCW m16 | `9B D9 /7 / D9 /7` | Store FPU Control Word |
| FSTSW / FNSTSW m16 | `9B DD /7 / DD /7` | Store FPU Status Word |
| FNSTSW AX | `DF E0` | Store FPU Status Word directly into AX |
| FCLEX / FNCLEX | `9B DB E2 / DB E2` | Clear FPU exception flags |
| FLDENV m | `D9 /4` | Load FPU environment (14 or 28 bytes) |
| FSTENV / FNSTENV m | `9B D9 /6 / D9 /6` | Store FPU environment |
| FSAVE / FNSAVE m | `9B DD /6 / DD /6` | Save full FPU state (94 or 108 bytes) |
| FRSTOR m | `DD /4` | Restore FPU state |
| FFREE ST(i) | `DD C0+i` | Mark ST(i) as empty (free) |
| FINCSTP | `D9 F7` | Increment FPU stack pointer (wrapping; no load) |
| FDECSTP | `D9 F6` | Decrement FPU stack pointer (wrapping; no store) |
| FNOP | `D9 D0` | FPU no-operation |
| FXSAVE m512 | `0F AE /0` | Save FPU \+ MMX \+ SSE state (512 bytes; Pentium II+) |
| FXRSTOR m512 | `0F AE /1` | Restore FPU \+ MMX \+ SSE state |

---

## **Part II â€” MMX Instructions**

MMX registers MM0â€“MM7 are aliased on x87 ST(0)â€“ST(7). You must execute **EMMS** before mixing with x87 code. All MMX opcodes use the `0F` escape prefix.

**Suffix legend:** `B`\=byte (8Ã—8-bit) Â· `W`\=word (4Ã—16-bit) Â· `D`\=dword (2Ã—32-bit) Â· `Q`\=qword (1Ã—64-bit)

### **Data Transfer**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| MOVD mm, r/m32 | `0F 6E /r` | Move 32-bit value into low 32 bits of MMX register |
| MOVD r/m32, mm | `0F 7E /r` | Move low 32 bits of MMX register to memory/register |
| MOVQ mm, mm/m64 | `0F 6F /r` | Move 64-bit MMX register or memory |
| MOVQ mm/m64, mm | `0F 7F /r` | Move 64-bit MMX register to memory |

### **Arithmetic**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| PADDB / PADDW / PADDD | `0F FC / FD / FE /r` | Add packed integers (byte/word/dword) â€” wraparound |
| PADDSB / PADDSW | `0F EC / ED /r` | Add packed signed integers with saturation |
| PADDUSB / PADDUSW | `0F DC / DD /r` | Add packed unsigned integers with saturation |
| PSUBB / PSUBW / PSUBD | `0F F8 / F9 / FA /r` | Subtract packed integers â€” wraparound |
| PSUBSB / PSUBSW | `0F E8 / E9 /r` | Subtract with signed saturation |
| PSUBUSB / PSUBUSW | `0F D8 / D9 /r` | Subtract with unsigned saturation |
| PMULLW | `0F D5 /r` | Multiply packed 16-bit integers; keep low 16 bits |
| PMULHW | `0F E5 /r` | Multiply packed 16-bit signed integers; keep high 16 bits |
| PMULHUW | `0F E4 /r` | Multiply packed 16-bit unsigned; keep high 16 bits (MMX Ext.) |
| PMADD | `0F F5 /r` | Multiply 16-bit pairs and add adjacent results to 32-bit |

### **Logical**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| PAND mm, mm/m64 | `0F DB /r` | Bitwise AND |
| PANDN mm, mm/m64 | `0F DF /r` | Bitwise AND-NOT |
| POR mm, mm/m64 | `0F EB /r` | Bitwise OR |
| PXOR mm, mm/m64 | `0F EF /r` | Bitwise XOR |

### **Shift**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| PSLLW / PSLLD / PSLLQ | `0F F1â€“F3 /r` | Shift packed left logical (by register or imm8) |
| PSRLW / PSRLD / PSRLQ | `0F D1â€“D3 /r` | Shift packed right logical |
| PSRAW / PSRAD | `0F E1 / E2 /r` | Shift packed right arithmetic |

### **Comparison**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| PCMPEQB / PCMPEQW / PCMPEQD | `0F 74â€“76 /r` | Compare packed for equality; sets lane to 0xFF..FF if equal |
| PCMPGTB / PCMPGTW / PCMPGTD | `0F 64â€“66 /r` | Compare packed for greater-than (signed) |

### **Pack / Unpack / Shuffle**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| PACKSSWB / PACKSSDW | `0F 63 / 6B /r` | Pack signed integers with signed saturation |
| PACKUSWB | `0F 67 /r` | Pack signed 16-bit to unsigned 8-bit with unsigned saturation |
| PUNPCKLBW / PUNPCKLWD / PUNPCKLDQ | `0F 60â€“62 /r` | Unpack and interleave low-order data elements |
| PUNPCKHBW / PUNPCKHWD / PUNPCKHDQ | `0F 68â€“6A /r` | Unpack and interleave high-order data elements |
| PSHUFW mm, mm/m64, imm8 | `0F 70 /r ib` | Shuffle 16-bit words in MMX register (MMX Ext./SSE) |

### **State Management**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| EMMS | `0F 77` | Empty MMX State â€” must be called before x87 instructions |

---

## **Part III â€” SSE Instructions (Pentium III, 1999\)**

128-bit XMM registers. Operates on **packed single-precision floats** (4Ã—f32 per register) or scalars.

**Suffix legend (SSE family):** `PS`\=packed single Â· `SS`\=scalar single Â· `PD`\=packed double Â· `SD`\=scalar double Â· `PI`\=packed integer Â· `SI`\=scalar integer Â· `DQ`\=double quadword

### **SSE â€” Floating-Point (Single-Precision)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)MOVAPS xmm, xmm/m128 | `0F 28 /r` | Move aligned packed single-precision FP |
| (V)MOVUPS xmm, xmm/m128 | `0F 10 /r` | Move unaligned packed single-precision FP |
| (V)MOVSS xmm, xmm/m32 | `F3 0F 10 /r` | Move scalar single-precision FP |
| (V)MOVLPS xmm, m64 | `0F 12 /r` | Move low packed single FP |
| (V)MOVHPS xmm, m64 | `0F 16 /r` | Move high packed single FP |
| (V)ADDPS xmm, xmm/m128 | `0F 58 /r` | Add packed single FP |
| (V)ADDSS xmm, xmm/m32 | `F3 0F 58 /r` | Add scalar single FP |
| (V)SUBPS / SUBSS | `0F 5C / F3 0F 5C /r` | Subtract packed/scalar single FP |
| (V)MULPS / MULSS | `0F 59 / F3 0F 59 /r` | Multiply packed/scalar single FP |
| (V)DIVPS / DIVSS | `0F 5E / F3 0F 5E /r` | Divide packed/scalar single FP |
| (V)SQRTPS / SQRTSS | `0F 51 / F3 0F 51 /r` | Square root packed/scalar single FP |
| (V)RCPPS / RCPSS | `0F 53 / F3 0F 53 /r` | Reciprocal approximation |
| (V)RSQRTPS / RSQRTSS | `0F 52 / F3 0F 52 /r` | Reciprocal square root approximation |
| (V)MAXPS / MAXSS | `0F 5F / F3 0F 5F /r` | Maximum of packed/scalar single FP |
| (V)MINPS / MINSS | `0F 5D / F3 0F 5D /r` | Minimum of packed/scalar single FP |
| (V)ANDPS / ANDNPS / ORPS / XORPS | `0F 54â€“57 /r` | Bitwise logical ops on packed single FP |
| (V)CMPPS xmm, xmm/m128, imm8 | `0F C2 /r ib` | Compare packed single FP (8 predicates via imm8) |
| (V)CMPSS xmm, xmm/m32, imm8 | `F3 0F C2 /r ib` | Compare scalar single FP |
| (V)COMISS xmm, xmm/m32 | `0F 2F /r` | Ordered compare scalar single FP; set EFLAGS |
| (V)UCOMISS xmm, xmm/m32 | `0F 2E /r` | Unordered compare scalar single FP; set EFLAGS |
| (V)SHUFPS xmm, xmm/m128, imm8 | `0F C6 /r ib` | Shuffle packed single FP |
| (V)UNPCKLPS / UNPCKHPS | `0F 14 / 15 /r` | Unpack and interleave low/high packed single FP |

### **SSE â€” Integer (via MMX registers)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)PAVGB / PAVGW mm, mm/m64 | `0F E0 / E3 /r` | Packed average (unsigned byte/word) |
| (V)PMAXUB mm, mm/m64 | `0F DE /r` | Packed maximum of unsigned bytes |
| (V)PMINUB mm, mm/m64 | `0F DA /r` | Packed minimum of unsigned bytes |
| (V)PMAXSW mm, mm/m64 | `0F EE /r` | Packed maximum of signed words |
| (V)PMINSW mm, mm/m64 | `0F EA /r` | Packed minimum of signed words |
| PMOVMSKB r32, mm | `0F D7 /r` | Move byte mask from MMX to integer register |
| MASKMOVQ mm, mm | `0F F7 /r` | Masked store using byte mask |
| PINSRW mm, r32/m16, imm8 | `0F C4 /r ib` | Insert word |
| PEXTRW r32, mm, imm8 | `0F C5 /r ib` | Extract word |
| PSADBW mm, mm/m64 | `0F F6 /r` | Sum of absolute differences of bytes |

### **SSE â€” Conversion**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| CVTPI2PS xmm, mm/m64 | `0F 2A /r` | Convert packed 32-bit int to packed single FP |
| CVTSI2SS xmm, r/m32 | `F3 0F 2A /r` | Convert scalar 32-bit int to scalar single FP |
| CVTPS2PI mm, xmm/m64 | `0F 2D /r` | Convert packed single FP to packed 32-bit int |
| CVTSS2SI r32, xmm/m32 | `F3 0F 2D /r` | Convert scalar single FP to scalar 32-bit int |
| CVTTPS2PI / CVTTSS2SI | `0F 2C / F3 0F 2C /r` | Convert with truncation |

### **SSE â€” State Management**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| LDMXCSR m32 | `0F AE /2` | Load MXCSR (SSE control/status register) |
| STMXCSR m32 | `0F AE /3` | Store MXCSR |
| MOVNTPS m128, xmm | `0F 2B /r` | Non-temporal store packed single FP |

---

## **Part IV â€” SSE2 Instructions (Pentium 4, 2001\)**

Adds **double-precision** (f64) FP and extends integer SIMD to 128-bit XMM registers, largely superseding MMX.

### **Double-Precision Floating-Point**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)MOVAPD / MOVUPD | `66 0F 28 / 10 /r` | Move aligned/unaligned packed double FP |
| (V)MOVSD xmm, xmm/m64 | `F2 0F 10 /r` | Move scalar double FP |
| (V)ADDPD / ADDSD | `66 0F 58 / F2 0F 58 /r` | Add packed/scalar double FP |
| (V)SUBPD / SUBSD | `66 0F 5C / F2 0F 5C /r` | Subtract |
| (V)MULPD / MULSD | `66 0F 59 / F2 0F 59 /r` | Multiply |
| (V)DIVPD / DIVSD | `66 0F 5E / F2 0F 5E /r` | Divide |
| (V)SQRTPD / SQRTSD | `66 0F 51 / F2 0F 51 /r` | Square root |
| (V)MAXPD / MAXSD | `66 0F 5F / F2 0F 5F /r` | Maximum |
| (V)MINPD / MINSD | `66 0F 5D / F2 0F 5D /r` | Minimum |
| (V)ANDPD / ANDNPD / ORPD / XORPD | `66 0F 54â€“57 /r` | Bitwise logical on packed double FP |
| (V)CMPPD / CMPSD | `66 0F C2 / F2 0F C2 /r ib` | Compare packed/scalar double FP |
| (V)COMISD / UCOMISD | `66 0F 2F / 2E /r` | Ordered/unordered compare scalar double; set EFLAGS |
| (V)SHUFPD xmm, xmm/m128, imm8 | `66 0F C6 /r ib` | Shuffle packed double FP |
| (V)UNPCKLPD / UNPCKHPD | `66 0F 14 / 15 /r` | Unpack packed double FP |

### **128-bit Integer (XMM)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)MOVDQA xmm, xmm/m128 | `66 0F 6F /r` | Move aligned 128-bit integer |
| (V)MOVDQU xmm, xmm/m128 | `F3 0F 6F /r` | Move unaligned 128-bit integer |
| (V)MOVQ xmm, xmm/m64 | `F3 0F 7E / 66 0F D6 /r` | Move 64-bit integer in XMM |
| (V)PADDB/W/D/Q | `66 0F FCâ€“FF /r` | Add packed integers (all widths) |
| (V)PSUBB/W/D/Q | `66 0F F8â€“FB /r` | Subtract packed integers |
| (V)PADDSB / PADDSW | `66 0F EC / ED /r` | Add with signed saturation |
| (V)PADDUSB / PADDUSW | `66 0F DC / DD /r` | Add with unsigned saturation |
| (V)PSUBSB / PSUBSW | `66 0F E8 / E9 /r` | Subtract with signed saturation |
| (V)PSUBUSB / PSUBUSW | `66 0F D8 / D9 /r` | Subtract with unsigned saturation |
| (V)PMULLW / PMULHW / PMULHUW | `66 0F D5 / E5 / E4 /r` | Multiply packed 16-bit integers |
| (V)PMULUDQ | `66 0F F4 /r` | Multiply low 32-bit unsigned; produce 64-bit results |
| (V)PMADDWD | `66 0F F5 /r` | Multiply and add adjacent 16-bit pairs |
| (V)PAND / PANDN / POR / PXOR | `66 0F DB / DF / EB / EF /r` | Bitwise logical on 128-bit |
| (V)PSLLW/D/Q / PSRLW/D/Q / PSRAW/D | `66 0F F1â€“F3 / D1â€“D3 / E1â€“E2 /r` | Shift packed integers |
| (V)PSLLDQ / PSRLDQ | `66 0F 73 /7 ib / 73 /3 ib` | Shift double quadword left/right by bytes |
| (V)PCMPEQB/W/D | `66 0F 74â€“76 /r` | Compare packed for equality |
| (V)PCMPGTB/W/D | `66 0F 64â€“66 /r` | Compare packed greater-than (signed) |
| (V)PUNPCKLBW/WD/DQ / PUNPCKHBW/WD/DQ | `66 0F 60â€“62 / 68â€“6A /r` | Unpack low/high data elements |
| (V)PACKSSWB / PACKSSDW / PACKUSWB | `66 0F 63 / 6B / 67 /r` | Pack with saturation |
| (V)PSHUFD / PSHUFHW / PSHUFLW | `66 0F 70 / F3 0F 70 / F2 0F 70 /r ib` | Shuffle dwords/high-words/low-words |
| (V)PMOVMSKB r32, xmm | `66 0F D7 /r` | Move byte mask to integer register |
| (V)MASKMOVDQU | `66 0F F7 /r` | Masked store using byte mask |
| (V)PINSRW xmm, r32/m16, imm8 | `66 0F C4 /r ib` | Insert word |
| (V)PEXTRW r32, xmm, imm8 | `66 0F C5 /r ib` | Extract word |
| (V)PSADBW xmm, xmm/m128 | `66 0F F6 /r` | Sum of absolute differences |
| (V)PAVGB / PAVGW | `66 0F E0 / E3 /r` | Packed average unsigned byte/word |
| (V)PMAXUB / PMAXSW | `66 0F DE / EE /r` | Packed max unsigned byte / signed word |
| (V)PMINUB / PMINSW | `66 0F DA / EA /r` | Packed min unsigned byte / signed word |

### **Conversion**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)CVTPD2PS / CVTPS2PD | `66 0F 5A / 0F 5A /r` | Convert between packed double and single FP |
| (V)CVTSD2SS / CVTSS2SD | `F2 0F 5A / F3 0F 5A /r` | Convert scalar double/single FP |
| (V)CVTDQ2PD / CVTPD2DQ | `F3 0F E6 / 66 0F E6 /r` | Convert packed 32-bit int â†” double FP |
| (V)CVTDQ2PS / CVTPS2DQ | `0F 5B / 66 0F 5B /r` | Convert packed 32-bit int â†” single FP |
| (V)CVTSI2SD r/m32 | `F2 0F 2A /r` | Convert scalar 32-bit int â†’ double FP |
| (V)CVTSD2SI r32 | `F2 0F 2D /r` | Convert scalar double FP â†’ 32-bit int |
| (V)CVTTPD2DQ / CVTTPS2DQ | `66 0F E6 / F3 0F 5B /r` | Convert with truncation |

### **Non-Temporal Stores**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)MOVNTPD m128, xmm | `66 0F 2B /r` | Non-temporal store packed double |
| (V)MOVNTDQ m128, xmm | `66 0F E7 /r` | Non-temporal store 128-bit integer |

---

## **Part V â€” SSE3 / SSSE3 / SSE4 (2004â€“2008)**

### **SSE3 â€” 13 new instructions (Prescott 2004\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)ADDSUBPS / ADDSUBPD | `F2 0F D0 / 66 0F D0 /r` | Alternating add/subtract on packed FP |
| (V)HADDPS / HADDPD | `F2 0F 7C / 66 0F 7C /r` | Horizontal add of adjacent pairs |
| (V)HSUBPS / HSUBPD | `F2 0F 7D / 66 0F 7D /r` | Horizontal subtract of adjacent pairs |
| (V)MOVDDUP xmm, xmm/m64 | `F2 0F 12 /r` | Move and duplicate low double FP to both lanes |
| (V)MOVSHDUP / MOVSLDUP | `F3 0F 16 / F3 0F 12 /r` | Move and duplicate high/low single FP |
| LDDQU xmm, m128 | `F2 0F F0 /r` | Load 128 bits; may cross cache line boundaries |

### **SSSE3 â€” 16 new instructions (Penryn 2007\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)PSHUFB xmm, xmm/m128 | `66 0F 38 00 /r` | Shuffle bytes per control mask |
| (V)PHADDW / PHADDD | `66 0F 38 01 / 02 /r` | Horizontal add packed 16/32-bit integers |
| (V)PHSUBW / PHSUBD | `66 0F 38 05 / 06 /r` | Horizontal subtract packed 16/32-bit integers |
| (V)PHADDSW / PHSUBSW | `66 0F 38 03 / 07 /r` | Horizontal add/subtract with saturation |
| (V)PMADDUBSW | `66 0F 38 04 /r` | Multiply unsigned bytes by signed bytes; add pairs |
| (V)PMULHRSW | `66 0F 38 0B /r` | Packed 16-bit multiply with rounding shift |
| (V)PSIGNB / PSIGNW / PSIGND | `66 0F 38 08 / 09 / 0A /r` | Negate/zero/keep sign of elements |
| (V)PALIGNR xmm, xmm/m128, imm8 | `66 0F 3A 0F /r ib` | Concatenate and right-shift by bytes |
| (V)PABSB / PABSW / PABSD | `66 0F 38 1C / 1D / 1E /r` | Absolute value of packed integers |

### **SSE4.1 â€” 47 new instructions (Penryn/Nehalem 2007\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)PBLENDW xmm, xmm/m128, imm8 | `66 0F 3A 0E /r ib` | Blend 16-bit words using immediate mask |
| (V)BLENDPS / BLENDPD | `66 0F 3A 0C / 0D /r ib` | Blend single/double FP using immediate mask |
| (V)PBLENDVB / BLENDVPS / BLENDVPD | `66 0F 38 10 / 14 / 15 /r` | Variable blend using XMM0 as mask |
| (V)PMULLD | `66 0F 38 40 /r` | Multiply packed 32-bit integers; keep low 32 bits |
| (V)PMULDQ | `66 0F 38 28 /r` | Multiply low 32-bit signed integers to 64-bit |
| (V)PMINSD / PMINSB | `66 0F 38 39 / 38 /r` | Min signed dword / signed byte |
| (V)PMAXSD / PMAXSB | `66 0F 38 3D / 3C /r` | Max signed dword / signed byte |
| (V)PMINUD / PMINUW | `66 0F 38 3B / 3A /r` | Min unsigned dword/word |
| (V)PMAXUD / PMAXUW | `66 0F 38 3F / 3E /r` | Max unsigned dword/word |
| (V)PMOVSXBW/BD/BQ/WD/WQ/DQ | `66 0F 38 20â€“25 /r` | Sign-extend smaller integer to larger |
| (V)PMOVZXBW/BD/BQ/WD/WQ/DQ | `66 0F 38 30â€“35 /r` | Zero-extend smaller integer to larger |
| (V)DPPS / DPPD xmm, xmm/m, imm8 | `66 0F 3A 40 / 41 /r ib` | Dot product of packed single/double FP |
| (V)ROUNDPS / ROUNDPD / ROUNDSS / ROUNDSD | `66 0F 3A 08â€“0B /r ib` | Round FP with specified rounding mode |
| (V)INSERTPS xmm, xmm/m32, imm8 | `66 0F 3A 21 /r ib` | Insert single FP value |
| (V)PINSRB / PINSRD / PINSRQ | `66 0F 3A 20 / 22 / REX.W 22 /r ib` | Insert byte/dword/qword |
| (V)PEXTRB / PEXTRD / PEXTRQ | `66 0F 3A 14 / 16 / REX.W 16 /r ib` | Extract byte/dword/qword |
| (V)EXTRACTPS | `66 0F 3A 17 /r ib` | Extract single FP element |
| (V)PCMPEQQ | `66 0F 38 29 /r` | Compare packed 64-bit integers for equality |
| (V)PCMPGTQ | `66 0F 38 37 /r` | Compare packed 64-bit integers greater-than |
| (V)MPSADBW xmm, xmm/m128, imm8 | `66 0F 3A 42 /r ib` | Multiple sum of absolute differences |
| (V)PHMINPOSUW xmm, xmm/m128 | `66 0F 38 41 /r` | Find minimum unsigned word and its index |
| MOVNTDQA xmm, m128 | `66 0F 38 2A /r` | Non-temporal load aligned 128-bit integer |

### **SSE4.2 â€” 7 new instructions (Nehalem 2008\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| (V)PCMPISTRM / PCMPISTRI | `66 0F 3A 62 / 63 /r ib` | Compare implicit-length strings; result to XMM0 or ECX |
| (V)PCMPESTRM / PCMPESTRI | `66 0F 3A 60 / 61 /r ib` | Compare explicit-length strings |
| (V)PCMPGTQ | `66 0F 38 37 /r` | Compare packed 64-bit signed greater-than |

---

## **Part VI â€” AVX (Sandy Bridge 2011\)**

256-bit YMM registers. Three-operand non-destructive encoding via **VEX prefix**. Most legacy SSE instructions gain a `V` prefix variant that writes the full 256-bit register (zeroing upper bits).

### **New Instructions in AVX (not present in SSE)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| VBROADCASTSS / VBROADCASTSD | `VEX 0F 38 18 / 19 /r` | Broadcast scalar FP to all lanes |
| VBROADCASTF128 ymm, m128 | `VEX 0F 38 1A /r` | Broadcast 128-bit value across 256-bit register |
| VINSERTF128 ymm, ymm, xmm/m128, imm8 | `VEX 0F 3A 18 /r ib` | Insert 128-bit lane into 256-bit register |
| VEXTRACTF128 xmm/m128, ymm, imm8 | `VEX 0F 3A 19 /r ib` | Extract 128-bit lane from 256-bit register |
| VPERMILPS / VPERMILPD | `VEX 0F 38 0C / 0D /r` | Permute single/double FP within 128-bit lanes |
| VPERM2F128 ymm, ymm, ymm/m256, imm8 | `VEX 0F 3A 06 /r ib` | Permute two 128-bit lanes across 256-bit registers |
| VTESTPS / VTESTPD | `VEX 0F 38 0E / 0F /r` | Bitwise test of sign bits in packed FP |
| VZEROALL | `VEX 0F 77` | Zero all YMM registers (upper 128 bits) |
| VZEROUPPER | `VEX 0F 77 (L=0)` | Zero upper 128 bits of all YMM registers |
| VMASKMOVPS / VMASKMOVPD | `VEX 0F 38 2Câ€“2F /r` | Conditional load/store based on sign bit mask |

---

## **Part VII â€” AVX2 (Haswell 2013\)**

Extends integer SIMD to 256-bit. Most SSE integer operations gain 256-bit `V` variants.

### **Key New Instructions in AVX2**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| VPBROADCASTB/W/D/Q | `VEX 0F 38 78â€“7B /r` | Broadcast integer element to all lanes |
| VBROADCASTI128 ymm, m128 | `VEX 0F 38 5A /r` | Broadcast 128-bit integer across 256-bit register |
| VINSERTI128 / VEXTRACTI128 | `VEX 0F 3A 38 / 39 /r ib` | Insert/extract 128-bit integer lane |
| VPERM2I128 | `VEX 0F 3A 46 /r ib` | Permute two 128-bit integer lanes |
| VPERMD / VPERMQ | `VEX 0F 38 36 / 0F 00 /r` | Permute dwords/qwords across entire 256-bit register |
| VPERMPS | `VEX 0F 38 16 /r` | Permute single FP across 256-bit register |
| VGATHERDPS / VGATHERDPD | `VEX 0F 38 92â€“93 /r` | Gather packed FP using 32/64-bit indices |
| VPGATHERDD / VPGATHERDQ | `VEX 0F 38 90 / 91 /r` | Gather packed integers |
| VPSLLVD / VPSLLVQ / VPSRLVD / VPSRLVQ | `VEX 0F 38 47 / 90 / 45 / 91 /r` | Variable logical shift per element |
| VPSRAVD | `VEX 0F 38 46 /r` | Variable arithmetic shift right per element |
| VPMASKMOVD / VPMASKMOVQ | `VEX 0F 38 8C / 8E /r` | Masked load/store |
| VPBLENDD | `VEX 0F 3A 02 /r ib` | Blend dwords using immediate mask |
| VPMOVSX\* / VPMOVZX\* (256-bit) | extended opcodes | Sign/zero extend to full 256-bit |

---

## **Part VIII â€” FMA (Fused Multiply-Add) Instructions (Haswell 2013\)**

Three-operand fused multiply-add; single rounding step; no intermediate rounding.

Suffix: `132`\=`dest = src1*dest + src2` Â· `213`\=`dest = src1*dest + src3` Â· `231`\=`dest = src2*src3 + dest`

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| VFMADD132/213/231PS/PD | `VEX 0F 38 98â€“99 / A8â€“A9 / B8â€“B9 /r` | Fused multiply-add packed single/double FP |
| VFMADD132/213/231SS/SD | `VEX 0F 38 99 / A9 / B9 /r` (scalar) | Fused multiply-add scalar single/double FP |
| VFMSUB132/213/231PS/PD | various | Fused multiply-subtract |
| VFNMADD132/213/231PS/PD | various | Fused negated-multiply-add |
| VFNMSUB132/213/231PS/PD | various | Fused negated-multiply-subtract |
| VFMADDSUB132/213/231PS/PD | `VEX 0F 38 96â€“97 / A6â€“A7 / B6â€“B7 /r` | Alternating fused multiply-add/subtract |
| VFMSUBADD132/213/231PS/PD | various | Alternating fused multiply-subtract/add |

---

## **Part IX â€” AVX-512 (Knights Landing 2016+)**

512-bit ZMM registers (ZMM0â€“ZMM31). **EVEX prefix** encoding. Opmask registers K0â€“K7 enable per-lane masking. Only AVX-512F is mandatory; all others are optional extensions.

### **AVX-512 Sub-extensions**

| Extension | Description | First Intel CPU |
| ----- | ----- | ----- |
| AVX-512F | Foundation â€” core 512-bit instructions | Knights Landing |
| AVX-512CD | Conflict detection | Knights Landing |
| AVX-512BW | Byte & word integer operations | Skylake-X |
| AVX-512DQ | Dword & qword operations | Skylake-X |
| AVX-512VL | 128/256-bit vector length variants | Skylake-X |
| AVX-512IFMA | 52-bit integer FMA | Cannon Lake |
| AVX-512VBMI | Byte manipulation | Cannon Lake |
| AVX-512VBMI2 | More byte manipulation | Ice Lake |
| AVX-512VNNI | Vector Neural Network Instructions (dot products) | Ice Lake |
| AVX-512BITALG | Bit algorithms (VPOPCNT, etc.) | Ice Lake |
| AVX-512VPOPCNTDQ | Population count dword/qword | Ice Lake |
| AVX-512BF16 | BFloat16 support | Cooper Lake |
| AVX-512FP16 | Half-precision FP | Sapphire Rapids |
| AVX-512VP2INTERSECT | Intersection of two sets of integers | Tiger Lake |
| AVX-512GFNI | Galois Field New Instructions | Ice Lake |
| AVX-512VAES | Vector AES | Ice Lake |
| AVX-512VPCLMULQDQ | Vector carry-less multiply | Ice Lake |

### **Selected AVX-512F Instructions (new functionality)**

| Mnemonic | Description |
| ----- | ----- |
| VSCATTERDD/DQ/QD/QQ | Scatter integers to non-contiguous memory (inverse of gather) |
| VSCATTERDPS/DPD/QPS/QPD | Scatter FP to non-contiguous memory |
| VFPCLASS\*PS/PD/SS/SD | Test FP classification (zero, NaN, inf, denorm, etc.) |
| VRANGEPS/PD/SS/SD | Compute range (min/max with sign selection) |
| VREDUCEPS/PD/SS/SD | Reduce FP to fractional portion |
| VRNDSCALEPS/PD/SS/SD | Round to number of fractional bits |
| VGETMANTPS/PD/SS/SD | Extract mantissa |
| VGETEXPPSS/PD/SS/SD | Extract exponent |
| VFIXUPIMMPS/PD/SS/SD | Fix up special FP values (NaN, inf, etc.) |
| VEXPANDPS/PD / VPEXPANDD/Q | Load sparse elements from memory |
| VCOMPRESSPS/PD / VPCOMPRESSD/Q | Store selected elements to contiguous memory |
| VPTERNLOGD/Q | Ternary bitwise logic (3-input truth table per bit) |
| VPCONFLICTD/Q | Detect conflicts (duplicates) within vector |
| VPLZCNTD/Q | Count leading zeros per element |

### **Opmask Instructions**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| KMOVB/W/D/Q k, k/r/m | `VEX 0F 90â€“93 /r` | Move opmask register |
| KANDW/B/D/Q / KANDNW/B/D/Q | `VEX 0F 41 / 42 /r` | AND / AND-NOT opmask registers |
| KORW/B/D/Q / KXORW/B/D/Q | `VEX 0F 45 / 47 /r` | OR / XOR opmask registers |
| KNOTW/B/D/Q | `VEX 0F 44 /r` | NOT opmask register |
| KORTESTW/B/D/Q | `VEX 0F 98 /r` | Test opmask (sets EFLAGS) |
| KTESTW/B/D/Q | `VEX 0F 99 /r` | AND test opmask (sets EFLAGS) |
| KSHIFTLW/B/D/Q / KSHIFTRW/B/D/Q | `VEX 0F 3A 32 / 30 /r ib` | Shift opmask register |
| KADDB/W/D/Q | `VEX 0F 4A /r` | Add opmask registers |
| KUNPCKBW/WD/DQ | `VEX 0F 4B /r` | Unpack opmask |

---

## **Part X â€” Cryptographic Instructions**

### **AES-NI (Westmere 2010\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| AESENC xmm, xmm/m128 | `66 0F 38 DC /r` | Perform one round of AES encryption |
| AESENCLAST xmm, xmm/m128 | `66 0F 38 DD /r` | Perform last round of AES encryption |
| AESDEC xmm, xmm/m128 | `66 0F 38 DE /r` | Perform one round of AES decryption |
| AESDECLAST xmm, xmm/m128 | `66 0F 38 DF /r` | Perform last round of AES decryption |
| AESKEYGENASSIST xmm, xmm/m128, imm8 | `66 0F 3A DF /r ib` | AES round key generation assist |
| AESIMC xmm, xmm/m128 | `66 0F 38 DB /r` | AES Inverse Mix Columns (key schedule preprocessing) |
| PCLMULQDQ xmm, xmm/m128, imm8 | `66 0F 3A 44 /r ib` | Carry-less multiply (CLMUL); used for GHASH in AES-GCM |

VEX/EVEX 256/512-bit variants are defined under AVX-512VAES: `VAESENC`, `VAESENCLAST`, `VAESDEC`, `VAESDECLAST` (operate on multiple 128-bit lanes in parallel).

### **SHA-NI (Goldmont 2016 / Zen 2019\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| SHA1RNDS4 xmm, xmm/m128, imm8 | `0F 3A CC /r ib` | 4 rounds of SHA-1 |
| SHA1NEXTE xmm, xmm/m128 | `0F 38 C8 /r` | Calculate SHA-1 W\[i\] schedule and E |
| SHA1MSG1 xmm, xmm/m128 | `0F 38 C9 /r` | SHA-1 message schedule: 4 words early |
| SHA1MSG2 xmm, xmm/m128 | `0F 38 CA /r` | SHA-1 message schedule: finalize 4 words |
| SHA256RNDS2 xmm, xmm/m128 | `0F 38 CB /r` | 2 rounds of SHA-256 (uses XMM0 implicitly) |
| SHA256MSG1 xmm, xmm/m128 | `0F 38 CC /r` | SHA-256 message schedule: sigma0 on 4 words |
| SHA256MSG2 xmm, xmm/m128 | `0F 38 CD /r` | SHA-256 message schedule: sigma1 on 4 words |

### **SHA-512 (Zen 4 2022 / Granite Rapids 2024\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| SHA512RNDS2 xmm, xmm, xmm | `VEX 0F 38 CB /r` | 2 rounds of SHA-512 |
| SHA512MSG1 xmm, xmm | `VEX 0F 38 CC /r` | SHA-512 message schedule step 1 |
| SHA512MSG2 xmm, xmm | `VEX 0F 38 CD /r` | SHA-512 message schedule step 2 |

### **SM3 / SM4 (Sapphire Rapids 2023\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| VSM3MSG1 / VSM3MSG2 | `VEX 0F 38 DA / 0F 3A DE /r ib` | SM3 message schedule |
| VSM3RNDS2 | `VEX 0F 3A DE /r ib` | 2 rounds of SM3 hash |
| VSM4KEY4 / VSM4RNDS4 | `VEX 0F 38 DA / DB /r` | SM4 key expansion / 4 rounds of SM4 encryption |

### **GFNI â€” Galois Field New Instructions (Ice Lake 2019\)**

| Mnemonic | Opcode | Description |
| ----- | ----- | ----- |
| GF2P8MULB xmm, xmm/m128 | `66 0F 38 CF /r` | Multiply in GF(2^8) |
| GF2P8AFFINEINVQB xmm, xmm/m128, imm8 | `66 0F 3A CF /r ib` | Affine transform \+ inversion in GF(2^8) |
| GF2P8AFFINEQB xmm, xmm/m128, imm8 | `66 0F 3A CE /r ib` | Affine transform in GF(2^8) |

### **Random Number Generation**

| Mnemonic | Opcode | Description | Introduced |
| ----- | ----- | ----- | ----- |
| RDRAND r16/32/64 | `0F C7 /6` | Read hardware RNG output (DRNG); CF=1 on success | Ivy Bridge / Zen |
| RDSEED r16/32/64 | `0F C7 /7` | Read true entropy source seed; CF=1 on success | Broadwell / Zen |

### **AES Key Locker (Tiger Lake 2020\)**

| Mnemonic | Description |
| ----- | ----- |
| LOADIWKEY | Load an internal wrapping key into the processor |
| ENCODEKEY128 / ENCODEKEY256 | Encode a 128/256-bit AES key into an opaque handle |
| AESENC128KL / AESDEC128KL | AES encrypt/decrypt using a 128-bit encoded key handle |
| AESENC256KL / AESDEC256KL | AES encrypt/decrypt using a 256-bit encoded key handle |
| AESENCWIDE128KL / AESDECWIDE128KL | AES encrypt/decrypt 8 XMM registers using 128-bit handle |
| AESENCWIDE256KL / AESDECWIDE256KL | AES encrypt/decrypt 8 XMM registers using 256-bit handle |

---

## **Part XI â€” Virtualization Instructions (VT-x / AMD-V)**

Virtualization instructions are privileged and operate at VMX root/non-root levels or within the Secure Arbitration Mode (SEAM). Ring designation "VMX" \= available only in VMX root mode (ring 0 or SEAM).

### **Intel VT-x (VMX)**

| Mnemonic | Opcode | Description | Ring |
| ----- | ----- | ----- | ----- |
| VMXON m64 | `F3 0F C7 /6` | Enter VMX operation (enable hypervisor) | 0 |
| VMXOFF | `NP 0F 01 C4` | Leave VMX operation | VMX |
| VMLAUNCH | `NP 0F 01 C2` | Launch VM using current VMCS | VMX |
| VMRESUME | `NP 0F 01 C3` | Resume a previously launched VM | VMX |
| VMPTRLD m64 | `NP 0F C7 /6` | Load pointer to VMCS | VMX |
| VMPTRST m64 | `NP 0F C7 /7` | Store VMCS pointer to memory | VMX |
| VMREAD r/m64, r64 | `NP 0F 78 /r` | Read a field from the current VMCS | VMX |
| VMWRITE r64, r/m64 | `NP 0F 79 /r` | Write a field to the current VMCS | VMX |
| VMCLEAR m64 | `66 0F C7 /6` | Clear (initialize) a VMCS | VMX |
| VMCALL | `NP 0F 01 C1` | Call VMM from inside VM (hypercall) | VMX non-root |
| VMFUNC | `NP 0F 01 D4` | Invoke VMX function (e.g. EPTP switching) | VMX non-root |
| INVEPT r64, m128 | `66 0F 38 80 /r` | Invalidate EPT (Extended Page Table) translations | VMX |
| INVVPID r64, m128 | `66 0F 38 81 /r` | Invalidate VPID-tagged TLB entries | VMX |

### **AMD-V (SVM)**

| Mnemonic | Opcode | Description | Ring |
| ----- | ----- | ----- | ----- |
| VMRUN | `0F 01 D8` | Load guest state from VMCB and run guest | 0 |
| VMMCALL | `0F 01 D9` | Call VMM (hypercall from guest) | guest |
| VMLOAD | `0F 01 DA` | Load additional guest state from VMCB | 0 |
| VMSAVE | `0F 01 DB` | Save additional guest state to VMCB | 0 |
| STGI | `0F 01 DC` | Set global interrupt flag (enable virtual interrupts) | 0 |
| CLGI | `0F 01 DD` | Clear global interrupt flag | 0 |
| SKINIT r32 | `0F 01 DE` | Secure Init â€” loads and launches a secure loader block | 0 |
| INVLPGA r32, r32 | `0F 01 DF` | Invalidate TLB entry for given address and ASID | 0 |

### **Intel TDX (Trust Domain Extensions) â€” selected**

| Mnemonic | Description | Ring |
| ----- | ----- | ----- |
| TDCALL | Guest calls into the TDX module (like VMCALL but for TDs) | TD guest |
| SEAMCALL | Host calls into SEAM module to manage TDs | VMX root ring 0 |
| SEAMRET | Return from SEAM call | SEAM |
| SEAMOPS | Perform SEAM operations (enumerate, manage TDs) | SEAM |

---

## **Appendix â€” Mnemonic Suffix / Type Conventions**

| Suffix | Meaning |
| ----- | ----- |
| `PS` | Packed Single-precision float (32-bit per lane) |
| `PD` | Packed Double-precision float (64-bit per lane) |
| `SS` | Scalar Single-precision float |
| `SD` | Scalar Double-precision float |
| `PH` | Packed Half-precision float (16-bit; AVX-512FP16) |
| `SH` | Scalar Half-precision float |
| `B` | Byte (8-bit integer) |
| `W` | Word (16-bit integer) |
| `D` | Doubleword (32-bit integer) |
| `Q` | Quadword (64-bit integer) |
| `DQ` | Double Quadword (128-bit) |
| `QQ` | Quad Quadword (256-bit) |
| `{k1}` | Opmask (K1â€“K7) controls which lanes are written |
| `{z}` | Zeroing masking (unwritten lanes become 0 instead of merged) |
| `{er}` | Embedded rounding control |
| `{sae}` | Suppress all exceptions |
| `bcst` | Memory broadcast (1 element broadcast to all lanes) |

---

*For SIMD instruction counts: MMX=57 Â· SSE=70 Â· SSE2=144 Â· SSE3=13 Â· SSSE3=16 Â· SSE4.1=47 Â· SSE4.2=7 Â· AVX adds 256-bit width and VEX encoding across all Â· AVX2 adds 256-bit integer Â· AVX-512F adds 512-bit width across \~200 foundation instructions with dozens more per sub-extension.*
