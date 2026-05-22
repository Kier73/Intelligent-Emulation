# VL Atomic Persistence Math

## Ledger Law

An append-only ledger is modeled as a finite byte sequence:

```text
L = row_0 || "\n" || row_1 || "\n" || ... || row_n || "\n"
```

Each row is a canonical JSON projection:

```text
row_i = UTF8(J(record_i))
```

where `J` sorts keys, fixes separators, and projects Python containers into a
stable JSON carrier. The append operation is therefore:

```text
A(L, record) = L || UTF8(J(record) || "\n")
```

The runtime patch adds a lock coordinate `C_p` for every ledger path `p`.
Only one process can hold `C_p` while performing `A`, so concurrent writers form
a serialized sequence:

```text
L_0 -> L_1 -> ... -> L_k
```

This prevents byte interleaving without changing the logical JSONL substrate.

## Right-Edge Tail Operator

For schedulers that need only recent action evidence, the tail operator is:

```text
T_k(L) = last k complete rows of L
```

Instead of scanning every byte of `L`, the implementation seeks backward in
fixed-size chunks until it has observed enough newline separators. The physical
work becomes proportional to the right-edge window rather than the total ledger
mass.

## CAS Coordinate

The content-addressable store maps payloads to paths by:

```text
digest(P) = BLAKE2b_256(UTF8(J(P)))
path(P) = root / digest[0:2] / digest[2:4] / (digest + ".json")
```

The digest is both the identity and the storage coordinate. Repeated equivalent
payloads collapse to the same object, which matches the Virtual Layer principle
that stable shape should reopen stable address.
