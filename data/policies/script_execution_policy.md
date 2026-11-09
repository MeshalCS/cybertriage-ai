# Script Execution Policy (PowerShell and Script Hosts)

> Synthetic training policy. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Purpose

Attackers often abuse PowerShell and the Windows script hosts. This policy limits how scripts may run and says which script activity the SOC must treat as suspicious.

## 2. Workstations

- Workstations run PowerShell with the AllSigned execution policy: only scripts signed by the organisation's code-signing certificate may run.
- Encoded commands (the `-EncodedCommand` parameter) are prohibited for all users on workstations.
- Office applications such as Word or Excel must not start PowerShell. An encoded PowerShell command started by an Office application is classified as critical.

## 3. Script hosts

The Windows script hosts (wscript.exe and cscript.exe) launching PowerShell is treated as suspicious and investigated as high severity, because it is a common malware delivery pattern.

## 4. Administrators

Administrators run administrative scripts only from the hardened jump host, never from their everyday workstation. Unsigned scripts found in temporary folders are treated as suspicious, whoever ran them.

## 5. Logging

PowerShell script block logging and module logging must be enabled on every host. PowerShell logs are kept for 180 days.
