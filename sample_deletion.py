"""Delete a sample or a finished version while retaining its shared source materials."""
import re
import shutil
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


def output_paths(key):
    if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{32}",key):
        raise ValueError("成片版本编号无效。")
    root=films.ROOT
    folder=root/key
    staging=root/(".deleting-"+key)
    expected=studio.DATA.resolve()/"films"
    if root.resolve()!=expected or any(p.is_symlink() or p.resolve()!=expected/p.name for p in (folder,staging)):
        raise ValueError("成片输出目录无效，已停止清理。")
    return folder,staging


def purge_output(key):
    with studio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        film=studio.read(db,"film",key)
        if film.get("outputDeleted"):
            return
        if film["state"]!="output_deleting":
            raise ValueError("请先确认删除这版完整成片。")
        folder,staging=output_paths(key)
        try:
            if folder.exists():
                if not folder.is_dir() or staging.exists():
                    raise ValueError("成片清理目录发生冲突，请检查项目输出目录后重试。")
                folder.rename(staging)
            if staging.exists():
                if not staging.is_dir():
                    raise ValueError("成片清理目录无效。")
                shutil.rmtree(staging)
        except OSError as exc:
            raise ValueError("成片文件未清理完毕。请关闭占用该文件的播放器或编辑器，检查文件权限后重试。") from exc
        # Keep the draft relationship and request id so old clients cannot recreate the list entry.
        marker={k:film.get(k) for k in ("id","draft","rev","request")}
        marker.update(state="deleted",phase="成片已删除",outputDeleted=True,sampleDeleted=True,updated=time.time())
        studio.put(db,"film",marker)
        db.execute("DELETE FROM records WHERE kind='look-archive' AND id=?",(key,))


def delete_output(data):
    if data.get("confirmed") is not True:
        raise ValueError("请先确认删除这版完整成片及其生成文件。")
    key=data.get("id")
    output_paths(key)
    with studio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        film=studio.read(db,"film",key)
        if not film.get("outputDeleted") and film["state"]!="output_deleting":
            if not films.can_delete_output(film):
                raise ValueError("只能删除已经生成的完整成片。请刷新项目状态后重试。")
            for field in ("sampleUrl","sampleHash","fullUrl","fullHash"):
                film.pop(field,None)
            film.update(state="output_deleting",sampleDeleted=True,phase="成片文件待清理",updated=time.time())
            studio.put(db,"film",film)
    # Save the intent first so a restart can finish a directory move or a partial cleanup.
    purge_output(key)
    return {"id":key,"deleted":True}


def resume_output_cleanup():
    with studio.database() as db:
        pending=[r[0] for r in db.execute(
            "SELECT id FROM records WHERE kind='film' AND json_extract(body,'$.state')='output_deleting'")]
    for key in pending:
        try:
            purge_output(key)
        except ValueError:
            # Files still in use stay visible in the project list with a retry action.
            continue
