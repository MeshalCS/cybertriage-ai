# Alert Closure and False-Positive Handling

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Closing an alert

An alert may be closed only when the case records a conclusion and the evidence behind it. The status options are resolved (a real issue that has been fixed) and false positive (no malicious activity).

## 2. False positives

To close an alert as a false positive, the analyst must document why the activity is benign, for example an approved change ticket or a confirmed owner action.

Critical alerts follow the two-person rule: a second analyst must review the evidence and agree before a critical alert is closed as a false positive. One analyst alone may not close a critical alert as a false positive.

## 3. Resolved alerts

An alert marked resolved must include a short root-cause note and the action taken.

## 4. Tuning requests

If a detection rule produces repeated false positives, the analyst submits a tuning request to detection engineering. Analysts must not disable or edit detection rules themselves.

## 5. Reopening

If the same activity recurs on the same host within 7 days of closure, the original alert is reopened instead of opening a new one.
