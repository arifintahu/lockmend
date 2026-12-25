"""Seal one prepared patch on the chain in every round, then serve it to validators after the deadline.

python subnet/miner.py honest checker/examples/honest.diff [my_challenge.rs]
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
from chain import NETUID, URL, address, execute, publish_seal, seal, wallet, window

PORT = 8091
TASK = "fnm"
MAX_REQUEST = {"/patch": 10_000, "/challenge": 3_000_000}  # a challenge request holds one other patch
READ_SECONDS = 20


def make_handler(hotkey, patch, challenge, is_validator, is_open):
    """challenge(patch) sees another miner's patch, or None, and returns a new test, or None.

    Nothing is served before is_open().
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
            if request["task"] != TASK:
                return self.answer(404)
            if not is_open():
                return self.answer(425)  # too early: a patch that leaks before the deadline can be copied
            data = (
                patch
                if self.path == "/patch"
                else challenge(base64.b64decode(request["patch"]) if request.get("patch") else None)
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
    """Seals the patch once per round and knows when it may be shown."""

    def __init__(self, publish):
        self.publish, self.round, self.deadline = publish, None, None

    def step(self, block):
        start, deadline = window(block)
        if start != self.round and block < deadline - 2:  # leave time to get into a block
            self.deadline = None  # the old patch is sealed again, so stop showing it
            self.publish()
            self.round, self.deadline = start, deadline
            return True
        return False

    def is_open(self, block):
        return self.deadline is not None and block >= self.deadline


def main():
    name, patch = sys.argv[1], pathlib.Path(sys.argv[2])
    test = pathlib.Path(sys.argv[3]).read_bytes() if len(sys.argv) > 3 else None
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
    sealer = Sealer(lambda: publish_seal(chain, me, seal(own, patch.read_bytes())))

    def is_open():
        with lock:
            return sealer.is_open(client.block)

    handler = make_handler(own, patch.read_bytes(), lambda other: test, is_validator, is_open)
    threading.Thread(target=make_server(handler).serve_forever, daemon=True).start()
    print(f"miner {name} offers {patch.name}")
    while True:
        try:
            if sealer.step(chain.block):
                print(f"miner {name} sealed its patch, to be shown at block {sealer.deadline}")
        except (bt.ChainError, OSError) as e:
            print(f"miner {name}: trying again ({e})")
        time.sleep(3)


if __name__ == "__main__":
    main()
