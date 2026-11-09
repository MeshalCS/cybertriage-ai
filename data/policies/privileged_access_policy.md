# Privileged Access Policy

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

Privileged accounts can change security settings and reach sensitive data. This policy controls how privileges are granted and which privilege changes the SOC must investigate.

## 2. Granting privileges

Adding an account to the Local Administrators group, or to any directory administrator role, requires an approved change ticket. The change is made inside the weekly maintenance window, Saturday 02:00 to 06:00.

A privilege change without a change ticket, or outside the maintenance window, raises a high-severity alert.

## 3. Temporary administrator rights

Temporary administrator rights may be granted for a specific task. They expire automatically after 8 hours and must be requested again if more time is needed.

## 4. Service accounts

Service account privileges are reviewed every quarter by the system owner. A service account must never be used for interactive sign-in.

## 5. Emergency (break-glass) accounts

Break-glass accounts are used only when normal administrator access is unavailable. Any use of a break-glass account must be reported to the IR Lead within 1 hour, and the password is changed after every use.
