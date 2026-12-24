import contextlib
import http.server
import threading
import time
import unittest

import bittensor as bt
import miner
import validator
from chain import wallet

VALIDATOR, HONEST, STRANGER = wallet("validator"), wallet("honest"), wallet("stranger")
HOTKEY = HONEST.hotkey.ss58_address


@contextlib.contextmanager
def serve(handler):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def replies(write):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            with contextlib.suppress(OSError):
                write(self)

        def log_message(self, *args):
            pass

    return Handler


def real_miner():
    return miner.make_handler(HOTKEY, {"fnm": b"a patch"}, lambda h: h == VALIDATOR.hotkey.ss58_address)


class Miner(unittest.TestCase):
    def test_gives_the_patch_to_a_validator(self):
        with serve(real_miner()) as address:
            self.assertEqual(validator.ask(VALIDATOR, HOTKEY, address), b"a patch")

    def test_refuses_a_stranger(self):
        with serve(real_miner()) as address:
            self.assertIsNone(validator.ask(STRANGER, HOTKEY, address))

    def test_refuses_a_request_signed_for_another_miner(self):
        with serve(real_miner()) as address:
            self.assertIsNone(validator.ask(VALIDATOR, STRANGER.hotkey.ss58_address, address))

    def test_status_codes(self):
        def status(headers, body=b'{"task": "fnm"}'):
            connection = validator.http.client.HTTPConnection(*address.split(":"), timeout=5)
            connection.request("POST", "/patch", body, headers)
            return connection.getresponse().status

        def signed(who, body=b'{"task": "fnm"}'):
            return bt.http_auth.sign(who, method="POST", path="/patch", body=body, receiver_ss58=HOTKEY)

        with serve(real_miner()) as address:
            self.assertEqual(status({}), 401)
            self.assertEqual(status(signed(STRANGER)), 403)
            self.assertEqual(status(signed(VALIDATOR), b'{"task": "other"}'), 401)
            self.assertEqual(status(signed(VALIDATOR, b'{"task": "other"}'), b'{"task": "other"}'), 404)
            self.assertEqual(status({}, b"x" * 20_000), 413)
            once = signed(VALIDATOR)
            self.assertEqual([status(once), status(once)], [200, 401])


class Validator(unittest.TestCase):
    def ask(self, write, **limits):
        with serve(replies(write)) as address:
            return validator.ask(VALIDATOR, HOTKEY, address, **limits)

    def test_refuses_a_huge_patch(self):
        def write(h):
            h.send_response(200)
            h.end_headers()
            for _ in range(100):
                h.wfile.write(b"x" * 100_000)

        self.assertIsNone(self.ask(write))

    def test_gives_up_on_a_slow_miner(self):
        def write(h):
            h.send_response(200)
            h.end_headers()
            for _ in range(100):
                h.wfile.write(b"x")
                time.sleep(0.1)

        start = time.monotonic()
        self.assertIsNone(self.ask(write, seconds=1))
        self.assertLess(time.monotonic() - start, 3)

    def test_does_not_follow_redirects(self):
        with serve(real_miner()) as target:

            def write(h):
                h.send_response(307)
                h.send_header("Location", f"http://{target}/patch")
                h.end_headers()

            self.assertIsNone(self.ask(write))

    def test_offline_miner(self):
        self.assertIsNone(validator.ask(VALIDATOR, HOTKEY, "127.0.0.1:1"))

    def test_only_a_pass_gets_weight(self):
        verdicts = {1: "pass", 2: "fail", 3: "needs review", 4: "error", 5: "no patch"}
        self.assertEqual(validator.weights(verdicts), {1: 1.0})


if __name__ == "__main__":
    unittest.main()
