# Account Compromise and Authentication Attack Response

> Synthetic training playbook. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Scope

This playbook covers brute-force attempts, password spraying, and suspicious successful sign-ins.

## 2. Automatic lockout

Ten failed sign-ins for one account within 5 minutes trigger an automatic lockout of that account for 30 minutes. The analyst checks whether the failures came from one source or many.

## 3. Brute force against one account

Repeated failures against one account from one source are treated as password guessing. Block the source address at the perimeter for 24 hours and confirm with the account owner that they were not the source.

## 4. Password spraying

A password spray is a small number of attempts against many accounts from one source. When one source targets five or more accounts, block that source at the perimeter for 24 hours and check every targeted account for a successful sign-in.

## 5. Success after failures

A successful sign-in that follows repeated failures must be treated as a possible account compromise. Within 1 hour: reset the password, revoke all sessions and tokens, and confirm that multi-factor authentication (MFA) was used. If the MFA result is missing or the MFA prompt was approved unexpectedly, escalate to Tier 2.

## 6. Service accounts

Service accounts are never locked out automatically, because a lockout would stop business services. Failures against a service account are escalated to Tier 2 directly.
