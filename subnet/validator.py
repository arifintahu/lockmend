"""Run one round: ask every miner for a patch, check each patch, set weights and print the result."""

import http.client
import json
import pathlib
import subprocess
import sys
import tempfile
import time

import bittensor as bt
from chain import LOCAL, MINERS, NETUID, URL, address, execute, wallet

TASK = "fnm"
MAX_PATCH = 2_000_000
CHECKER = pathlib.Path(__file__).parent.parent / "checker"


def ask(me, hotkey, where, seconds=30):
    """The miner's patch, or None. Never follows redirects; stops at the size and time limits."""
    host, port = where.rsplit(":", 1)
    body, end = json.dumps({"task": TASK}).encode(), time.monotonic() + seconds
    headers = bt.http_auth.sign(me, method="POST", path="/patch", body=body, receiver_ss58=hotkey)
    connection = http.client.HTTPConnection(host, int(port), timeout=min(10, seconds))
    try:
        connection.request("POST", "/patch", body, headers)
        response, data = connection.getresponse(), b""
        while chunk := response.read1(65536):
            data += chunk
            if len(data) > MAX_PATCH or time.monotonic() > end:
                return None
        return data if response.status == 200 and data else None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def check(patch):
    """The checker's verdict. It runs the patched project only in its own closed containers."""
    with tempfile.TemporaryDirectory() as folder:
        diff, out = pathlib.Path(folder, "patch.diff"), pathlib.Path(folder, "verdict.json")
        diff.write_bytes(patch)
        command = [sys.executable, CHECKER / "check.py", "patch", CHECKER / f"tasks/{TASK}.json", diff, "--out", out]
        subprocess.run(command, check=False)
        return json.loads(out.read_text())["verdict"] if out.exists() else "error"


def weights(verdicts):
    """Demo rule only, not a reward design: a pass gets 1, everything else gets nothing."""
    return {uid: 1.0 for uid, verdict in verdicts.items() if verdict == "pass"}


def main():
    me, client = wallet("validator"), bt.Subtensor(URL)
    names = {address(n): n for n in MINERS}

    def miners():
        found = client.subnets.metagraph(NETUID, commitments=False).neurons
        return [n for n in found if n.hotkey in names]  # only our own miners, because this runs their patches

    for _ in range(30):  # miners need a moment to publish their address
        if all(n.axon for n in miners()):
            break
        time.sleep(2)
    verdicts = {}
    for n in miners():
        print(f"\nminer {n.uid} ({names[n.hotkey]})")
        patch = ask(me, n.hotkey, n.axon) if n.axon else None
        verdicts[n.uid] = check(patch) if patch else "no patch"
    chosen = weights(verdicts)
    if not chosen:
        raise SystemExit("no patch passed, so no weights were set")
    execute(client, bt.SetWeights(netuid=NETUID, weights=chosen), me)
    if not LOCAL:
        print(
            f"weights sent for {[names[n.hotkey] for n in miners() if n.uid in chosen]}. They count after the next epochs."
        )
        return
    for _ in range(40):  # the chain pays out at the end of an epoch
        if any(n.incentive for n in miners()):
            break
        time.sleep(3)
    print("\nuid  miner   verdict       incentive on the local chain")
    for n in miners():
        print(f"{n.uid:<4} {names[n.hotkey]:<7} {verdicts[n.uid]:<13} {n.incentive:.2f}")


if __name__ == "__main__":
    main()
