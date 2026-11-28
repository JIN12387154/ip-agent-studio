import unittest
from unittest.mock import Mock

from server import Handler, UPLOAD_LIMITS


class UploadLimitTests(unittest.TestCase):
    def request(self, kind, length):
        request = Mock(spec=Handler)
        request.path = "/api/upload?kind=" + kind + "&name=test.mp4"
        request.headers = {"Content-Length": str(length)}
        request.local_request.return_value = True
        return request

    def test_request_allows_one_gb_to_reach_the_media_handler(self):
        self.assertEqual(UPLOAD_LIMITS["media"], 1_000_000_000)
        for kind in ("audio", "video"):
            with self.subTest(kind=kind):
                request = self.request(kind, 1_000_000_000)
                Handler.do_POST(request)
                request.upload.assert_called_once_with({"kind":[kind], "name":["test.mp4"]}, 1_000_000_000)

    def test_oversized_bodies_are_rejected_before_reading_from_the_socket(self):
        for kind, length, message in (("video", 1_000_000_001, "1 GB"), ("image", 16_000_001, "16 MB")):
            with self.subTest(kind=kind):
                request = self.request(kind, length)
                request.upload.side_effect = lambda query, size: Handler.upload(request, query, size)
                Handler.do_POST(request)
                body, status = request.send_json.call_args.args
                self.assertEqual(status, 400)
                self.assertIn(message, body["error"])
