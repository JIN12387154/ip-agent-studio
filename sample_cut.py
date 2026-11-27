"""Frame-aligned excerpts from the final narration clock."""
import math


def segments(shots, frames, total, fps):
    """Prefer the director's opening, explanation and consequence, in source order."""
    count = len(shots)
    selected = sorted({f["shot"] for f in frames if type(f.get("shot")) is int and 1 <= f["shot"] <= count})
    if not selected:
        selected = sorted({1, (count + 1) // 2, count})
    result = []
    end_frame = round(total * fps)
    for i, number in enumerate(selected[:3]):
        shot = shots[number - 1]
        start = max(0, math.ceil(shot["start"] * fps - 1e-7))
        end = min(end_frame, math.ceil(shot["end"] * fps - 1e-7))
        if end <= start:
            continue
        limit = 6 * fps
        if end - start > limit:
            # Opening establishes the scene, the explanation centres its action, the result lands.
            anchor = 0 if i == 0 else 1 if i == len(selected) - 1 else .5
            ideal = start + round(anchor * (end - start - limit))
            # For a long shot prefer a whole utterance or a run of adjacent utterances.
            cues = shot.get("sourceCues", ())
            best = None
            for j, cue in enumerate(cues):
                left = max(start, math.ceil(cue["start"] * fps - 1e-7))
                for k in range(j, len(cues)):
                    right = min(end, math.ceil(cues[k]["end"] * fps - 1e-7))
                    length = right - left
                    if length > limit:
                        break
                    if length >= 2 * fps:
                        score = abs(left - ideal) + (limit - length) * .55
                        if best is None or score < best[0]:
                            best = (score, left, right)
            start, end = (best[1], best[2]) if best else (ideal, ideal + limit)
        title = (shot.get("direction") or {}).get("title") or shot["text"][:22]
        result.append({"shot":number, "title":title, "startFrame":start, "endFrame":end})
    if not result:
        # Sub-frame cues can still occur in an otherwise playable source.
        result.append({"shot":1, "title":shots[0]["text"][:22], "startFrame":0, "endFrame":min(end_frame,6*fps)})
    return result


def audio_filter(segments, fps):
    rate = 48000
    parts = []
    for i, part in enumerate(segments):
        start = round(part["startFrame"] * rate / fps)
        end = round(part["endFrame"] * rate / fps)
        parts.append(f"[1:a:0]aresample={rate},apad,atrim=start_sample={start}:end_sample={end},asetpts=PTS-STARTPTS[p{i}]")
    sources = "".join(f"[p{i}]" for i in range(len(segments)))
    return ";".join(parts + [f"{sources}concat=n={len(segments)}:v=0:a=1[speech]"])
