# Security policy

## Supported versions

Use the latest published package for your channel. Experimental pre-releases are intended for development and testing.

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
- Use the project's GitHub Releases. Manager downloads require a published asset with a matching
  GitHub SHA-256, byte count, package manifest and update channel. For packages you select manually,
  the preview reports the provenance comparison so you can also use your own builds.
- A release tag runs the complete test workflow on its commit before packages become public.
  Maintainers should protect the GitHub account with two-factor authentication. GitHub provides
  the asset digests used by the Manager and the release workflow.
