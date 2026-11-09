# Host Isolation Playbook

> Synthetic training playbook. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

Network isolation cuts a host off from the network, except from the endpoint security console, to stop an attack from spreading. Isolation interrupts the user's work, so it needs an approved reason.

## 2. When isolation is permitted

A host may be isolated when at least one of the following is true:

- malware execution on the host is confirmed;
- the host shows command-and-control traffic or regular beaconing to an unknown destination;
- the host is the source of an active data exfiltration;
- the IR Lead orders it during a confirmed incident.

A suspicious alert alone is not enough. An analyst must not isolate a host to "be safe" without one of these reasons.

## 3. Who approves

| Host type | Approval needed |
|---|---|
| Workstation or laptop | a Tier 2 analyst or above |
| Server | the Incident Response Lead |
| Domain controller or business-critical server | the IR Lead and the system owner |

Every isolation request must name the host, the reason, and the approver, and must be recorded in the case before the isolation is applied.

## 4. Before isolating

If it can be done without delaying containment, capture volatile memory first (see the evidence preservation procedure). Tell the user or system owner that the host will be isolated, unless doing so would alert an attacker.

## 5. After isolating

An isolated host is reviewed at least every 24 hours. Releasing a host from isolation requires sign-off from the same role that approved the isolation, after the cause has been removed or the host has been reimaged.
