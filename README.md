# Lockmend

A Bittensor subnet for tested security patches. Miners submit patches that remove known vulnerabilities from Rust projects. Validators rebuild each project and re-run its original tests before a patch counts.

**Demo and pitch video (2 minutes):** https://youtu.be/iTBCmYzqpHI

**Status:** early. The [daily collector](collector/README.md), a [patch checker prototype](checker/README.md), a [task finder](finder/README.md) and a [subnet demo on a private local chain](subnet/README.md) work. The checker cannot see damage that the project's tests do not cover. The subnet is live on Bittensor **testnet as NetUID 774**, with [one validator and two miners, all ours](subnet/README.md#testnet). There is no mainnet subnet. The [reward design](docs/reward-design.md), with sealed patches and challenges, ran on testnet on 27 Dec 2026: a rival's test removed a broken patch that had passed every check.

Of 108 popular Rust projects with known vulnerabilities, 66 (61%) still had at least one of them after `cargo update`. This counts vulnerable versions in dependency files. It does not show that a project can be attacked. The method, data and limits are in [research/gate1](research/gate1/README.md).

We then took 11 projects that build and test in our sandbox and that automatic upgrades could not fix. AI-written patches fixed 5 of them (45%) and kept every passing test that our planned check covers, which is not every test in each project. All 5 patches needed test edits, which a person approved. 3 projects are blocked by another package and 3 are unfinished. Results and limits: [research/full-run](research/full-run/README.md).

- [Pitch and go-to-market](docs/pitch.md): why this needs a subnet, who pays, and the road to mainnet.
- [Gate 2 build check](research/gate2/README.md): 10 projects tested before and after an automatic upgrade.
- [Mockup](docs/mockup/index.html): open it in a browser. Its projects, miners and verdicts are samples.

## Licence

Lockmend's own code and documentation are under the [MIT licence](LICENSE). Patches, tests and other files taken from or written for another project (in `checker/examples/`, `research/gate2/patches/` and `research/full-run/results/`) follow that project's licence.
