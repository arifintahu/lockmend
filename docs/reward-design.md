# Reward design

**The seven choices below were accepted by the project owner on 24 Dec 2026. None of them is built yet.** The demo uses a placeholder: a pass gets weight 1, everything else gets nothing.

## The problem to solve
A miner earns the most by doing the least work that still gets paid. Our tests show three gaps that a reward rule must handle:
- A patch that breaks something no test covers gets `pass` ([example](../checker/README.md#limits)).
- All 5 patches that worked on real projects edited test code, so the checker sends them to `needs review`. Paying only for `pass` would pay for none of them.
- In the demo, two miners who send the same patch would both earn.

## One round
1. **Task.** Validators publish a project, a commit and its advisories. Only tasks that automatic upgrades cannot fix count.
2. **Seal.** Each miner commits an encrypted patch before the deadline, so nobody can copy it in time.
3. **Check.** All patches open together. Validators run the checker and publish every verdict, so anyone can replay it.
4. **Challenge.** For a fixed time, other miners try to break the winning patch. They send a new test that passes on the original and fails on the patch. Validators can check that automatically.
5. **Pay.** The patch earns if no challenge succeeds. A successful challenger earns instead.

Step 4 is the main idea. It pays people to find the damage that our tests miss, and it needs competing miners, which is a reason to use Bittensor. We have not built or tested it.

## Decisions

| # | Question | Options | Decision |
|---|---|---|---|
| 1 | When does a patch earn? | a) on `pass`; b) after a challenge period; c) after a person approves it | **b.** With a), hidden damage gets paid |
| 2 | What about patches that edit tests? | a) never earn; b) earn after a person approves the edits; c) earn after the challenge period only | **b** at first. It is slow and depends on trusted reviewers, so it cannot stay the long-term rule |
| 3 | Several patches pass. Who earns? | a) all share equally; b) the smallest change wins; c) the first one wins | **b**, and the earliest seal wins a tie. With a), one miner can use many identities. With c), speed beats care |
| 4 | Are all tasks worth the same? | a) equal; b) by severity; c) by how long nobody has solved it | **a** until we have data |
| 5 | How is income split between patches and challenges? | a) fixed split; b) the challenger takes the reward of the patch it breaks | **b.** It needs no extra number |
| 6 | Who earns when nothing passes? | a) keep the last weights; b) give the weight to the owner's identity, where the chain burns it by default | **b.** With a), old winners get paid for no work |
| 7 | How does a fix in another package count? | a) not at all; b) as its own task; c) only when that package publishes it | **a** for the first testnet version. It is 58% of the fixable leftovers, so it needs an answer later |

## Attacks and what would stop them

| Attack | Defence | Status |
|---|---|---|
| Deleted tests, forked dependency | Checker | Built |
| Weakened tests, fake test results, code that notices the test | Checker sends it to review | Built, but new tricks are possible |
| Copying another miner's patch | Sealed patches | Not built |
| One miner with many identities | One winner per task | Not built |
| Hidden damage | Challenge period | Not built |
| A fake challenge, such as a test that detects the patch instead of real damage | Unsolved | **Open problem** |
| A miner who breaks its own patch to earn as the challenger | No gain if the challenger only takes that patch's reward | Not tested |
| A validator that copies weights without checking | Hidden weights (commit-reveal), and verdicts anyone can replay | Off in the demo |

## Still open
- What counts as damage: a library upgrade can change behaviour on purpose. One example is `serde_json`, which now prints `1e+21` instead of `1e21`.
- How long the challenge period lasts, and what sending a bad challenge costs.
- Who pays for the patches outside the subnet's own emission.
