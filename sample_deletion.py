"""Delete one proof while keeping its source, draft and any finished export."""
import re
import time

import films
import studio


def disposition(film):
    if film.get("sampleDeleted") or film["state"] == "full_running":
        return None
    if film["state"] == "sample_running":
        waiting = film.get("planPending") and not film.get("planComplete") and film.get("assignment")
        return "cancel" if waiting else "stop"
    return "sample"


def delete_sample(data):
    key = data.get("id")
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}", key) or data.get("confirmed") is not True:
        raise ValueError("请从项目列表确认要删除的小样。")
    with studio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        film = studio.read(db, "film", key)
        if film.get("sampleDeleted"):
            return {"id": key, "deleted": True}
        mode = disposition(film)
        if mode is None:
            raise ValueError("完整成片正在制作，请在全片完成后删除小样。")
        requested=data.get("mode")
        # Once a running proof was selected, it may finish or move into the render queue during the dialog.
        running_selection=requested in ("cancel","stop") and film["state"] in ("sample_running","sample_ready","sample_failed")
        if mode!=requested and not running_selection:
            raise ValueError("制作状态已变化，请刷新项目列表后重试。")
        if mode == "cancel":
            job = studio.read(db, "job", film["assignment"])
            if job.get("filmId") != key or job["status"] not in studio.OPEN_JOBS:
                raise ValueError("委托状态已变化，请刷新项目列表后重试。")
            job.update(status="已取消", cancelled=time.time(), note="")
            studio.put(db, "job", job)
        folder = films.ROOT / key
        if folder.resolve() != films.ROOT.resolve() / key:
            raise ValueError("小样输出目录无效。")
        for field in ("sampleUrl", "sampleSeconds", "sampleHash", "sampleSegments"):
            film.pop(field, None)
        film.update(sampleDeleted=True, planPending=False, updated=time.time())
        if not film.get("fullUrl"):
            film.update(state="sample_failed", phase="小样已删除", error="", planIssue=False)
        studio.put(db, "film", film)
    films.remove_sample_files(key)
    return {"id": key, "deleted": True}
