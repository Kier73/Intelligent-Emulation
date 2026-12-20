# Semantic opcode context process log

## 2026-12-20

- Added a semantic context map for the opcode subset implemented by the local
  6502 emulator.
- Mapped all 87 dispatched opcode values to exact operation mnemonic,
  addressing mode, operation family, data-memory effect, and destination role.
- Added a regression that extracts opcode dispatch values from the emulator
  source and asserts exact coverage by the metadata map.
- Added pre-instruction semantic context capture and candidate features:
  operation, family, addressing mode, memory effect, destination, combined
  operation/mode, PC/operation, operation/flags, family/destination, and others.
- Kept the chronological fit/validation/test split. Semantic features are
  selected using validation only; the selected feature is refitted on the
  complete training prefix and scored on the untouched suffix.
- Full CI passed, including semantic metadata tests and all nine parameter
  variants.
- Selected abstractions varied by workload: operation family for linear, PC
  for Fibonacci-style, and destination / family-destination for scatter.
- Held-out changed-lane improvements remained +20.0 pp for linear,
  +37.1 to +39.4 pp for Fibonacci-style, and +17.4 to +17.9 pp for scatter.
  Selected models covered 20.0%, 37.1–39.4%, and about 22.1–26.9% of changed
  lane observations respectively, with 100% accuracy on covered observations.
- Scope: deterministic hand-authored emulator programs only. The metadata
  table is checked against the local dispatch implementation, not an
  independent physical 6502 conformance suite.
- Artifact:
  https://github.com/Kier73/Intelligent-Emulation/actions/runs/50663230880
