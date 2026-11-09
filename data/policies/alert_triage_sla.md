# Alert Triage Service Levels

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose and scope

This policy sets how quickly the Security Operations Centre (SOC) must acknowledge and triage alerts. It applies to every alert in the alert queue, including alerts created by detection rules, by analysts, and by user reports.

## 2. When the clock starts

The service-level clock starts at the alert creation timestamp recorded in the alert queue, not when an analyst first opens the alert. Time spent waiting for a reply from a system owner counts towards the deadline unless the shift lead pauses the clock and records the reason in the case.

## 3. Acknowledgement and triage deadlines

| Severity | Acknowledge within | Initial triage complete within |
|---|---|---|
| Critical | 15 minutes | 1 hour |
| High | 30 minutes | 4 hours |
| Medium | 4 hours | 1 business day |
| Low | 1 business day | 3 business days |

Acknowledging an alert means assigning it to a named analyst and setting its status to investigating. Initial triage is complete when the analyst has recorded a working conclusion: likely benign, needs escalation, or confirmed incident.

## 4. Outside business hours

Critical and high alerts keep the same deadlines at night and at weekends. The on-call analyst is responsible for them. Medium and low alerts created outside business hours are acknowledged at the start of the next business day.

## 5. Missed deadlines

If an acknowledgement deadline is missed, the analyst on shift must notify the shift lead immediately. If a critical alert is not triaged within 1 hour, the shift lead must escalate it to the Incident Response Lead as described in the escalation policy. Every missed deadline is recorded in the weekly SOC metrics report.

## 6. Measurement

The SOC reports the median and 95th percentile time to acknowledge and time to triage for each severity every week. Alerts that were re-classified to a different severity are measured against the deadline of their final severity.
