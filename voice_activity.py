"""Local, frame-clock speech activity for a presenter's beak and voice marks."""
from array import array
from bisect import bisect_right
import math
import re
import sys
import wave


def measure(wav, shots, fps):
    with wave.open(str(wav),"rb") as src:
        channels, rate, count=src.getnchannels(),src.getframerate(),src.getnframes()
        if src.getsampwidth()!=2:
            raise ValueError("声纹需要 16 位 PCM 音轨。")
        levels=[]
        for frame in range(math.ceil(count*fps/rate)):
            length=min(count,(frame+1)*rate//fps)-frame*rate//fps
            samples=array("h",src.readframes(length))
            if sys.byteorder!="little": samples.byteswap()
            step=max(1,rate//12000)*channels
            energy=sum(v*v for channel in range(channels) for v in samples[channel::step])
            n=sum(len(range(channel,len(samples),step)) for channel in range(channels))
            levels.append(math.sqrt(energy/max(1,n))/32768)
    voiced=sorted(x for x in levels if x>.003)
    peak=max(.025,voiced[int(.90*(len(voiced)-1))]) if voiced else .025
    floor=max(.003,min(.018,peak*.06))
    starts=[s["start"] for s in shots]
    result=[]; previous=0
    for i,rms in enumerate(levels):
        time=(i+.5)/fps
        j=bisect_right(starts,time)-1
        on=j>=0 and time<shots[j]["end"]
        raw=min(1,max(0,(rms-floor)/(peak-floor)))**.65 if on else 0
        previous=0 if not raw else .78*raw+.22*previous
        result.append(round(255*previous))
    return {"fps":fps,"levels":result}


def time_phrases(shot, voice):
    """Keep the transcript intact, snapping nearby clause starts to pauses in this take."""
    if shot.get("sourceCues"):
        import director
        shot["captions"]=director.captions(shot)
        return
    text = shot["text"]
    breaks = [0]
    for match in re.finditer(r"[^，。！？、；：,;!?\n]+[，。！？、；：,;!?\n]*|[，。！？、；：,;!?\n]+", text):
        first, end = match.span()
        while end - first > 18:
            space = text.rfind(" ", first + 6, first + 19)
            first = space + 1 if space >= 0 else first + 18
            breaks.append(first)
        if end > breaks[-1]:
            breaks.append(end)
    if len(breaks) < 2 or shot["end"] <= shot["start"]:
        return
    fps, levels = voice["fps"], voice["levels"]
    start, duration = shot["start"], shot["end"] - shot["start"]
    silent, onsets = 0, []
    for frame in range(max(0, math.ceil(start * fps)), min(len(levels), math.ceil(shot["end"] * fps))):
        if levels[frame] <= 3:
            silent += 1
        else:
            if silent >= math.ceil(.10 * fps):
                onsets.append((frame / fps - start) / duration)
            silent = 0
    expected = [i / len(text) for i in breaks]
    aligned = [0.]
    for i, at in enumerate(expected[1:-1], 1):
        radius = min(.48 / duration, (at - expected[i-1]) * .4, (expected[i+1] - at) * .4)
        candidates = (on for on in onsets if abs(on - at) <= radius)
        aligned.append(min(candidates, key=lambda on: abs(on - at), default=at))
    aligned.append(1.)
    shot["captions"] = [{"at":at, "text":text[left:right]}
                        for at, left, right in zip(aligned, breaks, breaks[1:])]
    if shot.get("directionSource") != "content":
        return
    def recorded_time(value):
        i = min(len(expected) - 2, max(0, bisect_right(expected, value) - 1))
        phase = (value - expected[i]) / (expected[i+1] - expected[i])
        return aligned[i] + phase * (aligned[i+1] - aligned[i])
    plan = shot["direction"]
    shot["direction"] = {**plan, "beats":[{**beat, "at":recorded_time(beat["at"]),
                                         "until":recorded_time(beat["until"])} for beat in plan["beats"]]}
