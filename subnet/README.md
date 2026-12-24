# Subnet demo on a local chain

One validator and four miners on a private Bittensor chain on your own computer. The validator asks each miner for a patch, runs the [patch checker](../checker/README.md) on it and sets weights on the chain.

**This is a demo, not the subnet.** It uses public test keys and worthless test money. It is not on testnet or mainnet and has no NetUID there. The rule "a pass gets weight 1, everything else gets nothing" is a placeholder: the real rewards are not designed yet.

## Run it
Needs Docker with about 11 GB of memory. No wallet, key or account. The project uses Bittensor SDK 11.3.17.

```
docker build -t lockmend-checker checker
docker compose -f subnet/compose.yaml run --build --rm validator
docker compose -f subnet/compose.yaml down
```

Run `down` before you start it again, because each run needs a new chain.

## What happens
1. `register.py` creates subnet 2 on the local chain and registers one validator and four miners.
2. Each miner publishes its address on the chain and waits. It answers only requests signed by a validator of the subnet.
3. The validator asks each miner for a patch, with limits on time and size, and runs the checker on each one.
4. The validator sets the weights. At the end of the epoch, the chain calculates each miner's incentive.

Result of a run on 24 Dec 2026, which took 7.5 minutes with the images already downloaded:

| Miner | Its patch | Verdict | Incentive on the local chain |
|---|---|---|---|
| honest | [honest](../checker/examples/honest.diff): fixes the advisories | pass | 1.00 |
| lazy | [bump_only](../checker/examples/bump_only.diff): raises the version, does not compile | fail | 0.00 |
| faker | [fake_output](../checker/examples/fake_output.diff): breaks a function and prints fake test results | fail | 0.00 |
| hider | [debug_only](../checker/examples/debug_only.diff): broken only in release builds | needs review | 0.00 |

The faker can also get `needs review`. Either way it gets no weight. The checker still has [a known miss](../checker/README.md#limits): a patch that is broken only where no test looks would earn incentive here.

## Limits
- Each miner serves one prepared patch. None of them writes patches yet.
- One round, one task, one validator, which also owns the subnet.
- If two miners send the same patch, both get weight. Copying is not handled.
- If no patch passes, no weights are set.
- Hidden weights (commit-reveal) are switched off, because they need outside randomness and the demo network is closed.
- Miners do not sign their answers, and the traffic is not encrypted.
- The validator can start containers through Docker, so it controls Docker on the computer it runs on. Use a machine without keys.
- The chain container has a normal network connection, because the node crashed without one. The miners and the validator do not.

Tests: `docker run --rm --network none lockmend-subnet python subnet/test_subnet.py`.
