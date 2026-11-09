# Alert Severity Classification

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

Severity decides how fast an alert must be handled (see the triage service levels) and who must be told. This policy defines the four severity levels and the rules for changing a severity.

## 2. Severity levels

**Critical.** Confirmed or very likely compromise of a privileged account; malware or ransomware execution on a server; data exfiltration indicators above 100 MB; or any alert that threatens a business-critical system.

**High.** Likely malicious activity limited to one workstation or one standard account; repeated authentication failures that suggest password guessing; unexpected privilege changes; or suspicious script execution with network activity.

**Medium.** Suspicious activity with a plausible benign explanation, such as an executable launched from a downloads folder by a known user, or a connection to an unusual but not known-bad destination.

**Low.** Activity that is very likely benign or already blocked by a control, such as a script blocked by policy, or a sign-in from a new device that passed multi-factor authentication.

## 3. Changing a severity

An analyst may **raise** the severity of an alert at any time, without approval, when new evidence justifies it.

**Lowering** a severity requires approval from the shift lead and a written reason in the case. A critical alert can only be lowered after a second analyst has reviewed the evidence.

When new evidence arrives, the severity must be re-assessed within 24 hours.

## 4. Detection-rule defaults

Detection rules assign a default severity. Analysts must not change a rule's default severity directly; they submit a tuning request to detection engineering instead (see the alert closure and false-positive policy).
