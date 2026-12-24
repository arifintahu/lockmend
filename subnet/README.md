# Subnet demo on a local chain

One validator and four miners on a private Bittensor chain on your own computer. The validator asks each miner for a patch, runs the [patch checker](../checker/README.md) on it and sets weights on the chain.

**This is a demo, not the subnet.** It uses public test keys and worthless test money. It is not on testnet or mainnet and has no NetUID there. The rule "a pass gets weight 1, everything else gets nothing" is a placeholder: the [reward design](../docs/reward-design.md) is not built yet.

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

## Testnet
**Not deployed yet.** These steps were rehearsed on 24 Dec 2026 on the local chain with a throwaway wallet. That wallet had no password. The password prompt was tested separately, for creating and unlocking a wallet only.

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

Use that number instead of `123` below:

```
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx start-call --netuid 123
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx burned-register --netuid 123 -H honest
docker compose -f subnet/compose.testnet.yaml run --rm btcli tx burned-register --netuid 123 -H faker
```

Set `LOCKMEND_NETUID` to the number (PowerShell: `$env:LOCKMEND_NETUID = "123"`), run one round, then stop the miners:

```
docker compose -f subnet/compose.testnet.yaml run --rm validator
docker compose -f subnet/compose.testnet.yaml down
```

- The coldkey, which holds the money, is available only to the `btcli` commands. Each miner gets only its own hotkey, and the validator gets its own hotkey and the miners' public addresses.
- The miners publish an address that works only inside Docker, so outside validators cannot reach them.
- The validator asks only our own miners. It does not run patches from strangers yet.

Tests: `docker run --rm --network none lockmend-subnet python subnet/test_subnet.py`.
