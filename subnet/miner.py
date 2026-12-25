"""Seal a prepared patch for the round's task on the chain, then serve it to validators after the deadline.

python subnet/miner.py honest fnm=my_patch.diff,my_test.rs other_task=other.diff    (a test is optional)
"""

import base64
import http.server
import json
import pathlib
import socket
import sys
import threading
import time

import bittensor as bt
from chain import NETUID, URL, address, execute, publish_seal, seal, task_at, wallet, window

PORT = 8091
MAX_REQUEST = {"/patch": 10_000, "/challenge": 3_000_000}  # a challenge request holds one other patch
READ_SECONDS = 20


def make_handler(hotkey, patches, challenge, is_validator, is_open):
    """patches holds one patch per task. challenge(task, patch) sees another miner's patch, or None, and returns a new test, or None.

    Nothing is served before is_open(task).
    """

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 10

        def do_POST(self):
            size = self.headers.get("Content-Length", "0")
            if not (size.isascii() and size.isdigit()) or int(size) > MAX_REQUEST.get(self.path, 0):
                return self.answer(413)
            body, end = b"", time.monotonic() + READ_SECONDS
            while len(body) < int(size):
                chunk = self.rfile.read1(int(size) - len(body))
                if not chunk or time.monotonic() > end:
                    return self.answer(408)
                body += chunk
            try:
                caller = bt.http_auth.verify(
                    self.headers,
                    body,
                    method="POST",
                    path=self.path,
                    self_hotkey_ss58=hotkey,
                    expected_crypto_type=bt.CRYPTO_SR25519,
                )
            except bt.http_auth.AuthError:
                return self.answer(401)
            if not is_validator(caller.hotkey_ss58):
                return self.answer(403)
            request = json.loads(body)
            task = request["task"]
            if task not in patches:
                return self.answer(404)
            if not is_open(task):
                return self.answer(425)  # too early: a patch that leaks before the deadline can be copied
            data = (
                patches[task]
                if self.path == "/patch"
                else challenge(task, base64.b64decode(request["patch"]) if request.get("patch") else None)
            )
            return self.answer(200, data) if data else self.answer(204)

        def answer(self, status, data=b""):
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


def make_server(handler, port=PORT):
    """One thread per request, so that a slow stranger does not block a validator."""
    server = http.server.ThreadingHTTPServer(("", port), handler)
    server.daemon_threads = True
    return server


class Sealer:
    """Seals the patch once per round and knows when it may be shown.

    publish(task) returns False if there is no patch for this task.
    """

    def __init__(self, publish):
        self.publish, self.round, self.deadline, self.task = publish, None, None, None

    def step(self, block):
        start, deadline = window(block)
        if start != self.round and block < deadline - 2:  # leave time to get into a block
            self.deadline = None  # the old patch is sealed again, so stop showing it
            sealed = self.publish(task_at(start))
            self.round, self.task = start, task_at(start)
            self.deadline = deadline if sealed else None
            return sealed
        return False

    def is_open(self, task, block):
        return task == self.task and self.deadline is not None and block >= self.deadline


def main():
    name, patches, tests = sys.argv[1], {}, {}
    for arg in sys.argv[2:]:
        task, files = arg.split("=", 1)
        patches[task], *test = (pathlib.Path(f).read_bytes() for f in files.split(","))
        tests[task] = test[0] if test else None
    me, client, own, lock = wallet(name), bt.Subtensor(URL), address(name), threading.Lock()

    def neuron(hotkey):
        return client.subnets.metagraph(NETUID, commitments=False).by_hotkey(hotkey)

    def is_validator(hotkey):
        with lock:
            found = neuron(hotkey)
        return found is not None and found.validator_permit

    if not neuron(own):
        raise SystemExit(f"miner {name} is not registered on subnet {NETUID}")
    ip = socket.gethostbyname(socket.gethostname())
    if neuron(own).axon != f"{ip}:{PORT}":
        execute(client, bt.ServeAxon(netuid=NETUID, ip=ip, port=PORT), me)

    chain = bt.Subtensor(URL)  # the server runs in another thread and uses the other connection

    def publish(task):
        if task in patches:
            publish_seal(chain, me, seal(own, patches[task]))
        return task in patches

    sealer = Sealer(publish)

    def is_open(task):
        with lock:
            return sealer.is_open(task, client.block)

    handler = make_handler(own, patches, lambda task, other: tests[task], is_validator, is_open)
    threading.Thread(target=make_server(handler).serve_forever, daemon=True).start()
    print(f"miner {name} has patches for {', '.join(patches)}")
    while True:
        try:
            if sealer.step(chain.block):
                print(f"miner {name} sealed its patch for {sealer.task}, to be shown at block {sealer.deadline}")
        except (bt.ChainError, OSError) as e:
            print(f"miner {name}: trying again ({e})")
        time.sleep(3)


if __name__ == "__main__":
    main()
