# Matoi catalog

A small, public list of exceptions for [Matoi](https://github.com/kitsuyui/matoi).
[The JSON file](catalog.json) maps bundle IDs to update sources or separate
successor products. Version numbers come directly from the sources at check time.
It contains no installed app inventory, download commands or executable rules.

## What the evidence establishes

The `evidence` field points to a publisher page that a reviewer can inspect.
[The verifier](verify.py) also queries the corresponding public metadata.
It does not download any packages.

| App | Evidence and checks |
| --- | --- |
| Codex | The [desktop download](https://learn.chatgpt.com/docs/app) links to Codex.dmg in the same OpenAI directory as the [Codex feed](https://persistent.oaistatic.com/codex-app-prod/appcast.xml). The feed must identify Codex and have a versioned archive in that directory. |
| Ghostty | A Mac image on the [download page](https://ghostty.org/download) must appear in the [Ghostty feed](https://release.files.ghostty.org/appcast.xml). |
| Tailscale | A standalone Mac archive on the [stable package page](https://pkgs.tailscale.com/stable/) must appear in its [feed](https://pkgs.tailscale.com/stable/appcast.xml). This rule excludes the Store build. |
| VOICEVOX | The [project site](https://voicevox.hiroshiba.jp/) must link to [VOICEVOX/voicevox](https://github.com/VOICEVOX/voicevox). Its latest stable release must carry Mac disk images for ARM and Intel. |
| Keynote | [Apple's migration guidance](https://support.apple.com/en-us/126151) and [product 361285480](https://apps.apple.com/app/id361285480) identify the separate successor com.apple.Keynote. |
| Numbers | [Apple's migration guidance](https://support.apple.com/en-us/126151) and [product 361304891](https://apps.apple.com/app/id361304891) identify the separate successor com.apple.Numbers. |
| Pages | [Apple's migration guidance](https://support.apple.com/en-us/126151) and [product 361309726](https://apps.apple.com/app/id361309726) identify the separate successor com.apple.Pages. |

For Apple products, the lookup must match the exact product ID, Apple developer
ID and new bundle ID. A successor is only a link for an unlisted older app.
The legacy bundle IDs and choice of channel require human review. Publisher
pages can change or become unavailable. Successful checks cannot establish
binary safety, authenticate a maintainer or prove what a particular Mac runs.

## Review a change

Use Python 3.9+ with the standard library. Run `make test` offline, followed by
`make check-sources` for live verification. CI runs both on pull requests,
pushes to main, manual runs and Mondays. A failed live check needs investigation.
CI cannot change the catalog and a push to main is visible before checks finish.

1. Check the bundle ID and distribution channel against the installed product.
   Record the exact HTTPS source page in `evidence` and explain the link here.
2. Edit `catalog.json` (schema 2, at most 128 KiB and 512 rules). Increment
   the positive integer `serial` on every change, including reversions.
   Only `sparkle`, `github` and `successor` are accepted.
3. Review the independent bindings and endpoints in `verify.py` and the
   corresponding negative tests. A change to the JSON alone cannot authorize
   new CI requests. Requests have a size limit, timeout and no redirects.
4. Review the diff and CI results before merging. The client fetches plain
   JSON over HTTPS. It keeps a bundled baseline, checks routing changes locally
   and never fetches evidence pages. No signing ceremony or timed renewal is
   required. Versions of Matoi before 0.4 need an updated client for this format.
