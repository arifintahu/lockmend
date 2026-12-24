"""Create the demo subnet on the local chain and register one validator and the miners."""

import bittensor as bt
from chain import MINERS, NETUID, URL, execute, wallet

client = bt.Subtensor(URL)
owner = wallet("validator")
made = execute(client, bt.RegisterSubnet(), owner).data["netuid"]
if made != NETUID:
    raise SystemExit(f"expected a new chain, but got subnet {made}: run docker compose down first")
execute(client, bt.StartCall(netuid=NETUID), owner)
# Hidden weights are revealed with outside randomness, which the closed network cannot reach.
execute(client, bt.SetHyperparameter(netuid=NETUID, name="commit_reveal_weights_enabled", value=False), owner)
for name in MINERS:
    execute(client, bt.BurnedRegister(netuid=NETUID), wallet(name))
    print(f"registered miner {name}")
