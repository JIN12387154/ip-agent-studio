"""Export two real samples and compare just the moving prop in their decoded MP4s."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request, urlopen
import uuid


def check(workspace):
    os.environ.update(IP_STUDIO_DATA=str(workspace/"data"), IP_STUDIO_CONFIG_DIR=str(workspace/"agents"),
                      IP_STUDIO_PAPER=str(workspace/"absent"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import server
    import studio
    studio.initialize()
    http = server.StudioServer(("127.0.0.1", 0), server.Handler)
    worker = threading.Thread(target=http.serve_forever, daemon=True)
    worker.start()

    def api(route, fields=None):
        body = json.dumps(fields).encode() if fields is not None else None
        query = Request(f"http://127.0.0.1:{http.server_port}" + route, data=body,
                        headers={"Content-Type":"application/json","X-Studio-Request":"1"})
        with urlopen(query, timeout=20) as response:
            return json.load(response)

    def render(draft):
        film = api("/api/film/start", {"draft":draft["id"], "rev":draft["rev"], "request":uuid.uuid4().hex})
        deadline = time.monotonic() + 240
        while film["state"] == "sample_running" and time.monotonic() < deadline:
            time.sleep(.5)
            film = api("/api/film/" + film["id"])
        folder = studio.DATA/"films"/film["id"]
        if film["state"] != "sample_ready":
            print((folder/"production.log").read_text(encoding="utf-8", errors="replace")[-4000:])
            raise AssertionError(film["phase"])
        assert not film.get("fullUrl")
        rows = subprocess.check_output(["ffmpeg","-v","error","-i",str(folder/"sample.mp4"),"-an",
                                        "-vf","crop=360:230:635:188","-f","framemd5","-"], text=True)
        return [line.rsplit(",", 1)[-1].strip() for line in rows.splitlines() if line and line[0].isdigit()]

    try:
        draft = api("/api/draft", {"ip":"foldbird","template":"paper","aspect":"16:9","source":"text",
                                    "text":"再看这个过程。","title":"信封交接"})
        comparisons = []
        for action in ("让「信封」翻开。","让「信封」退回。"):
            draft = api("/api/shot", {"id":draft["id"],"rev":draft["rev"],"index":0,
                                      "text":draft["shots"][0]["text"],"side":"left","motion":"enter","action":action})
            comparisons.append(render(draft))
        first, second = comparisons
        assert len(first) == len(second) > 30
        changed = sum(a != b for a, b in zip(first, second))
        assert changed > len(first)//2, "Changing the action must change pixels in the prop itself"
        print(f"仅修改画面动作，道具区域有 {changed}/{len(first)} 帧发生变化。")
    finally:
        http.shutdown()
        http.server_close()
        worker.join()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ip-shot-motion-") as folder:
        check(Path(folder))
