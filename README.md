# Matoi catalog

Small, signed update-source rules for [Matoi](https://github.com/kitsuyui/matoi).
The catalog contains public identifiers and source selectors. It contains no
machine inventory, version telemetry, installers or executable rules.

## Data

Edit `catalog.json`. The published file is `catalog.signed`. Its first line
is the base64 Ed25519 signature followed by one LF, then the exact JSON bytes.
The signed message is UTF-8 `matoi-catalog-v1` followed by one LF and those
JSON bytes. Matoi pins the public key in its own source. Reading a key from
the same server as the payload would not authenticate the publisher.

The version 1 schema supports up to 512 unique bundle IDs and a 128 KiB
signed file. Times are UTC. Each change requires a larger positive serial,
including reverts and renewals. The maximum validity period is 366 days.

| Kind | Value and scope |
| --- | --- |
| sparkle | HTTPS appcast URL on a client-approved host |
| cask | Homebrew Cask token, subject to the current index and platform checks |
| github | Public owner/repository with numeric stable tags and Mac disk images marked for the current CPU |
| successor | Numeric App Store product ID for a separate successor, only after a missing Mac listing |
| noSource | Empty string for components managed with another app |

The initial feed mappings cover Codex, Ghostty and the standalone Tailscale build.
The additional rules use [VOICEVOX releases](https://github.com/VOICEVOX/voicevox/releases)
and [Apple's transition guidance](https://support.apple.com/en-us/126151) for
[Keynote](https://apps.apple.com/app/id361285480),
[Numbers](https://apps.apple.com/app/id361304891) and
[Pages](https://apps.apple.com/app/id361309726).
Do not mix store and standalone channels.

## Verify and publish

Use macOS with Swift 6. Anyone can run `make test`. Verification uses
`public-key.txt` and does not access the signing key. Compare the key with
the pin in the client when auditing a checkout.

1. Review the rules against official sources. Increment `serial`, set
   `issued` to the current UTC time and set an explicit `expires` date.
2. On the signing Mac, review the tool and the diff before running
   `make sign`. The signing tool uses a dedicated device-local Keychain item.
   Rebuilding the tool may cause macOS to request Keychain access again.
3. Run `make test`, inspect both files and publish them together on `main`.
   Clients check the fixed raw GitHub URL during normal update checks.
4. Review and renew before expiry, even if the rules remain unchanged. Weekly
   CI fails within 30 days of expiry. Keep a separate renewal reminder.
   [GitHub can disable scheduled workflows after 60 days of inactivity](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).
   CI cannot publish or renew a signature.

`make init` is only for a new independent publisher without an existing key.
It generates a local key once and exports only its public key. A lost or
compromised key requires shipping a reviewed new client pin and baseline.
Do not trust a key replacement supplied by a catalog update.
