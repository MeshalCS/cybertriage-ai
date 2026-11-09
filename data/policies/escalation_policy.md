# Escalation Policy

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

This policy says when an analyst must hand an alert to a more senior role, and who must be notified about confirmed incidents.

## 2. Tier 1 to Tier 2

A Tier 1 analyst must escalate an alert to Tier 2 when any of the following is true:

- the alert severity is high or critical;
- triage has taken more than 30 minutes without a working conclusion;
- three or more related alerts have been raised on the same host or account within 24 hours;
- the alert involves a privileged account, a server, or a possible data exfiltration.

## 3. Tier 2 to the Incident Response Lead

A Tier 2 analyst escalates to the Incident Response (IR) Lead when a critical incident is confirmed, when containment of a server is needed, or when the SOC cannot meet a triage deadline for a critical alert.

## 4. Notifying the CISO

The IR Lead must notify the Chief Information Security Officer (CISO) within 2 hours of confirming a critical incident. For a confirmed incident involving personal data, the IR Lead also informs the privacy officer (see the data exfiltration response playbook).

## 5. How to escalate

Escalations are recorded in the case with the time, the person escalated to, and the reason. Use the on-call phone number for critical alerts outside business hours. Never escalate through personal messaging apps, and never send alert details to personal email accounts.

## 6. De-escalation

If the senior role concludes that the alert is benign, they record the reason and return the alert to the original analyst for closure under the alert closure policy.
