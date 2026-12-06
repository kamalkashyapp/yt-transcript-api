import os,re,secrets
from urllib.parse import urlparse,parse_qs
from fastapi import FastAPI,HTTPException,Header
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound,TranscriptsDisabled,VideoUnavailable,RequestBlocked,IpBlocked
app=FastAPI(title='YT Transcript API',version='1.0.0')
class Request(BaseModel):
    url:str
    language:str='hi'
    format:str='json'
def video_id(value):
    value=value.strip()
    if re.fullmatch(r'[\w-]{11}',value, re.ASCII): return value
    p=urlparse(value)
    if p.scheme not in ('http','https'): raise HTTPException(400,'Invalid URL')
    if p.hostname=='youtu.be': v=p.path.strip('/')
    elif p.hostname in ('youtube.com','www.youtube.com','m.youtube.com'):
        v=parse_qs(p.query).get('v',[''])[0] if p.path=='/watch' else (p.path.split('/')[2] if len(p.path.split('/'))==3 and p.path.split('/')[1] in ('shorts','live','embed') else '')
    else: v=''
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',v): raise HTTPException(400,'Invalid video ID')
    return v
def stamp(t,sep):
    ms=max(0,round(t*1000)); s,ms=divmod(ms,1000); m,s=divmod(s,60); h,m=divmod(m,60)
    return f'{h:02}:{m:02}:{s:02}{sep}{ms:03}'
@app.get('/api/health')
def health(): return {'status':'ok'}
@app.post('/api/v1/transcript')
def transcript(req:Request,x_api_key:str=Header(default='')):
    key=os.getenv('TRANSCRIPT_API_KEY')
    if not key: raise HTTPException(503,'Server API key not configured')
    if not secrets.compare_digest(x_api_key.encode(),key.encode()): raise HTTPException(401,'Invalid API key')
    vid=video_id(req.url)
    if req.format not in ('json','txt','srt','vtt'): raise HTTPException(400,'Unsupported format')
    try:
        result=YouTubeTranscriptApi().fetch(vid,languages=[req.language])
    except (NoTranscriptFound,TranscriptsDisabled,VideoUnavailable): raise HTTPException(404,'Requested captions unavailable')
    except (RequestBlocked,IpBlocked): raise HTTPException(503,'YouTube blocked the server IP')
    except Exception: raise HTTPException(502,'Caption provider request failed')
    rows=result.to_raw_data(); full=' '.join(r['text'] for r in rows)
    if req.format=='txt': return PlainTextResponse(full)
    if req.format in ('srt','vtt'):
        sep=',' if req.format=='srt' else '.'
        blocks=[]
        for i,r in enumerate(rows,1):
            blocks.append((f'{i}\n' if req.format=='srt' else '')+f"{stamp(r['start'],sep)} --> {stamp(r['start']+r['duration'],sep)}\n{r['text']}")
        return PlainTextResponse(('WEBVTT\n\n' if req.format=='vtt' else '')+'\n\n'.join(blocks)+'\n',media_type='text/vtt' if req.format=='vtt' else 'text/plain')
    return {'success':True,'video_id':vid,'language':result.language_code,'is_generated':result.is_generated,'transcript':rows,'full_text':full}
