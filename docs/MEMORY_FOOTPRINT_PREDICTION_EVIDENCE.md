# Memory footprint prediction evidence

## Instrumentation

The emulator can optionally record each instruction's memory reads and writes.
Tracing is disabled by default and does not alter the snapshot schema or
execution result. Each instruction trace contains source PC/opcode and the
ordered read/write addresses and values; the first source-PC read is labelled
as the opcode fetch.

## Evaluation

The open-loop benchmark uses the emulator's actual access trace only as
post-transition evaluation evidence. It does not provide future read/write
addresses to the predictor. For writes into zero page, snapshot byte position
is `7 + address`; the benchmark measures prediction accuracy and active-model
coverage specifically on those written lanes. Writes outside zero page are
counted separately because the current 263-byte snapshot does not represent
them.

This distinguishes three different questions:

1. Did the predictor forecast bytes that actually changed?
2. Did it forecast memory locations that the instruction actually wrote?
3. Did it predict those writes with an admitted recurrence model, or only by
   persistence fallback?

## Scope

Read/write traces describe the local emulator's executed access path. They are
not a hardware bus-cycle trace and do not establish cycle-accurate external
device behaviour. The trace is evaluation evidence, not a predictor input.
