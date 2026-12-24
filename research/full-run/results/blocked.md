# Projects blocked by another package

Checked on crates.io on 24 Dec 2026. [blocked.tsv](blocked.tsv) lists what every release of the blocking packages requires. `blocked.py` makes it.

| Project | Needs | What rules it out |
|---|---|---|
| atuin | `rusty_paseto` 0.10.2 or later | `rusty_paserk`. Its newest release, 0.5.0, requires `rusty_paseto` ^0.8.0, and every older release requires an older one. |
| hyperswitch | `rsa` 0.10.0 or later | `openidconnect`. Every release from 3.0.0 to the newest, 4.1.0, requires `rsa` 0.7 or 0.9. Every release before 3.0.0 requires `ring` 0.14 or 0.16 instead, and all `ring` versions before 0.17.12 have their own advisory, RUSTSEC-2025-0009. |
| actix-web | `rustls` 0.23.46 or later | `tokio-rustls`. actix-web offers TLS features for `rustls` 0.20, 0.21 and 0.22. Through `actix-tls` they use `tokio-rustls` 0.23, 0.24 and 0.25, and every release of those requires the old `rustls`. |

We also asked Cargo to install the fixed versions. It refused in all three projects and named `rusty_paserk`, `openidconnect` 4.1.0, and actix-web's own `rustls` requirements.

What this does not say:
- actix-web could drop its three old TLS features. That removes public features, so we do not count it as a patch.
- atuin and hyperswitch could replace the blocking package with another one, or with their own code. We did not try that.
- A new release of a blocking package can end the block.
