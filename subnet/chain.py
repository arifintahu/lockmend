"""Shared by the demo: the local chain's address and public test keys. Nothing here can use a real wallet or network."""

import time
import types

import bittensor as bt
from bittensor.keyfiles import Keypair

URL = "ws://chain:9944"  # the chain container in compose.yaml
NETUID = 2  # a new local chain already has subnets 0 and 1
MINERS = ("honest", "lazy", "faker", "hider")


def wallet(name):
    """A key made from a public test phrase. Alice holds the local chain's test money and pays for everything."""
    alice = Keypair.create_from_uri("//Alice")
    return types.SimpleNamespace(coldkey=alice, coldkeypub=alice, hotkey=Keypair.create_from_uri(f"//lockmend-{name}"))


def execute(client, intent, signer, seconds=120):
    """Send a transaction. The chain refuses some for a short time, such as during a rate limit, so try again."""
    end = time.monotonic() + seconds
    while True:
        try:
            result = client.execute(intent, signer)
            if result.success:
                return result
            why = result.message
        except bt.ChainError as e:
            why = str(e)
        if time.monotonic() > end:
            raise SystemExit(f"{type(intent).__name__} failed: {why}")
        time.sleep(3)
