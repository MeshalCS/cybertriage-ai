# Phishing Response Playbook

> Synthetic training playbook. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Scope

This playbook covers emails reported by users or flagged by the mail gateway as possible phishing.

## 2. Analysis

1. Review the message headers to check the sender's domain and the mail path.
2. Open links and attachments only in the sandbox, never on an analyst workstation.
3. Decide whether the message is malicious, suspicious, or benign, and record the reason.

## 3. Containment

If the message is malicious:

- block the sender domain and any malicious links at the mail gateway;
- search all mailboxes for copies of the same message within 1 hour, and remove them;
- if a user opened an attachment, check that user's workstation for related alerts.

## 4. If credentials were entered

If a user typed their password into a phishing page, the account is treated as compromised. Within 30 minutes the SOC must force a password reset and revoke all active sessions and tokens for the account. Then check the account's sign-in history for access from unfamiliar locations since the email arrived.

## 5. Closing the loop

Tell the reporting user the outcome. Send a short summary to the security awareness team so the example can be used in training.
