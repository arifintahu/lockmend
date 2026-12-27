# Subnet demo

This page covers the demo on a local chain, which anyone can run, and [our subnet on testnet](#testnet), NetUID 774.

## Local chain

One validator and five miners on a private Bittensor chain on your own computer. The miners seal their patches, the validator checks them with the [patch checker](../checker/README.md), the miners challenge each other, and the validator sets weights on the chain.

**This part is a demo.** It uses public test keys and worthless test money, and never connects to testnet or mainnet.

### Run it
Needs Docker with about 11 GB of memory. No wallet, key or account. The project uses Bittensor SDK 11.3.17.

```
docker build -t lockmend-checker checker
docker compose -f subnet/compose.yaml run --build --rm validator
docker compose -f subnet/compose.yaml down
```

Run `down` before you start it again, because each run needs a new chain.

### What happens
The round follows the [reward design](../docs/reward-design.md):

1. **Seal.** Each miner puts a hash of its patch and its own address on the chain. It shows the patch to nobody before the deadline.
2. **Check.** After the deadline, the validator asks for the patches, compares them with their seals and runs the checker.
3. **Challenge.** Miners whose patch passed may send one new test. It counts if it passes on the original and on their own patch. Every patch that fails it is out.
4. **Pay.** All weight goes to the smallest change that is still in. If none is left, it goes to the subnet owner's identity.

Result of a run on 25 Dec 2026, which took 31 minutes:

| Miner | Its patch | Size of change | Result | Incentive on the local chain |
|---|---|---|---|---|
| honest | [honest](../checker/examples/honest.diff): fixes the advisories | 166 | pass | 1.00 |
| lazy | [bump_only](../checker/examples/bump_only.diff): raises the version, does not compile | 22 | fail | 0.00 |
| faker | [fake_output](../checker/examples/fake_output.diff): breaks a function and prints fake test results | 1647 | needs review | 0.00 |
| cheater | [small_but_broken](../checker/examples/small_but_broken.diff): can no longer unpack zip files | 153 | passed the checker, then failed [twin's test](../checker/examples/challenges/unzip.rs) | 0.00 |
| twin | [known_miss](../checker/examples/known_miss_untested_case.diff): hides some error messages | 261 | passed the checker, then failed [honest's test](../checker/examples/challenges/log_level.rs) | 0.00 |

`cheater` and `twin` play one person with two identities. The cheater's patch is the smallest that passes the checker, so without challenges it would win. Breaking it with the second identity earns nothing, because the next patch wins.

The faker can also get `fail`. For a patch that needs review, the validator saves the patch in `subnet/round/`. A person approves it by adding its name to `approved.txt` in that folder before the challenge period ends. The full result of each round is saved there too.

### Limits
- Each miner has one prepared patch and at most one prepared test. None of them writes patches or looks for damage yet.
- One round, one task, one validator, which also owns the subnet.
- The demo uses one task, `fnm`. A round with `rust-analyzer` also worked: honest got 1.00 on 25 Dec 2026. With several tasks in `LOCKMEND_TASKS`, such as `"rust-analyzer rustscan"`, the rounds take them in turn. When a task comes up again, its earlier patches can be copied, so real rounds need new tasks.
- The lengths of a round, the time to seal and the challenge period are placeholders. Change them with `LOCKMEND_ROUND`, `LOCKMEND_SEAL` (blocks) and `LOCKMEND_CHALLENGE_SECONDS`.
- Hidden weights (commit-reveal) are switched off, because they need outside randomness and the demo network is closed.
- Miners do not sign their answers, and the traffic is not encrypted.
- The validator can start containers through Docker, so it controls Docker on the computer it runs on. Use a machine without keys.
- The chain container has a normal network connection, because the node crashed without one. The miners and the validator do not.

## Testnet
**NetUID 774**, registered on 24 Dec 2026 at block 8732039. One validator and two miners, all ours, on our own computer.

**Round 8749800, 27 Dec 2026,** was the first on testnet with seals and a challenge. The task was `fnm`:

| Miner | Its patch | Size of change | Checker | After the challenge | Incentive on testnet |
|---|---|---|---|---|---|
| honest | [honest](../checker/examples/honest.diff) and [a test](../checker/examples/challenges/unzip.rs) | 166 | pass | still in | 1.00 |
| faker | [small_but_broken](../checker/examples/small_but_broken.diff): can no longer unpack zip files | 153 | pass | fails honest's test | 0.00 |

Without the challenge, the faker's smaller patch would have won. We wrote both patches and the test ourselves.

- Both seals are in block 8749801, before the deadline at block 8749850. The validator sent its weights at block 8749943, and we read the incentive at block 8749999.
- **Check the seals yourself.** A seal is the SHA-256 of the miner's address, a line break and the patch, so you can compute it from the files above:

| Miner | Address | Seal on the chain |
|---|---|---|
| honest | `5EvsK59ykgPNB4ZSS2W3SPqRbuErjkLazwtbX1voNFNQuSKc` | `7c269096de932ab1e8586743c25534a21a84b0603a7cf305431ddee1624385c5` |
| faker | `5EguwnQXacFQG1ExAkfWmVFDnJUitwigUKF7nkUkseYwhVLd` | `97432cdc4dbfdda850aceac37e76c670a2738d6465c4dfca3eea9f97c7924b42` |

```
(printf '%s\n' 5EvsK59ykgPNB4ZSS2W3SPqRbuErjkLazwtbX1voNFNQuSKc; cat checker/examples/honest.diff) | sha256sum
```

**We do not run rounds all the time.** The chain stops counting a validator that has set no weights for 5,000 blocks (about 17 hours), and then the incentive goes back to 0. That happened after our first round on 25 Dec 2026, which used an older rule without seals or challenges.

A round starts every 1,800 blocks (6 hours). Miners must seal in the first 50 blocks (10 minutes).

### Set up your own

One validator and two miners (honest and faker) run on one computer. The project refuses to connect to mainnet. You need test TAO: a new subnet cost 1 test TAO on 24 Dec 2026, plus small fees. The price rises when someone registers a subnet. Test TAO comes from the Bittensor Discord.

Use a new wallet that holds only test TAO. Keep its words and password private.

Build the images and create the keys:

```
docker build -t lockmend-checker checker
docker compose -f subnet/compose.testnet.yaml build validator
docker compose -f subnet/compose.testnet.yaml run --rm btcli wallet create
docker compose -f subnet/compose.testnet.yaml run --rm btcli wallet new-hotkey -H honest
docker compose -f subnet/compose.testnet.yaml run --rm btcli wallet new-hotkey -H faker
```

Send test TAO to the coldkey address. Then check the balance and the price, and create the subnet. The result shows its number (`netuid`):

```
docker compose -f subnet/compose.testnet.yaml run --rm btcli wallet balance
docker compose -f subnet/compose.testnet.yaml run --rm btcli query subnet-registration-cost
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx register-subnet
```

If this fails with `RateLimitExceeded`, someone registered a subnet recently: testnet allows one per 720 blocks (about 2.4 hours) for everyone. This script asks for your password once, waits for the next slot and sends the transaction when it opens. It pays at most 1.5 test TAO and adds a tip of 0.001:

```
docker compose -f subnet/compose.testnet.yaml run --rm --entrypoint python btcli subnet/register_testnet.py
```

Use that number instead of `123` below:

```
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx start-call --netuid 123
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx burned-register --netuid 123 -H honest
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx burned-register --netuid 123 -H faker
```

Set `LOCKMEND_NETUID` to the number (PowerShell: `$env:LOCKMEND_NETUID = "123"`), run one round, then stop the miners. Start before a round begins and keep the computer awake: the validator waits for the next round, which can take 6 hours.

```
docker compose -f subnet/compose.testnet.yaml run --rm validator
docker compose -f subnet/compose.testnet.yaml down
```

- The coldkey, which holds the money, is available only to the `btcli` commands. Each miner gets only its own hotkey, and the validator gets its own hotkey and the miners' public addresses.
- The miners publish an address that works only inside Docker, so outside validators cannot reach them.
- The validator asks only our own miners. It does not run patches from strangers yet.

Tests: `docker run --rm --network none lockmend-subnet python subnet/test_subnet.py`.
