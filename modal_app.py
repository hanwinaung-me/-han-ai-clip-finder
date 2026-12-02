import os, re, uuid, json, time, shutil, subprocess, tempfile, threading
from pathlib import Path
from urllib.parse import urlparse
import requests
import modal
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, HttpUrl
from google import genai
from google.genai import types

app = modal.App("han-ai-clip-finder")
image = (modal.Image.debian_slim(python_version="3.11")
         .apt_install("ffmpeg")
         .pip_install("fastapi", "uvicorn", "requests", "google-genai", "pydantic"))

jobs = {}
lock = threading.Lock()

class JobIn(BaseModel):
    video_url: HttpUrl
    max_clips: int = 12

def auth(token):
    if token != os.environ.get("HAN_API_TOKEN"):
        raise HTTPException(401, "Unauthorized")

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-2500:])
    return p.stdout

def download_video(url, dest):
    # Only fetch ordinary HTTPS media files; no site scraping, DRM bypass or YouTube downloader.
    u = urlparse(str(url))
    if u.scheme != "https":
        raise ValueError("HTTPS video URL only")
    r = requests.get(str(url), stream=True, timeout=(30, 120), headers={"User-Agent":"HAN-AI-Clip-Finder/1.0"})
    r.raise_for_status()
    ctype = r.headers.get("content-type","").lower()
    if not (ctype.startswith("video/") or str(url).lower().split("?")[0].endswith((".mp4",".mov",".mkv",".webm",".m4v"))):
        raise ValueError("URL သည် direct video file မဟုတ်ပါ။")
    limit = 12 * 1024 * 1024 * 1024
    total=0
    with open(dest,"wb") as f:
        for chunk in r.iter_content(1024*1024):
            if chunk:
                total += len(chunk)
                if total > limit: raise ValueError("Video size exceeds 12 GB limit")
                f.write(chunk)
    return total

def probe_duration(path):
    out=run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)])
    return float(out.strip())

def gemini_text(client, prompt, media_path=None, mime="video/mp4"):
    if media_path:
        uploaded=client.files.upload(file=str(media_path), config={"mime_type":mime})
        # Poll until ready
        for _ in range(120):
            f=client.files.get(name=uploaded.name)
            if f.state and str(f.state).upper().endswith("ACTIVE"): break
            if f.state and str(f.state).upper().endswith("FAILED"): raise RuntimeError("Gemini file processing failed")
            time.sleep(5)
        resp=client.models.generate_content(model="gemini-2.5-flash",contents=[f,prompt])
    else:
        resp=client.models.generate_content(model="gemini-2.5-flash",contents=prompt)
    return resp.text or ""

def parse_json(text):
    m=re.search(r"\{.*\}",text,re.S)
    if not m: raise ValueError("AI JSON response မရပါ")
    return json.loads(m.group(0))

def make_voice(client, text, outpath):
    # Gemini TTS availability and Burmese quality depend on model/account region.
    # Fail explicitly rather than silently producing a different language/voice.
    response=client.models.generate_content(
      model="gemini-2.5-flash-preview-tts",
      contents=text,
      config=types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
          voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
          )
        )
      )
    )
    part=response.candidates[0].content.parts[0]
    data=part.inline_data.data
    # Gemini returns PCM; convert raw PCM to WAV then MP3
    raw=outpath.with_suffix(".pcm")
    raw.write_bytes(data)
    run(["ffmpeg","-y","-f","s16le","-ar","24000","-ac","1","-i",str(raw),str(outpath)])
    raw.unlink(missing_ok=True)

def process_job(job_id, video_url, max_clips):
    work=Path(tempfile.mkdtemp(prefix="hanclip_"))
    try:
        jobs[job_id].update(status="downloading",message="Video ကို ယာယီရယူနေသည်...")
        video=work/"source.mp4"
        download_video(video_url,video)
        duration=probe_duration(video)
        jobs[job_id].update(status="analyzing",message=f"Video duration {duration/60:.1f} မိနစ်။ AI ဆန်းစစ်နေသည်...")
        client=genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        # Video >1 hour is split into 20-minute segments to reduce model upload/processing failures.
        segment_seconds=20*60
        segments=[]
        start=0
        while start < duration:
            end=min(duration,start+segment_seconds)
            seg=work/f"segment_{len(segments):03d}.mp4"
            run(["ffmpeg","-y","-ss",str(start),"-i",str(video),"-t",str(end-start),"-vf","scale='min(640,iw)':-2","-r","1","-c:v","libx264","-c:a","aac","-b:a","96k","-preset","veryfast","-crf","30",str(seg)])
            segments.append((seg,start,end))
            start=end
        candidates=[]
        for idx,(seg,offset,end) in enumerate(segments):
            jobs[job_id].update(message=f"AI ဆန်းစစ်နေသည်... အပိုင်း {idx+1}/{len(segments)}")
            prompt = """Analyze this authorized video segment for compelling, self-contained recap moments.
Return ONLY valid JSON: {"clips":[{"start":12.0,"end":58.0,"title":"short Burmese title","reason":"why engaging","recap":"Original Burmese narration, concise, factual, no invented events"}]}.
Times are seconds relative to THIS segment. Pick only genuinely interesting moments, usually 25-90 seconds each. Do not force a fixed count. Avoid duplicates, intros, dead air, and misleading hooks. Recap must be original Burmese wording."""
            txt=gemini_text(client,prompt,seg)
            data=parse_json(txt)
            for c in data.get("clips",[]):
                try:
                    s=max(0,float(c["start"]))+offset
                    e=min(end-offset,float(c["end"]))+offset
                    if e-s>=12 and e-s<=120:
                        c["abs_start"]=s;c["abs_end"]=e;candidates.append(c)
                except Exception: pass
        if not candidates: raise RuntimeError("AI က အသုံးဝင်သော Clip မတွေ့ပါ။")
        # Global ranking/dedup by Gemini text ranking
        compact=[{"i":i,"title":c.get("title",""),"reason":c.get("reason",""),"recap":c.get("recap",""),"start":c["abs_start"],"end":c["abs_end"]} for i,c in enumerate(candidates)]
        ranking=client.models.generate_content(model="gemini-2.5-flash",contents="Select the best non-duplicate moments from this list. Return ONLY JSON {\"selected_indices\":[...]} ordered best first. Choose up to "+str(max_clips)+". List:\n"+json.dumps(compact,ensure_ascii=False))
        chosen=parse_json(ranking.text or "").get("selected_indices",[])[:max_clips]
        jobs[job_id].update(status="rendering",message="မြန်မာအသံနှင့် Clip များ ထုတ်လုပ်နေသည်...")
        outdir=work/"out";outdir.mkdir()
        clips=[]
        for n,i in enumerate(chosen,1):
            if not isinstance(i,int) or i<0 or i>=len(candidates): continue
            c=candidates[i]; start=c["abs_start"]; end=c["abs_end"]
            narration=c.get("recap","")
            if len(narration.strip())<10: continue
            voice=outdir/f"voice_{n:02d}.wav"
            make_voice(client,narration,voice)
            # Render authorized footage with a centered crop and Burmese narration.
            # Subtitle file is generated as one readable caption block; user can revise later.
            srt=outdir/f"sub_{n:02d}.srt"
            safe_text=narration.replace("\\"," ").replace("{","(").replace("}",")").replace("\n"," ")
            srt.write_text("1\\n00:00:00,000 --> 00:01:30,000\\n"+safe_text+"\\n",encoding="utf-8")
            out=outdir/f"han_clip_{n:02d}.mp4"
            run(["ffmpeg","-y","-ss",str(start),"-i",str(video),"-i",str(voice),"-t",str(end-start),
                 "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,subtitles="+str(srt),
                 "-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-crf","24","-c:a","aac","-b:a","160k","-shortest",str(out)])
            # Temporary download link served by this Modal app
            clips.append({"title":c.get("title",f"Clip {n}"),"reason":c.get("reason",""),"start":f"{int(start//60):02d}:{int(start%60):02d}","end":f"{int(end//60):02d}:{int(end%60):02d}","file":out.name})
        if not clips: raise RuntimeError("Clip render မအောင်မြင်ပါ။ TTS model/voice support ကို စစ်ဆေးပါ။")
        jobs[job_id].update(status="completed",message="ပြီးပါပြီ။ Download လုပ်နိုင်ပါပြီ။",clips=clips,output_dir=str(outdir),expires=time.time()+3600)
    except Exception as e:
        jobs[job_id].update(status="failed",error=str(e),message="Processing မအောင်မြင်ပါ။")
    finally:
        # Keep output files for one hour; remove source and intermediate files.
        try:
            for p in work.iterdir():
                if p.name not in ("out",): 
                    if p.is_dir(): shutil.rmtree(p,ignore_errors=True)
                    else: p.unlink(missing_ok=True)
        except Exception: pass

web=FastAPI(title="HAN AI CLIP FINDER")

@web.post("/jobs")
def create_job(data:JobIn, authorization:str=Header(default="")):
    auth(authorization.replace("Bearer ",""))
    jid=uuid.uuid4().hex
    jobs[jid]={"status":"queued","message":"Queue ထဲထည့်ပြီးပါပြီ။","clips":[]}
    threading.Thread(target=process_job,args=(jid,str(data.video_url),min(20,max(1,data.max_clips))),daemon=True).start()
    return {"job_id":jid,"status":"queued"}

@web.get("/jobs/{jid}")
def get_job(jid:str, authorization:str=Header(default="")):
    auth(authorization.replace("Bearer ",""))
    if jid not in jobs: raise HTTPException(404,"Job not found")
    j=jobs[jid].copy()
    if j.get("status")=="completed":
        j["clips"]=[{**c,"download_url":f"/download/{jid}/{c['file']}"} for c in j.get("clips",[])]
    return j

@web.get("/download/{jid}/{filename}")
def download(jid:str,filename:str):
    j=jobs.get(jid)
    if not j or j.get("status")!="completed" or time.time()>j.get("expires",0): raise HTTPException(404,"Download expired")
    if Path(filename).name != filename: raise HTTPException(400,"Bad filename")
    path=Path(j["output_dir"])/filename
    if not path.exists(): raise HTTPException(404,"File missing")
    return FileResponse(path,media_type="video/mp4",filename=filename)

@app.function(image=image, secrets=[modal.Secret.from_name("han-clip-secrets")], timeout=60*60*6)
@modal.asgi_app()
def fastapi_app():
    return web
