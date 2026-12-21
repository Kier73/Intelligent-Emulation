# FileVisor / E-CPU recovery continuity gate

## Purpose

FileVisor and E-CPU each provide integrity-bound recovery checkpoints, but
their checkpoint importers correctly stop short of authorizing restoration.
This module composes those two verified projections into one explicit list
of live recovery preconditions.

It does not restore either runtime, execute or publish an operation, resolve
a route, rebind a transport, or grant authority.

## Required live checks

The gate always requires:

- FileVisor source revision revalidation;
- FileVisor journal-prefix verification;
- FileVisor artifact-availability verification;
- FileVisor interpreter/backend rebinding;
- FileVisor authority reauthorization;
- E-CPU current receiver authorization;
- E-CPU live route resolution;
- E-CPU replacement transport creation;
- E-CPU retry identity revalidation.

If the E-CPU checkpoint contains a computation DAG, the gate additionally
requires computation-DAG frontier revalidation.

The exact source repository, path, revision, source pins, capture mode and
checkpoint digests are retained in the gate plan.

## Evaluation states

| State | Meaning |
|---|---|
| `incomplete` | At least one required live check has not been supplied. |
| `blocked` | At least one supplied live check failed. |
| `ready-for-native-restore` | Every required check passed; the native restore path may now be attempted. |

Even the final state does **not** grant authority and does not mean a restore
has occurred. The native FileVisor and E-CPU runtimes must still enforce their
own authorization, route, transport, artifact and journal checks.

## Replay versus re-execution

FileVisor operations in `committed` state but not yet `published` are
reported as pending publications. The policy is to publish the already
committed result without re-executing its effect. E-CPU retry identity remains
a separate live check; it is not inferred from FileVisor operation IDs.

This gate is an explicit readiness report, not a distributed transaction
coordinator or exactly-once guarantee.
