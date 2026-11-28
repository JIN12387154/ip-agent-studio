"""Interrupt a non-streaming model response on cancellation, including a wait for headers."""
import http.client
import socket
import threading
from urllib.request import HTTPHandler, HTTPSHandler

CONNECT_TIMEOUT=30
_local=threading.local()


class PendingRequest:
    def __init__(self):
        self.lock=threading.Lock()
        self.socket=None
        self.cancelled=False

    def run(self,call):
        _local.pending=self
        try:
            return call()
        finally:
            del _local.pending
            with self.lock:
                self.socket=None

    def attach(self,sock):
        with self.lock:
            if self.cancelled:
                sock.close()
                raise InterruptedError("委托已取消")
            self.socket=sock

    def cancel(self):
        with self.lock:
            self.cancelled=True
            if self.socket is not None:
                try:
                    self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


class ModelConnection:
    def connect(self):
        # DNS/TCP/TLS establishment has its own bound. Waiting for a generated answer does not.
        self.timeout=CONNECT_TIMEOUT
        super().connect()
        self.sock.settimeout(None)
        _local.pending.attach(self.sock)


class ModelHTTP(ModelConnection,http.client.HTTPConnection):
    pass


class ModelHTTPS(ModelConnection,http.client.HTTPSConnection):
    pass


class ModelHTTPHandler(HTTPHandler):
    def http_open(self,req):
        return self.do_open(ModelHTTP,req)


class ModelHTTPSHandler(HTTPSHandler):
    def https_open(self,req):
        return self.do_open(ModelHTTPS,req,context=self._context)


def handlers():
    return (ModelHTTPHandler(),ModelHTTPSHandler()) if getattr(_local,"pending",None) else ()
