import base64
import contextlib
import http.server
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock

import bittensor as bt
import chain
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


def real_miner(is_open=True):
    is_validator = VALIDATOR.hotkey.ss58_address.__eq__
    return miner.make_handler(
        HOTKEY, {"fnm": b"a patch"}, lambda task, patch: patch, is_validator, lambda task: is_open
    )


BIG = base64.b64encode(b"x" * 50_000).decode()


class Miner(unittest.TestCase):
    def test_gives_the_patch_to_a_validator(self):
        with serve(real_miner()) as address:
            self.assertEqual(validator.ask(VALIDATOR, HOTKEY, address, "fnm"), b"a patch")

    def test_shows_nothing_before_the_deadline(self):
        with serve(real_miner(is_open=False)) as address:
            self.assertIsNone(validator.ask(VALIDATOR, HOTKEY, address, "fnm"))
            self.assertIsNone(validator.ask(VALIDATOR, HOTKEY, address, "fnm", "/challenge", patch="eA=="))

    def test_answers_a_challenge_request(self):
        with serve(real_miner()) as address:
            self.assertEqual(
                validator.ask(VALIDATOR, HOTKEY, address, "fnm", "/challenge", patch=BIG, limit=60_000),
                b"x" * 50_000,
            )
            self.assertIsNone(validator.ask(VALIDATOR, HOTKEY, address, "fnm", "/challenge", patch=BIG, limit=10))
            self.assertIsNone(validator.ask(STRANGER, HOTKEY, address, "fnm", "/challenge", patch="eA=="))

    def test_seals_once_per_round_and_opens_at_the_deadline(self):
        start = chain.ROUND * 5
        sealer = miner.Sealer(lambda task: True)
        self.assertFalse(sealer.is_open("fnm", start))
        self.assertFalse(sealer.step(start + chain.SEAL))  # too late for this round
        start += chain.ROUND
        self.assertEqual([sealer.step(start), sealer.step(start + 1)], [True, False])
        self.assertFalse(sealer.is_open("fnm", start + chain.SEAL - 1))
        self.assertTrue(sealer.is_open("fnm", start + chain.SEAL))
        sealer.step(start + chain.ROUND)  # sealed again for the next round, so hidden again
        self.assertFalse(sealer.is_open("fnm", start + chain.ROUND + 1))

    def test_shows_only_the_patch_of_this_rounds_task(self):
        with unittest.mock.patch.object(chain, "TASKS", ("a", "b")):
            self.assertEqual([chain.task_at(chain.ROUND * i) for i in range(3)], ["a", "b", "a"])
            sealer, opened = miner.Sealer(lambda task: task == "b"), chain.ROUND + chain.SEAL
            self.assertFalse(sealer.step(0))  # no patch for task a
            self.assertFalse(sealer.is_open("a", chain.SEAL))
            self.assertTrue(sealer.step(chain.ROUND))
            self.assertEqual([sealer.is_open(t, opened) for t in "ab"], [False, True])

    def test_a_failed_seal_is_tried_again_and_shows_nothing(self):
        def fail(task):
            raise OSError

        sealer = miner.Sealer(fail)
        for _ in range(2):
            self.assertRaises(OSError, sealer.step, chain.ROUND)
        self.assertFalse(sealer.is_open("fnm", chain.ROUND + chain.SEAL))

    def test_a_slow_stranger_does_not_block_a_validator(self):
        server = miner.make_server(real_miner(), port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with socket.create_connection(("127.0.0.1", server.server_port)) as stranger:
            stranger.sendall(b"POST /patch HTTP/1.1\r\nContent-Length: 100\r\n\r\nx")
            self.assertEqual(
                validator.ask(VALIDATOR, HOTKEY, f"127.0.0.1:{server.server_port}", "fnm", seconds=3), b"a patch"
            )

    def test_refuses_a_stranger(self):
        with serve(real_miner()) as address:
            self.assertIsNone(validator.ask(STRANGER, HOTKEY, address, "fnm"))

    def test_refuses_a_request_signed_for_another_miner(self):
        with serve(real_miner()) as address:
            self.assertIsNone(validator.ask(VALIDATOR, STRANGER.hotkey.ss58_address, address, "fnm"))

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
            return validator.ask(VALIDATOR, HOTKEY, address, "fnm", **limits)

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

    def test_gives_up_on_endless_headers(self):
        def write(h):
            for _ in range(60):
                h.wfile.write(b"HTTP/1.1 100 Continue\r\n\r\n")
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
        self.assertIsNone(validator.ask(VALIDATOR, HOTKEY, "127.0.0.1:1", "fnm"))


OWNER = 0


def entry(uid, size=10, sealed=100, verdict="pass", test=b"", patch=None):
    return validator.Entry(uid, f"m{uid}", sealed, patch or b"patch %d" % uid, verdict, size, test=test)


def runner(**fails):
    """fails: for each test, the uids of the patches that fail it. 0 is the original."""

    def run(test, patch):
        uid = int(patch.split()[1]) if patch else 0
        return "fails" if uid in fails[test.decode()] else "passes"

    return run


class Rules(unittest.TestCase):
    def weights(self, *entries, **fails):
        validator.challenge_all(entries, runner(**fails))
        return validator.weights(entries, OWNER)

    def test_smallest_change_wins(self):
        self.assertEqual(self.weights(entry(1, 20), entry(2, 10), entry(3, 30)), {2: 1.0})

    def test_earliest_seal_wins_a_tie(self):
        self.assertEqual(self.weights(entry(1, sealed=105), entry(2, sealed=101)), {2: 1.0})

    def test_only_a_pass_can_win(self):
        others = [
            entry(i, 1, verdict=v) for i, v in enumerate(["fail", "needs review", "error", "no patch", "no seal"], 2)
        ]
        self.assertEqual(self.weights(entry(1, 50), *others), {1: 1.0})

    def test_nothing_passes_so_the_owner_gets_the_weight(self):
        self.assertEqual(self.weights(entry(1, verdict="fail")), {OWNER: 1.0})
        self.assertEqual(self.weights(), {OWNER: 1.0})

    def test_the_next_patch_wins_and_the_challenger_gets_nothing_extra(self):
        small, honest, helper = entry(1, 5), entry(2, 10), entry(3, 90, test=b"a")
        self.assertEqual(self.weights(small, honest, helper, a={1}), {2: 1.0})

    def test_breaking_your_own_patch_earns_nothing(self):
        # One person owns 1 and 3. The honest miner still wins.
        cheater, honest, twin = entry(1, 5), entry(2, 10), entry(3, 50, test=b"a")
        self.assertEqual(self.weights(cheater, honest, twin, a={1}), {2: 1.0})

    def test_a_challenge_must_pass_on_the_original(self):
        self.assertEqual(self.weights(entry(1, 5), entry(2, 10, test=b"a"), a={0, 1}), {1: 1.0})

    def test_a_challenge_must_pass_on_its_senders_patch(self):
        self.assertEqual(self.weights(entry(1, 5), entry(2, 10, test=b"a"), a={1, 2}), {1: 1.0})

    def test_a_miner_without_a_passing_patch_cannot_challenge(self):
        for verdict in ("fail", "needs review", "no seal"):
            self.assertEqual(self.weights(entry(1, 5), entry(2, verdict=verdict, test=b"a"), a={1}), {1: 1.0})

    def test_a_challenge_removes_every_copy(self):
        self.assertEqual(self.weights(entry(1, 5), entry(2, 6), entry(3, 10, test=b"a"), a={1, 2}), {3: 1.0})

    def test_the_order_of_challenges_does_not_matter(self):
        for order in ((1, 2), (2, 1)):
            entries = {1: entry(1, 5, test=b"a"), 2: entry(2, 6, test=b"b"), 3: entry(3, 9)}
            self.assertEqual(self.weights(*(entries[i] for i in order), entries[3], a={2}, b={1}), {3: 1.0})

    def test_a_test_that_starts_to_fail_later_does_not_count(self):
        runs = []

        def run(test, patch):  # passes twice, then fails everywhere, like a test that looks at the clock
            runs.append(patch)
            return "passes" if len(runs) <= 2 else "fails"

        entries = [entry(1, 5), entry(2, 10, test=b"a")]
        validator.challenge_all(entries, run)
        self.assertEqual(validator.weights(entries, OWNER), {1: 1.0})

    def test_copies_are_run_once(self):
        runs = []
        entries = [entry(i, test=b"a", patch=b"same") for i in range(1, 21)]
        validator.challenge_all(entries, lambda test, patch: runs.append(patch) or "passes")
        self.assertEqual(runs, [None, b"same"])

    def test_only_a_clear_failure_removes_a_patch(self):
        for result in ("unclear", "does not build", "error", "refused"):
            entries = [entry(1, 5), entry(2, 10, test=b"a")]
            validator.challenge_all(entries, lambda test, patch, r=result: r if patch == b"patch 1" else "passes")
            self.assertEqual(validator.weights(entries, OWNER), {1: 1.0})

    def test_a_person_can_approve_exactly_one_patch(self):
        entries = [
            entry(1, 5, verdict="needs review"),
            entry(2, 4, verdict="needs review"),
            entry(3, 3, verdict="fail"),
        ]
        validator.approve(entries, {validator.sha(b"patch 1"), validator.sha(b"patch 3")})
        self.assertEqual(validator.weights(entries, OWNER), {1: 1.0})

    def seal(self, *, sealed=1000, hotkey=HOTKEY, by=HOTKEY, patch=b"x"):
        e = entry(1, sealed=sealed, patch=patch)
        validator.check_seal(e, hotkey, chain.seal(by, b"x"), 1000, 1010)
        return e.verdict

    def test_seal(self):
        self.assertEqual(self.seal(), "sealed")
        self.assertEqual(self.seal(sealed=1009), "sealed")
        for late in (0, 999, 1010):
            self.assertEqual(self.seal(sealed=late), "no seal")
        self.assertEqual(self.seal(patch=b"changed later"), "no seal")

    def test_a_copied_seal_is_worthless(self):
        self.assertEqual(self.seal(hotkey=STRANGER.hotkey.ss58_address), "no seal")


class Chain(unittest.TestCase):
    def start(self, **env):
        command = [sys.executable, "-c", "import chain; print(chain.URL)"]
        here = os.path.dirname(os.path.abspath(__file__))
        return subprocess.run(command, cwd=here, env=os.environ | env, capture_output=True, text=True, check=False)

    def test_refuses_mainnet(self):
        for url in ("finney", "wss://entrypoint-finney.opentensor.ai:443"):
            result = self.start(LOCKMEND_CHAIN=url, LOCKMEND_WALLET="w")
            self.assertIn("refusing chain", result.stderr)
            self.assertEqual(result.returncode, 1)

    def test_testnet_never_uses_the_public_test_keys(self):
        self.assertIn("needs a wallet", self.start(LOCKMEND_CHAIN="test", LOCKMEND_NETUID="9").stderr)
        self.assertEqual(self.start(LOCKMEND_CHAIN="test", LOCKMEND_WALLET="w", LOCKMEND_NETUID="9").stdout, "test\n")
        self.assertIn("set LOCKMEND_NETUID", self.start(LOCKMEND_CHAIN="test", LOCKMEND_WALLET="w").stderr)


if __name__ == "__main__":
    unittest.main()
