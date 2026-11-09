# Data Exfiltration Response Playbook

> Synthetic training playbook. Fictional organisation: CyberTriage Training SOC. Not a real policy.

## 1. Indicators

Treat the following as data exfiltration indicators:

- an outbound transfer of more than 100 MB to an unapproved destination within 1 hour;
- creation of a large archive followed by an outbound connection from the same host;
- a bulk read of many files by one account followed by outbound traffic.

## 2. Immediate actions

1. Block the destination at the proxy or firewall.
2. Preserve the proxy, firewall and DNS logs for the affected host for at least 90 days.
3. Identify what data may have left: which files, from which share, and whether personal data is involved.

## 3. Privacy and legal

If personal data may be involved, the IR Lead must inform the privacy officer within 24 hours. The legal team decides whether a regulator or the affected people must be notified; in this fictional organisation the regulatory notification deadline is 72 hours after the incident is confirmed.

## 4. Communication

Do not contact the destination's owner, customers, or any external party about a suspected exfiltration without approval from the legal team. Follow the incident communication policy.
