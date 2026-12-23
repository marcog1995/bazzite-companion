# Security policy

## Supported versions

Only the latest release receives security fixes. Update before you report a problem.

## Report a vulnerability

Do not open a public issue for a vulnerability. Use **Security → Report a vulnerability** in the
[GitHub repository](https://github.com/marcog1995/bazzite-companion/security). If that option is not
available, open an issue that only asks for a private contact, without technical details.

Include the version, the affected component, the steps to reproduce and the impact. Never send
passwords, tokens, private keys or pairing links.

## What to know before you use Remote

- Local HTTP is not encrypted. Anyone on the same network can read or change its traffic. New pairings
  over HTTP therefore start without the permissions that type on the PC, run scripts, stream or move files.
- Local HTTPS and Tailscale HTTPS are encrypted. Use them for full remote control.
- Never forward a Remote port to the Internet.
- A paired device keeps its permissions until you revoke it in **Remote → Paired Devices**.
- Install packages only from the project's releases page. When you select an update, the Manager compares
  its SHA-256 with the value that GitHub publishes and tells you if it is different. This check depends on
  the project's GitHub account, so maintainers must protect it with two-factor authentication.
