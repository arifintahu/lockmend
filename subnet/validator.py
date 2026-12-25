"""Run one round: collect sealed patches, check them, run the challenges, set weights and print the result.

The rules are in docs/reward-design.md.
"""

import base64
import concurrent.futures
import contextlib
import dataclasses
import functools
import http.client
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time

import bittensor as bt
from chain import LOCAL, MINERS, NETUID, ROUND, URL, address, execute, seal, task_at, wallet, window

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "checker"))
from check import MAX_CHALLENGE, MAX_PATCH, sha

CHECKER = pathlib.Path(__file__).parent.parent / "checker"
CHALLENGE_SECONDS = int(os.environ.get("LOCKMEND_CHALLENGE_SECONDS") or (30 if LOCAL else 600))
FOLDER = pathlib.Path(os.environ.get("LOCKMEND_ROUND_FOLDER", "/round"))  # results, and patches for a person to read


@dataclasses.dataclass
class Entry:
    uid: int
    name: str
    sealed: int = 0  # block of the seal
    patch: bytes = b""
    verdict: str = "no patch"
    size: int | None = None
    why: str = ""
    test: bytes = b""  # this miner's challenge

    @property
    def earns(self):
        return self.verdict in ("pass", "approved")


# ---------------------------------------------------------------- the rules, without network or containers


def check_seal(entry, hotkey, value, start, deadline):
    """Whether this patch was sealed by this miner in this round, before the deadline."""
    if not entry.patch:
        return
    if not start <= entry.sealed < deadline:
        entry.verdict, entry.why = "no seal", "not sealed in this round before the deadline"
    elif value != seal(hotkey, entry.patch):
        entry.verdict, entry.why = "no seal", "the patch does not match its seal"
    else:
        entry.verdict = "sealed"


def approve(entries, approved):
    for e in entries:
        if e.verdict == "needs review" and sha(e.patch) in approved:
            e.verdict = "approved"


def challenge_all(entries, run):
    """Every valid challenge removes every patch that fails it. run(test, patch or None) returns a result.

    A test is valid if it passes on the original and on its sender's own patch. If it removes something, both are run
    again afterwards, so a test that starts to fail for everyone does not count. The order of challenges does not
    matter: a miner whose patch is out can still have a valid test.
    """
    log, done, senders = [], {}, [e for e in entries if e.earns and e.test]

    def once(test, patch):
        if (test, patch) not in done:
            done[test, patch] = run(test, patch)
        return done[test, patch]

    def problem(sender, run):
        for where, patch in (("the original", None), ("its sender's own patch", sender.patch)):
            if (result := run(sender.test, patch)) != "passes":
                return f"on {where} it {describe(result)}"
        return None

    for sender in senders:
        hit = []
        if not (why := problem(sender, once)):
            hit = [e for e in entries if e.earns and e is not sender and once(sender.test, e.patch) == "fails"]
            why = problem(sender, run) if hit else None
        if why:
            log.append(f"{sender.name}'s test does not count: {why}")
            continue
        for e in hit:
            e.verdict, e.why = "broken", f"fails the test from {sender.name}"
        log.append(f"{sender.name}'s test counts and breaks {', '.join(e.name for e in hit) or 'nothing'}")
    return log


def describe(result):
    return result if result in ("fails", "does not build") else f"is {result}"


def winner(entries):
    """The smallest change that is still in. The earliest seal wins a tie."""
    return min((e for e in entries if e.earns), key=lambda e: (e.size, e.sealed, e.uid), default=None)


def weights(entries, owner):
    """All weight goes to the winner, or to the owner's identity if there is none."""
    best = winner(entries)
    return {best.uid if best else owner: 1.0}


# ---------------------------------------------------------------- miners and the checker


def ask(me, hotkey, where, task, path="/patch", limit=MAX_PATCH, seconds=30, **extra):
    """The miner's answer, or None. Never follows redirects; stops at the size and time limits."""
    host, port = where.rsplit(":", 1)
    body = json.dumps({"task": task} | extra).encode()
    headers = bt.http_auth.sign(me, method="POST", path=path, body=body, receiver_ss58=hotkey)
    connection, timer = http.client.HTTPConnection(host, int(port), timeout=min(10, seconds)), None
    late = threading.Event()

    def stop(sock):
        late.set()
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)  # also ends a wait for slow or endless headers

    try:
        connection.connect()
        timer = threading.Timer(seconds, stop, [connection.sock])
        timer.start()
        connection.request("POST", path, body, headers)
        response, data = connection.getresponse(), b""
        while chunk := response.read1(65536):
            data += chunk
            if len(data) > limit:
                return None
        return data if response.status == 200 and data and not late.is_set() else None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        if timer:
            timer.cancel()
        connection.close()


def ask_for_test(me, n, task, patches, end):
    """Show the miner every patch, then keep asking for its test until the challenge period ends."""
    shown = [base64.b64encode(p).decode() for p in patches]
    while time.monotonic() < end:
        patch = shown.pop(0) if shown else None
        if test := ask(me, n.hotkey, n.axon, task, "/challenge", MAX_CHALLENGE, patch=patch):
            return test
        if not shown:
            time.sleep(min(10, max(0, end - time.monotonic())))
    return b""


def checker(command, task, **files):
    """Run the checker and return its result. It runs project code only in its own closed containers."""
    with tempfile.TemporaryDirectory() as folder:
        paths = {name: pathlib.Path(folder, name) for name in files}
        for name, path in paths.items():
            path.write_bytes(files[name])
        out = pathlib.Path(folder, "out.json")
        args = [paths["test"], "--patch", paths["patch"]] if len(paths) == 2 else [*paths.values()]
        full = [sys.executable, CHECKER / "check.py", command, CHECKER / f"tasks/{task}.json", *args, "--out", out]
        for _ in range(2):  # an error says nothing about the patch, so try once more
            subprocess.run(full, check=False)
            result = json.loads(out.read_text()) if out.exists() else {"verdict": "error", "result": "error"}
            if "error" not in (result.get("verdict"), result.get("result")):
                break
        return result


def run_test(task, test, patch):
    files = {"test": test} if patch is None else {"test": test, "patch": patch}
    return checker("challenge", task, **files)["result"]


# ---------------------------------------------------------------- one round


def main():
    me, client = wallet("validator"), bt.Subtensor(URL)
    names = {address(n): n for n in MINERS}

    def wait_for(block):
        while (now := client.block) < block:
            time.sleep(min(60, 1 + (block - now) * (0.2 if LOCAL else 6)))

    start, deadline = window(client.block)
    if client.block >= deadline:  # too late for this round
        start, deadline = window(start + ROUND)
    task = task_at(start)
    print(f"round {start}, task {task}: waiting for sealed patches until block {deadline}")
    wait_for(deadline)

    graph = client.subnets.metagraph(NETUID)
    owner = graph.by_hotkey(graph.owner_hotkey).uid
    # Only our own miners, because this runs their patches.
    miners = {n.uid: n for n in graph.neurons if n.hotkey in names}
    pool = concurrent.futures.ThreadPoolExecutor(max(1, len(miners)))  # a slow miner must not hold up the others

    def fetch(n):
        answers = (ask(me, n.hotkey, n.axon, task) for _ in range(3) if n.axon)
        return next((a for a in answers if a), b"")

    entries = []
    for (uid, n), patch in zip(miners.items(), pool.map(fetch, miners.values()), strict=True):
        found = graph.commitments.get(uid)
        e = Entry(uid, names[n.hotkey], sealed=found.block if found else 0, patch=patch)
        check_seal(e, n.hotkey, found.data.removeprefix("sha256:0x") if found else "", start, deadline)
        entries.append(e)

    seen = {}  # the same patch from several miners is checked once
    for e in entries:
        print(f"\nminer {e.uid} ({e.name}): {e.verdict} {e.why}")
        if e.verdict == "sealed":
            if (key := sha(e.patch)) not in seen:
                seen[key] = checker("patch", task, patch=e.patch)
            e.verdict, e.size = seen[key]["verdict"], seen[key].get("size")

    FOLDER.mkdir(exist_ok=True)
    for e in entries:
        if e.verdict == "needs review":
            name = sha(e.patch)
            (FOLDER / f"{name}.diff").write_bytes(e.patch)
            print(
                f"\n{e.name}'s patch needs a person: read {name}.diff and add that name to approved.txt to approve it"
            )

    print(f"\nchallenges are open for {CHALLENGE_SECONDS} seconds")
    able = [e for e in entries if e.earns or e.verdict == "needs review"]
    patches, end = list(dict.fromkeys(e.patch for e in able)), time.monotonic() + CHALLENGE_SECONDS
    tests = pool.map(lambda e: ask_for_test(me, miners[e.uid], task, patches, end), able)
    for e, test in zip(able, tests, strict=True):
        e.test = test
    time.sleep(max(0, end - time.monotonic()))  # the full period, so that a person can approve patches
    listed = FOLDER / "approved.txt"
    approve(entries, set(listed.read_text().split()) if listed.exists() else set())
    log = challenge_all(entries, functools.partial(run_test, task))

    chosen = weights(entries, owner)
    execute(client, bt.SetWeights(netuid=NETUID, weights=chosen), me)
    best = winner(entries)
    report = [dataclasses.asdict(e) | {"patch": sha(e.patch), "test": e.test.decode(errors="replace")} for e in entries]
    result = {"task": task, "round": start, "winner": best and best.name, "challenges": log, "miners": report}
    (FOLDER / f"round-{start}.json").write_text(json.dumps(result, indent=1) + "\n")

    print("\n" + "\n".join(log or ["no challenges"]))
    print("\nuid  miner    change  sealed at  verdict")
    for e in entries:
        print(f"{e.uid:<4} {e.name:<8} {e.size or '-':<7} {e.sealed or '-':<10} {e.verdict} {e.why}")
    print(f"\nall weight goes to {best.name if best else 'the owner, because no patch is left'}")
    if not LOCAL:
        print("It counts after the next epochs.")
        return
    for _ in range(40):  # the chain pays out at the end of an epoch
        found = client.subnets.metagraph(NETUID, commitments=False).neurons
        if any(n.incentive for n in found):
            break
        time.sleep(3)
    print(
        "incentive on the local chain: " + ", ".join(f"{names.get(n.hotkey, 'owner')} {n.incentive:.2f}" for n in found)
    )


if __name__ == "__main__":
    main()
