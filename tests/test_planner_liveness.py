from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from io import BytesIO
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import films
import model_transport
import production_events as events
import server
import studio


# A real CLI with no stdout until the test releases it, independently observable by its marker.
QUIET_CLI = """
import json
from pathlib import Path
import time
Path('running').touch()
end = time.monotonic() + 8
while not Path('release').is_file() and time.monotonic() < end:
    time.sleep(.02)
print(json.dumps({'event':'result', 'result':{'status':'SUCCESS','response':'test reply'}}))
"""


class PlannerLivenessTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(studio, DATA=self.root, MEDIA=self.root/"media", INBOX=self.root/"inbox"))
        self.enterContext(patch.object(films, "ROOT", self.root/"films"))
        self.enterContext(patch.object(events, "PROBE_INTERVAL", .1))
        studio.initialize()
        draft = studio.create_draft({"title":"测试", "ip":"xiaojing", "template":"paper", "text":"测试。"})
        self.draft_id = draft["id"]

    def job(self, target="google"):
        job = studio.queue("draft", self.draft_id, target, mode="direct", directed=True)
        # Old enough for the previous 180-second stdout watchdog, within the CLI's execution limit.
        job["started"] = time.time() - 200
        job["created"] = job["started"] - 1
        with studio.database() as db:
            studio.put(db, "job", job)
        return job

    def read(self, job):
        with studio.database() as db:
            return studio.read(db, "job", job["id"])

    def progress(self, job):
        return films.progress({"state":"sample_running", "phase":"等待编导", "planPending":True,
                               "created":job["started"]-1, "updated":job["started"]}, self.read(job))

    def wait_for_process(self):
        until = time.monotonic() + 4
        while not (self.root/"running").is_file() and time.monotonic() < until:
            time.sleep(.02)
        self.assertTrue((self.root/"running").is_file())

    def test_silent_cli_stays_alive_and_returns_its_event_without_duplicate_submission(self):
        job = self.job()
        command = [sys.executable, "-c", QUIET_CLI]
        with patch.object(events, "follow", wraps=events.follow) as follow, ThreadPoolExecutor(1) as pool:
            runner = pool.submit(server.follow_agent, job, command, self.root, b"")
            try:
                self.wait_for_process()
                time.sleep(.45)
                server.stop_quiet_assignments()
                self.assertEqual(self.read(job)["status"], "提交中")
                self.assertFalse(runner.done())
                progress = self.progress(job)
                self.assertEqual(progress["worker"]["state"], "cli_alive")
                self.assertGreater(progress["worker"]["checkedAt"], progress["lastAt"])
                self.assertEqual(progress["lastAt"], job["started"])
            finally:
                (self.root/"release").touch()
            code, reply = runner.result(timeout=5)
        self.assertEqual(code, 0)
        self.assertEqual(reply, {"status":"SUCCESS", "response":"test reply"})
        self.assertIsNone(follow.call_args.kwargs["timeout"])
        self.assertIsNone(follow.call_args.kwargs.get("idle_timeout"))

    def test_cancelling_a_quiet_running_cli_stops_the_process_and_preserves_cancel_state(self):
        job = self.job()
        command = [sys.executable, "-c", QUIET_CLI]
        with ThreadPoolExecutor(1) as pool:
            runner = pool.submit(server.follow_agent, job, command, self.root, b"")
            try:
                self.wait_for_process()
                studio.cancel_job({"id":job["id"]})
                with self.assertRaises(InterruptedError):
                    runner.result(timeout=6)
            finally:
                (self.root/"release").touch()
        self.assertEqual(self.read(job)["status"], "已取消")

    def test_a_silent_cli_exiting_nonzero_reports_its_real_exit_code(self):
        job = self.job()
        code, result = server.follow_agent(job, [sys.executable, "-c", "raise SystemExit(17)"], self.root, b"")
        self.assertEqual((code, result), (17, None))

    def test_render_probes_for_sample_and_approved_full_do_not_advance_frame_counts(self):
        for full in (False, True):
            with self.subTest(full=full):
                at = time.time() - 1200
                key = studio.uid()
                record = {"id":key, "state":"full_running" if full else "sample_running",
                          "created":at-1, "approved":at, "updated":at, "phase":"编码中",
                          "renderProgress":{"done":4, "total":30}, "planComplete":True}
                with studio.database() as db:
                    studio.put(db, "film", record)
                attempt = record["approved"] if full else record["created"]
                def alive(pid):
                    films.probe_render(key, full, attempt, pid)
                command = [sys.executable, "-c", QUIET_CLI]
                with ThreadPoolExecutor(1) as pool:
                    run = pool.submit(films.run, command, self.root, timeout=None,
                                      on_line=lambda _:False, on_alive=alive)
                    try:
                        self.wait_for_process()
                        with studio.database() as db:
                            observed = films.progress(studio.read(db, "film", key), {})
                        self.assertEqual(observed["worker"]["state"], "render_alive")
                        self.assertEqual(observed["frames"], {"done":4, "total":30})
                        self.assertEqual(observed["lastAt"], at)
                    finally:
                        (self.root/"release").touch()
                    run.result(timeout=4)
                (self.root/"running").unlink()
                (self.root/"release").unlink()

    def test_pending_http_wait_is_distinct_from_model_progress_and_late_replies_are_discarded(self):
        job = self.job("localapi")
        waiting = threading.Event()
        release = threading.Event()
        disconnected = threading.Event()
        def endpoint(handler):
            handler.rfile.read(int(handler.headers["Content-Length"]))
            waiting.set()
            if cancel:
                handler.connection.settimeout(5)
                if handler.connection.recv(1) == b"":
                    disconnected.set()
            elif release.wait(8):
                handler.send_response(200)
                handler.end_headers()
                handler.wfile.write(b'{"choices":[{"message":{"content":"model reply"}}]}')
        class LocalModel(BaseHTTPRequestHandler):
            do_POST = endpoint
            def log_message(self, *args):
                pass

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), LocalModel)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval":.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(httpd.shutdown)
        self.enterContext(patch.object(model_transport, "CONNECT_TIMEOUT", .1))
        profile = {"base":f"http://127.0.0.1:{httpd.server_port}", "key":"", "model":"test"}
        self.enterContext(patch.dict(server.con.PROFILES, {"localapi":profile}))
        def call():
            return server.con.completion("localapi", "测试")

        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                waiting.clear()
                release.clear()
                with ThreadPoolExecutor(1) as pool:
                    worker = pool.submit(server.await_api, job, call)
                    try:
                        self.assertTrue(waiting.wait(2))
                        time.sleep(.3)
                        server.stop_quiet_assignments()
                        self.assertFalse(worker.done())
                        view = self.progress(job)
                        self.assertEqual(view["worker"]["state"], "api_waiting")
                        self.assertEqual(view["lastAt"], job["started"])
                        if cancel:
                            studio.cancel_job({"id":job["id"]})
                            with self.assertRaises(InterruptedError):
                                worker.result(timeout=6)
                            self.assertTrue(disconnected.wait(2), "cancel must close the pending response socket")
                    finally:
                        release.set()
                    if not cancel:
                        self.assertEqual(worker.result(timeout=3), "model reply")
        self.assertEqual(self.read(job)["status"], "已取消")

    def test_model_apis_wait_for_generation_while_still_propagating_real_errors(self):
        job = self.job("doubao")
        def disconnected():
            raise ConnectionError("connection closed")
        with self.assertRaisesRegex(ConnectionError, "connection closed"):
            server.await_api(job, disconnected)
        reply = {"choices":[{"message":{"content":"response"}}]}
        with patch.object(server, "build_opener") as opener:
            opener.return_value.open.return_value = BytesIO(json.dumps(reply).encode())
            self.assertEqual(server.ark_text(job, "", "bot"), "response")
            self.assertIsNone(opener.return_value.open.call_args.kwargs["timeout"])
        with patch.dict(server.con.PROFILES, {"localapi":{"base":"http://127.0.0.1", "key":"", "model":"test"}}), patch.object(server.con, "api_request", return_value=reply) as api:
            self.assertEqual(server.con.completion("localapi", "test"), "response")
            self.assertIsNone(api.call_args.kwargs["timeout"])

    def test_another_service_can_observe_legacy_or_stale_jobs_without_claiming_activity(self):
        job = self.job()
        observe = """
import json
import sys
import films
import server
import studio
server.stop_quiet_assignments()
with studio.database() as db:
    task = studio.read(db, 'job', sys.argv[1])
film = {'state':'sample_running', 'phase':'等待', 'planPending':True,
        'created':task['started']-1, 'updated':task['started']}
proof = films.progress(film, task).get('worker') or {}
print(json.dumps([task['status'], proof.get('state')]))
"""
        def observe_from_other_service(record):
            with studio.database() as db:
                studio.put(db, "job", record)
                db.execute("UPDATE records SET updated=? WHERE kind='job' AND id=?",
                           (record["started"], record["id"]))
            run = subprocess.run([sys.executable, "-X", "utf8", "-c", observe, record["id"]],
                                 cwd=studio.APP, env={**os.environ, "IP_STUDIO_DATA":str(self.root)},
                                 capture_output=True, check=True, timeout=10, encoding="utf-8")
            return json.loads(run.stdout)
        self.assertEqual(observe_from_other_service(job), ["提交中", "unknown"])
        probe = {"attempt":job["started"], "kind":"cli", "checkedAt":job["started"],
                 "ownerPid":os.getpid(), "pid":os.getpid()}
        self.assertEqual(observe_from_other_service({**job, "runnerPid":os.getpid(), "workerProbe":probe}),
                         ["提交中", "unknown"])

        # This PID belonged to a real process which has definitely exited.
        with subprocess.Popen([sys.executable, "-c", "pass"]) as done:
            done.wait(timeout=4)
        stopped = observe_from_other_service({**job, "runnerPid":done.pid})
        self.assertEqual(stopped[0], "待核对")
