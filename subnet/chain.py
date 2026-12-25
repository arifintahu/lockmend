"""The chain and the keys.

By default: the private local chain and public test keys. compose.testnet.yaml switches to testnet and wallet files.
Mainnet is refused.
"""

import hashlib
import os
import time
import types

import bittensor as bt
from bittensor.keyfiles import Keypair
from bittensor.signing import public_view

LOCAL_URL = "ws://chain:9944"  # the chain container in compose.yaml
URL = os.environ.get("LOCKMEND_CHAIN", LOCAL_URL)
NETUID = int(os.environ.get("LOCKMEND_NETUID") or (2 if URL == LOCAL_URL else 0))  # a new local chain has 0 and 1
WALLET = os.environ.get("LOCKMEND_WALLET")
MINERS = tuple(os.environ.get("LOCKMEND_MINERS", "honest lazy faker cheater twin").split())
LOCAL = URL == LOCAL_URL
# A round starts every ROUND blocks. Miners seal their patches in its first SEAL blocks.
ROUND = int(os.environ.get("LOCKMEND_ROUND") or (20_000 if LOCAL else 1_800))
SEAL = int(os.environ.get("LOCKMEND_SEAL") or (300 if LOCAL else 50))
# Rounds use these tasks in turn, so everyone knows the task from the block number.
TASKS = tuple((os.environ.get("LOCKMEND_TASKS") or "fnm").split())

if URL not in (LOCAL_URL, "test"):
    raise SystemExit(f"refusing chain {URL}: only the local chain and testnet are allowed")
if NETUID == 0:
    raise SystemExit("set LOCKMEND_NETUID to your subnet's number")
if not LOCAL and not WALLET:
    raise SystemExit("testnet needs a wallet: the built-in test keys are public")


def wallet(name):
    """The wallet file's hotkey, or a key made from a public test phrase that Alice pays for on the local chain."""
    if WALLET:
        return bt.Wallet(name=WALLET, hotkey=name)
    alice = Keypair.create_from_uri("//Alice")
    return types.SimpleNamespace(coldkey=alice, coldkeypub=alice, hotkey=Keypair.create_from_uri(f"//lockmend-{name}"))


def address(name):
    """A hotkey's public address. Does not need its private key file."""
    return public_view(wallet(name), "hotkey").ss58_address


def window(block):
    """The round at this block: its first block, and the first block that is too late to seal."""
    start = block // ROUND * ROUND
    return start, start + SEAL


def task_at(start):
    """The task of the round that starts at this block."""
    return TASKS[start // ROUND % len(TASKS)]


def seal(hotkey, patch):
    """What a miner puts on the chain. It includes the miner's address, so a copied seal is worthless."""
    return hashlib.sha256(hotkey.encode() + b"\n" + patch).hexdigest()


def publish_seal(client, signer, value):
    """The hotkey signs this itself and needs no TAO."""
    info = {"fields": [{"Sha256": bytes.fromhex(value)}]}
    call = bt.calls.Commitments.set_commitment(NETUID, info)
    unsigned = client.prepare_call(call, address=signer.hotkey.ss58_address)
    result = client.submit_signature(unsigned, signer.hotkey.sign(unsigned.payload), wait_for_finalization=False)
    if not result.success:
        raise bt.ChainError(result.message)


def execute(client, intent, signer):
    """Send a transaction. The chain refuses some for a while, such as during a rate limit, so try again."""
    end = time.monotonic() + (120 if LOCAL else 1800)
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
        print(f"{type(intent).__name__}: trying again ({why})")
        time.sleep(3 if LOCAL else 30)
