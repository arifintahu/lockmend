# Lockmend: pitch and go-to-market

**AI can write a security patch in minutes. Lockmend pays for the patches that survive proof.**

`cargo update` left a known vulnerability in 66 of 108 affected popular Rust projects (61%). Fixing the rest often means changing code, and a change can break the project without anyone noticing. On Lockmend, miners compete to submit a working patch, validators rebuild the project and re-run its original tests, and rival miners can win by proving that a better-ranked patch is broken. The result is a patch with a record that anyone can replay.

Lockmend is live on Bittensor testnet as **NetUID 774**. [Demo video](https://youtu.be/rzIOs2B79FA) · [Code](https://github.com/arifintahu/lockmend)

## The problem

| What we measured | Result |
|---|---|
| Popular Rust projects with a lockfile that contain a known vulnerability (25 December 2026) | 180 of 235 |
| Affected projects still vulnerable after `cargo update` | 66 of 108 |
| Projects that no automatic upgrade could fix, among 11 we could build and test | 11 of 11 |

These are vulnerable versions in dependency files. They do not prove that a project can be attacked: of the eight newest tasks we solved, only one project looks clearly exposed. Teams still have to answer for each finding, by fixing it or by explaining why it is safe.

[Method and data](../research/gate1/README.md) · [The 11 projects](../research/full-run/README.md)

## Why not one AI model plus Dependabot?

GitHub already offers this. Since April 2026, a Dependabot alert can be assigned to an AI agent that opens a draft pull request. GitHub also [warns](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation) that these fixes are not always correct and need review. **Writing the patch is no longer the hard part. Trusting it is.**

We saw this ourselves. One strong AI model has fixed five of our 11 test projects so far. In four of those five, its first patch had a problem:

- Two lost tests that used to pass.
- Two passed our check, but left code elsewhere in the project that no longer compiled.

Later, a patch for `zed` passed every test and still broke another package. We changed the checker, and it now rejects that patch.

Lockmend adds what a single agent does not have:

1. **A rival with a reason to break the patch.** If a miner proves that the leading patch is broken, the next patch wins. On testnet, the smallest patch passed every automatic check but could no longer unpack zip files. Only a rival's test removed it. We wrote both patches and the test, so this shows that the rule works, not yet that rivals find damage by themselves.
2. **A result that does not depend on trusting the author.** The task, patch and verdict can be replayed with one command and no key.
3. **Any model can compete.** Miners choose their own tools. A better model is a stronger miner, not a threat to the subnet.

**What we have not proven:** that many miners beat one good model. All miners so far are ours. Testing this with outside miners is the first goal of the roadmap.

## Why Bittensor

Good patches are expensive to find and cheap to check: a check takes 2 to 18 minutes on 5 CPU cores and 8 GB of memory for the eight newest tasks. The network supplies what the product needs: a reward for competing solvers, a public record of who sealed a patch first, and several validators that can check the same result.

The [reward design](reward-design.md) pays one winner per task, so extra identities do not earn extra shares. It [ran on testnet](../subnet/README.md#testnet) on 27 December 2026 with our own two miners.

## Alternatives

| Option | What it does | What is missing for this problem |
|---|---|---|
| `cargo update`, Dependabot version updates | Raises versions | Does not change code when an upgrade breaks it |
| Dependabot with an AI agent | Writes a draft fix and tries to repair failing tests | The owner still has to judge the fix |
| [Snyk](https://docs.snyk.io/supported-languages/supported-languages-list/rust) | Finds vulnerable packages | For Rust, open-source checks work only through a dependency list (SBOM) or its API |
| [Seal Security](https://aws.amazon.com/marketplace/pp/prodview-sdfkmhja6g32a) | Sells patched versions of libraries | A different route: it replaces the library, not the project's code. We could not confirm Rust support |
| [Bitsec, SN60](https://github.com/Bitsec-AI/subnet) | A Bittensor subnet for finding and fixing vulnerabilities in code | Focuses on new flaws in a project's own code. We fix known ones in its dependencies |

Snyk's own agent passes 90.2% of [its benchmark](https://arxiv.org/pdf/2610.17374), which has no Rust. We expect strong competition in writing patches, so our product is the proof.

## Go-to-market

*This is a plan. We have not talked to customers yet, and nobody has paid for a patch.*

**First customer: companies that ship products built on public Rust projects.** The code is already public, so miners can see it. The buyer is the person who has to close security findings before a release or a customer review. Private code comes later, because miners would have to read it.

**Why now.** Since 11 September 2026, the EU Cyber Resilience Act makes manufacturers [report actively exploited vulnerabilities](https://cms.law/en/int/legal-updates/ready-respond-report-the-cyber-resilience-act-s-reporting-regime-is-here) in their products. The full rules apply from 11 December 2027. We expect this to raise the value of documented fixes.

**How we reach them**

1. **Lead with a result.** Our daily scan already shows which popular projects have findings that automatic upgrades cannot fix. We contact the companies that depend on them with one specific finding and a replayable patch.
2. **Win maintainers first.** Patches for public projects are free for their maintainers. A merged patch is our best evidence. We ask before we send anything, because nobody wants unrequested automated pull requests.
3. **Recruit miners where they are:** Bittensor builders and people who already write Rust or run coding agents. The local demo needs no wallet.

**How it earns money.** A company sponsors a task on a public project and pays only when a patch passes the checks and the challenge period. The patch stays public. For comparison, Seal Security lists $50,000 a year for up to 500 patches, or $100 each at full use. We will set a price after customer interviews.

**Market size.** Not measured yet. What we know is supply: from one daily snapshot, the finder tried 30 new candidates and produced 8 usable tasks. 18 of the others did not run in our container, so supporting more projects is the quickest way to grow. The method can extend to other languages that have lockfiles and tests, but only Rust is built.

## Roadmap to mainnet

| Step | Done when |
|---|---|
| **By 19 January 2027** | The new reward round runs on testnet (done on 27 December 2026), at least one outside miner takes part, and we have talked to 5 maintainers or security leads |
| **Prove demand** | 3 patches merged by their maintainers, and 1 company agrees to sponsor a task |
| **Prove competition** | 5 outside miners and 2 outside validators. On the same tasks, their best patches beat those of one strong AI model |
| **Mainnet** | Both proofs hold, and fresh tasks arrive fast enough that none is used twice |

A new mainnet subnet locks TAO that is not refunded. The [default minimum is 1,000 TAO](https://www.bittensor.com/docs/guides/subnets), and the live price can be higher. Emission then depends on demand for the subnet's token, so we will not register before the proofs above.

## Main risks

- **One good agent may be enough.** Then the checker and the challenges are the product, and the subnet is not needed. The competition test above decides this.
- **Hidden damage.** Tests cannot prove that nothing else changed. Challenges reduce this risk only if a rival finds the damage.
- **Slow human review.** Patches that change tests need a person's approval. That does not scale yet.
- **Findings in other packages.** 212 of the 367 fixable findings (58%) sit behind another package. We do not pay for those fixes yet.
