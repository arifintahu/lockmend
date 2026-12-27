# Reward design

**The project owner accepted the seven choices below on 24 Dec 2026, and changed number 5 on 25 Dec 2026.** A round with these rules runs on a [private local chain](../subnet/README.md) and ran on [testnet](../subnet/README.md#testnet) on 27 Dec 2026.

## The problem to solve
A miner earns the most by doing the least work that still gets paid. Our tests show three gaps that a reward rule must handle:
- A patch that breaks something no test covers gets `pass` ([example](../checker/README.md#limits)).
- All 5 patches that worked on real projects edited test code, so the checker sends them to `needs review`. Paying only for `pass` would pay for none of them.
- In the demo, two miners who send the same patch would both earn.

## One round
1. **Task.** Validators publish a project, a commit and its advisories. Only tasks that automatic upgrades cannot fix count.
2. **Seal.** Each miner puts the hash of its patch and its own address on the chain before the deadline. It sends the patch only after the deadline, so nobody can copy it in time.
3. **Check.** The validator runs the checker on every patch that matches its hash. The smallest change ranks first, and the earliest seal wins a tie.
4. **Challenge.** Each miner whose patch passed may send one new test. It counts only if it passes on the original and on that miner's own patch. Every patch that builds with this test and fails it is out.
5. **Pay.** The best patch that is still in gets all the weight. If none is left, the weight goes to the owner's identity.

Step 4 is the main idea. It gives the other miners a reason to find the damage that our tests miss, and it needs competing miners, which is a reason to use Bittensor.

The challenger's own patch must pass the test too. That shows the damage was avoidable, so nobody loses because a new library version behaves differently for everyone.

## Decisions

| # | Question | Options | Decision |
|---|---|---|---|
| 1 | When does a patch earn? | a) on `pass`; b) after a challenge period; c) after a person approves it | **b.** With a), hidden damage gets paid |
| 2 | What about patches that edit tests? | a) never earn; b) earn after a person approves the edits; c) earn after the challenge period only | **b** at first. It is slow and depends on trusted reviewers, so it cannot stay the long-term rule |
| 3 | Several patches pass. Who earns? | a) all share equally; b) the smallest change wins; c) the first one wins | **b**, and the earliest seal wins a tie. With a), one miner can use many identities. With c), speed beats care |
| 4 | Are all tasks worth the same? | a) equal; b) by severity; c) by how long nobody has solved it | **a** until we have data |
| 5 | How is income split between patches and challenges? | a) fixed split; b) the challenger takes the reward of the patch it breaks; c) no reward for a challenge: the next patch in the ranking wins | **c.** The first choice was b, but a miner could send a broken patch, break it with a second identity and take the reward. With c, breaking your own patch earns nothing |
| 6 | Who earns when nothing passes? | a) keep the last weights; b) give the weight to the owner's identity, where the chain burns it by default | **b.** With a), old winners get paid for no work |
| 7 | How does a fix in another package count? | a) not at all; b) as its own task; c) only when that package publishes it | **a** for the first testnet version. It is 58% of the fixable leftovers, so it needs an answer later |

## Attacks and what would stop them

| Attack | Defence | Status |
|---|---|---|
| Deleted tests, forked dependency | Checker | Built |
| Weakened tests, fake test results, code that notices the test | Checker sends it to review | Built, but new tricks are possible |
| Copying another miner's patch | Sealed patches, and miners show nothing before the deadline | Built. A copy still works if the same task is used in a second round, so each task needs to be used once |
| One miner with many identities | One winner per task | Built. Copies are checked once, but many different patches and tests still cost the validator time, and there is no limit yet |
| Hidden damage | Challenge period | Built. It works only if another miner finds the damage |
| A fake challenge, such as a test that detects the patch instead of real damage | The test must pass on the original and on the challenger's patch, and may not use calls that show which version runs. If it removes a patch, both are run again, so a test that starts to fail for everyone does not count | Partly built. A test for a harmless difference can still remove a good patch: **open problem** |
| A patch that renames internal functions, so that tests do not build on it | None: a test that does not build does not count | **Open problem** |
| A miner who breaks its own patch to earn as the challenger | A challenge earns nothing. The next patch in the ranking wins | Built, and part of the local demo |
| A validator that copies weights without checking | Hidden weights (commit-reveal), and verdicts anyone can replay | Off in the demo |

## Still open
- What counts as damage: a library upgrade can change behaviour on purpose. One example is `serde_json`, which now prints `1e+21` instead of `1e21`.
- How long the challenge period lasts, and what sending a bad challenge costs. The code uses 30 seconds on the local chain and 10 minutes on testnet as placeholders. A bad challenge costs nothing yet.
- If only one patch passes, nobody has a reason to challenge it.
- Who pays for the patches outside the subnet's own emission.
