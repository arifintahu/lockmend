"""Serve one prepared patch to validators of the subnet.

python subnet/miner.py honest checker/examples/honest.diff
"""

import http.server
import json
import pathlib
import socket
import sys

import bittensor as bt
from chain import NETUID, URL, execute, wallet

PORT = 8091
MAX_REQUEST = 10_000


def make_handler(hotkey, patches, is_validator):
    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 10

        def do_POST(self):
            size = (
                int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Content-Length", "0").isdigit()
                else -1
            )
            if not 0 <= size <= MAX_REQUEST:
                return self.answer(413)
            body = self.rfile.read(size)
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
            patch = patches.get(json.loads(body)["task"])
            return self.answer(200, patch) if patch else self.answer(404)

        def answer(self, status, data=b""):
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return Handler


def main():
    name, patch = sys.argv[1], pathlib.Path(sys.argv[2])
    me, client = wallet(name), bt.Subtensor(URL)

    def is_validator(hotkey):
        neuron = client.subnets.metagraph(NETUID, commitments=False).by_hotkey(hotkey)
        return neuron is not None and neuron.validator_permit

    handler = make_handler(me.hotkey.ss58_address, {"fnm": patch.read_bytes()}, is_validator)
    server = http.server.HTTPServer(("", PORT), handler)
    execute(client, bt.ServeAxon(netuid=NETUID, ip=socket.gethostbyname(socket.gethostname()), port=PORT), me)
    print(f"miner {name} offers {patch.name}")
    server.serve_forever()


if __name__ == "__main__":
    main()
