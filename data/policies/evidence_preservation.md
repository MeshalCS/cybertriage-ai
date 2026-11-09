# Evidence Preservation and Chain of Custody

> Synthetic training procedure. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

Evidence must be collected in a way that keeps it reliable, in case an incident leads to disciplinary, legal or insurance action.

## 2. Order of collection

Collect the most volatile evidence first, because it disappears when a host is shut down or isolated:

1. volatile memory (a full memory capture);
2. running processes and their command lines;
3. active network connections;
4. then a disk image or the specific files needed.

Capture memory before containment whenever it does not delay containment of an active threat.

## 3. Integrity

Every evidence file is hashed with SHA-256 at the time of collection. The hash is recorded on the chain-of-custody form and checked again whenever the evidence is moved or copied. Analysts never work on the original evidence; they analyse a verified copy.

## 4. Chain of custody

The chain-of-custody form records who collected each item, when, from which host, how it was stored, and every later transfer or access. Evidence is stored in the encrypted evidence locker. Only the SOC and the IR team have access.

## 5. Retention

Evidence is kept for 1 year after the case is closed. If the legal team places the case under a legal hold, evidence is kept until the legal team releases the hold.
