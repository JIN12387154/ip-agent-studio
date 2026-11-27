"""Sample the whole source locally and index visual changes separately from speech cues."""
import json
import math
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageStat


def inspect(source, folder, duration):
    folder.mkdir(parents=True,exist_ok=True)
    index = folder/"visual-survey-v1.json"
    sheet = folder/"visual-survey-v1.jpg"
    if index.is_file() and sheet.is_file():
        return json.loads(index.read_text(encoding="utf-8"))
    # Scale before comparing to suppress codec noise. Every sampled second is examined.
    w,h = 224,126
    interval = max(1,math.ceil(duration/1800))
    filters = f"fps=1/{interval}:round=up,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    cmd = ["ffmpeg","-nostdin","-v","error","-threads","2","-i",str(source),"-an","-vf",filters,
           "-pix_fmt","rgb24","-f","rawvideo","-threads","1","pipe:1"]
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        raw = Path(temp)/"frames.rgb"
        with raw.open("wb") as output:
            subprocess.run(cmd,stdout=output,stderr=subprocess.DEVNULL,check=True,timeout=max(120,duration+30),
                           creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        stride = w*h*3
        count = raw.stat().st_size//stride
        if not count:
            raise ValueError("无法读取视频画面，请检查源视频。")
        changes, previous = [], None
        with raw.open("rb") as frames:
            for i in range(count):
                thumb = Image.frombytes("RGB",(w,h),frames.read(stride)).resize((56,32))
                if previous is not None:
                    difference = sum(ImageStat.Stat(ImageChops.difference(previous,thumb)).mean)/3
                    if difference >= 18:
                        changes.append((i,difference))
                previous = thumb
            even = {round(i*(count-1)/11) for i in range(12)}
            picks = sorted(even | {i for i,_ in sorted(changes,key=lambda pair:-pair[1])[:8]})
            board = Image.new("RGB",(w*4,(h+20)*math.ceil(len(picks)/4)),(29,33,36))
            draw = ImageDraw.Draw(board)
            for n,i in enumerate(picks):
                frames.seek(i*stride)
                x,y = n%4*w,n//4*(h+20)
                board.paste(Image.frombytes("RGB",(w,h),frames.read(stride)),(x,y))
                t=i*interval
                draw.text((x+6,y+h+2),f"{t//60:02d}:{t%60:02d}",fill="white")
            tmp = Path(temp)/sheet.name
            board.save(tmp,quality=85)
            tmp.replace(sheet)
        result = {"duration":duration,"sampleInterval":interval,"samples":count,
                  "changeSeconds":sorted(i*interval for i,_ in sorted(changes,key=lambda p:-p[1])[:100]),
                  "keyframeSeconds":[i*interval for i in picks]}
        tmp = Path(temp)/index.name
        tmp.write_text(json.dumps(result),encoding="utf-8")
        tmp.replace(index)
        return result
