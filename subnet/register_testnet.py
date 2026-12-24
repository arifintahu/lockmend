"""Register the subnet as soon as the network allows it.

Testnet allows one new subnet per 720 blocks for everyone, and others wait for the same block. This asks for the
coldkey password once, waits, and sends the transaction when the slot opens. If someone else wins, it waits for the
next slot. All attempts for one slot share one nonce, so at most one of them can count.
"""

import os
import sys
import time

import bittensor as bt

LOCAL_URL = "ws://chain:9944"  # for a rehearsal
URL = os.environ.get("LOCKMEND_CHAIN", "test")
MAX_COST = 1.5 if URL == "test" else 5000  # test TAO
TIP = 1_000_000  # 0.001 test TAO, to go ahead of transactions without a tip in the same block
STORAGE = bt.storage.SubtensorModule


def log(*text):
    print(time.strftime("%H:%M:%S UTC", time.gmtime()), *text, flush=True)


def opens_at(client):
    last = client.query(STORAGE.LastRateLimitedBlock, ["NetworkLastRegistered"])
    return int(last) + int(client.query(STORAGE.NetworkRateLimit, []))


def owned(client, address):
    return [int(netuid) for netuid, owner in client.query_map(STORAGE.SubnetOwner) if str(owner) == address]


def try_slot(client, key, hotkey, opens):
    """Send until the chain accepts one, or the slot has gone to someone else."""
    unsigned = client.prepare_call(bt.calls.SubtensorModule.register_network(hotkey), address=key.ss58_address, tip=TIP)
    while True:
        # A new signature each time, because nodes ban the exact bytes they rejected. The nonce stays the same.
        signature = key.sign(unsigned.payload)
        result = client.submit_signature(unsigned, signature, wait_for_finalization=False)
        if result.success:
            return True
        head = client.block
        if head > opens + 5 or opens_at(client) != opens:
            log("not registered:", result.message)
            return False
        time.sleep(0.2)


def main():
    if URL not in ("test", LOCAL_URL):
        raise SystemExit(f"refusing chain {URL}: only testnet and the local chain are allowed")
    client = bt.Subtensor(URL)
    wallet = bt.Wallet(name="lockmend", hotkey="validator")
    address, hotkey = wallet.coldkeypub.ss58_address, wallet.hotkeypub.ss58_address
    if mine := owned(client, address):
        raise SystemExit(f"this wallet already owns subnet {mine}")
    print(f"Registers ONE subnet for {address}, for at most {MAX_COST} test TAO. Stop it with Ctrl+C.")
    key = wallet.unlock_coldkey()
    while True:
        opens = opens_at(client)
        seconds = max(0, opens - client.block) * client.block_time()
        log(f"next slot: block {opens}, at about {time.strftime('%H:%M:%S UTC', time.gmtime(time.time() + seconds))}")
        while (left := opens - client.block) > 2:
            if opens_at(client) != opens:
                break
            time.sleep(min(60, max(0.2, (left - 2) * client.block_time() / 2)))
        if opens_at(client) != opens:
            continue
        cost, free = float(client.subnets.subnet_registration_cost().tao), float(client.balances.get(address).tao)
        if cost > MAX_COST or free < cost + 0.01:
            raise SystemExit(f"stopped: the cost is {cost} and the balance is {free}")
        log(f"sending, cost {cost}")
        sent = try_slot(client, key, hotkey, opens)
        if mine := owned(client, address):
            log(f"registered. Your netuid is {mine[0]}")
            return
        if sent:
            raise SystemExit("the chain accepted it, but the new subnet is not visible yet. Do not run this again yet.")
        log("someone else got this slot, waiting for the next one")
        time.sleep(3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("stopped by you")
