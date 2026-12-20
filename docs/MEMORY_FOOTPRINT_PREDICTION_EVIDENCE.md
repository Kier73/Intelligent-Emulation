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


## Nine-variant result

The 128-step benchmark produced a critical distinction:

| Workload | Unique zero-page write addresses | Write observations | Predicted write accuracy | Recurrence-model coverage on writes |
|---|---:|---:|---:|---:|
| Linear | 1 | 32 | 100% | 0% |
| Fibonacci-style | 3 | 38 | 100% | 100% |
| Memory scatter | 26 | 26 | 0% | 0% |

The linear result is explained by persistence: the same address is written
repeatedly and its value is predicted without an admitted recurrence model.
Fibonacci's small repeated write footprint is covered by admitted models.
Scatter is the important negative result: despite 70.9–85.6% aggregate
changed-lane accuracy, the predictor got **none of the 26 actual zero-page
writes right**. Each address was written only once in the observed prefix and
the fallback retained its initial value.

This shows why aggregate byte accuracy is insufficient. The next improvement
should add an instruction-semantic store rule: for STA/STX/STY, predict the
target zero-page byte directly from the source register and effective address.
That is a deterministic transition relation, not a recurrence fit.
