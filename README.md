# Lockmend

A Bittensor subnet for tested security patches. Miners submit patches that remove known vulnerabilities from Rust projects. Validators rebuild each project and re-run its original tests before a patch counts.

**Status:** early. The [daily collector](collector/README.md) and a [patch checker prototype](checker/README.md) work. The checker cannot see damage that the project's tests do not cover. The subnet is not built yet.

Of 108 popular Rust projects with known vulnerabilities, 66 (61%) still had at least one of them after `cargo update`. This counts vulnerable versions in dependency files. It does not show that a project can be attacked. The method, data and limits are in [research/gate1](research/gate1/README.md).

- [Gate 2 build check](research/gate2/README.md): 10 projects tested before and after an automatic upgrade.
- [Mockup](docs/mockup/index.html): open it in a browser. Its projects, miners and verdicts are samples.
