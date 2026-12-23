"""Resumable: each line's chosen take is recorded in takes/<id>.json; delete to redo."""
import os, sys, re, json, zlib, numpy as np, soundfile as sf, pyworld as pw, onnxruntime as rt, librosa
from scipy import signal
from kokoro_onnx import Kokoro
from faster_whisper import WhisperModel
import pyloudnorm as pyln
SR=24000; W='/home/claude/work/deep/voice'; M='/home/claude/work/voice/model'; OUT='/home/claude/deep/voice'
os.makedirs(OUT,exist_ok=True); os.makedirs(W+'/takes',exist_ok=True)
VOICE='bf_emma'; TARGET=-20.0
LINES=[l.rstrip('\n').split('\t') for l in open('/home/claude/work/deep/LINES.tsv') if l.strip()][1:]
CRIT={'left','right','handle','push','lights','claw','basket','knob','orange','hull'}
_k=_a=None
def kok():
    global _k
    if not _k:
        so=rt.SessionOptions(); so.intra_op_num_threads=2; so.inter_op_num_threads=1
        _k=Kokoro.from_session(rt.InferenceSession(M+'/kokoro-v1.0.onnx',so,providers=['CPUExecutionProvider']),M+'/voices-v1.0.bin')
    return _k
def asr():
    global _a
    if not _a: _a=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
    return _a
def hear(x,words=False):
    y=librosa.resample(x.astype('float32'),orig_sr=SR,target_sr=16000)
    segs=list(asr().transcribe(y,language='en',beam_size=5,condition_on_previous_text=False,word_timestamps=words)[0])
    if words: return [w for s in segs for w in s.words]
    return ' '.join(s.text.strip() for s in segs)
NUM={'80':'eighty','50':'fifty','9':'nine','200':'two hundred'}
def norm(t):
    t=t.lower().replace('’',"'").replace('-',' ').replace("'ll",' will').replace("'re",' are')
    t=re.sub(r"[^a-z0-9' ]",' ',t)
    out=[]
    for w in t.split():
        w=NUM.get(w,w).strip("'")
        w={'ok':'okay','metres':'meters','metre':'meter','colour':'color','all right':'alright'}.get(w,w)
        if w: out+=w.split()
    return out
def align(r,h):
    n,m=len(r),len(h); D=np.zeros((n+1,m+1),int); D[:,0]=range(n+1); D[0,:]=range(m+1)
    for i in range(1,n+1):
        for j in range(1,m+1):
            D[i,j]=min(D[i-1,j]+1,D[i,j-1]+1,D[i-1,j-1]+(r[i-1]!=h[j-1]))
    i,j,bad=n,m,[]
    while i or j:
        if i and j and D[i,j]==D[i-1,j-1]+(r[i-1]!=h[j-1]):
            if r[i-1]!=h[j-1]: bad.append((r[i-1],h[j-1]))
            i-=1;j-=1
        elif i and D[i,j]==D[i-1,j]+1: bad.append((r[i-1],'')); i-=1
        else: bad.append(('',h[j-1])); j-=1
    return int(D[n,m]),bad[::-1]
def critbad(bad): return [b for b in bad if b[0] in CRIT or b[1] in CRIT]

def trim(x,db=-42):
    h=int(.005*SR); e=np.array([np.sqrt(np.mean(x[i:i+h]**2)) for i in range(0,len(x),h)])
    on=np.where(e>e.max()*10**(db/20))[0]
    a=max(0,on[0]*h-int(.012*SR)); b=min(len(x),(on[-1]+1)*h+int(.05*SR)); y=x[a:b].copy()
    f=int(.008*SR); y[:f]*=np.linspace(0,1,f); y[-f:]*=np.linspace(1,0,f); return y
def speak(text,speed):
    x,sr=kok().create(text,voice=VOICE,speed=speed,lang='en-gb'); assert sr==SR
    return trim(x.astype(np.float64))
def odd_voice(x):
    f,t=pw.harvest(x,SR,f0_floor=80,f0_ceil=420,frame_period=5.0)
    f=pw.stonemask(x,f,t,SR); sp=pw.cheaptrick(x,f,t,SR); ap=pw.d4c(x,f,t,SR)
    v=f>0; med=np.median(f[v]); g=f.copy(); g[v]=med*(f[v]/med)**0.55
    e=np.sqrt(sp.sum(1)); quiet=(~v)&(e<np.percentile(e,35)); sp[quiet]*=0.1   # no breath
    ap=ap*0.92
    a=pw.synthesize(g,sp,ap,SR,5.0)
    b=pw.synthesize(g*2**(8/1200),sp,ap,SR,5.0)
    d=int(.014*SR); b=np.concatenate([np.zeros(d),b])[:len(a)]
    return a+b*10**(-18/20)
def build(text,style,speed,split,pscale):
    sents=re.split(r'(?<=[.?!])\s+',text) if split else [text]
    segs=[speak(s,speed) for s in sents]
    if style=='odd': segs=[odd_voice(s) for s in segs]
    out=[]; spans=[]; n=0
    for i,(s,g) in enumerate(zip(sents,segs)):
        spans.append((n/SR,(n+len(g))/SR)); out.append(g); n+=len(g)
        if i<len(sents)-1:
            p={'calm':0.36,'broken':0.34,'odd':0.78}[style]
            if s.endswith('?'): p+=0.08
            z=np.zeros(int(max(0,p*pscale-0.06)*SR)); out.append(z); n+=len(z)
    x=np.concatenate(out)
    if not split and style=='odd': pass
    return x,spans
def shelf(x,f0,db):
    A=10**(db/40); w=2*np.pi*f0/SR; al=np.sin(w)/2*np.sqrt(2); c=np.cos(w); s=2*np.sqrt(A)*al
    b=[A*((A+1)-(A-1)*c+s),2*A*((A-1)-(A+1)*c),A*((A+1)-(A-1)*c-s)]
    a=[(A+1)+(A-1)*c+s,-2*((A-1)+(A+1)*c),(A+1)+(A-1)*c-s]
    return signal.lfilter(np.array(b)/a[0],np.array(a)/a[0],x)
def compress(x,thr_db,ratio):
    env=np.sqrt(signal.sosfiltfilt(signal.butter(2,25,fs=SR,output='sos'),x**2).clip(1e-12))
    db=20*np.log10(env); g=-np.maximum(0,db-thr_db)*(1-1/ratio); return x*10**(g/20)
_meter=pyln.Meter(SR)
def kw(x):
    for f in _meter._filters.values(): x=f.apply_filter(x)
    return x
def voiced_mask(x):
    f,t=pw.harvest(x,SR,f0_floor=80,f0_ceil=420,frame_period=10.0)
    h=int(.01*SR); e=np.array([np.sqrt(np.mean(x[i*h:(i+1)*h]**2)+1e-20) for i in range(len(x)//h)])
    n=min(len(e),len(f)); return (f[:n]>0)&(e[:n]>e.max()*0.06),h,n
def vlevel(x,weight=True):
    m,h,n=voiced_mask(x); y=kw(x) if weight else x
    return 10*np.log10(np.mean(np.concatenate([y[i*h:(i+1)*h] for i in range(n) if m[i]])**2))
def limit(x,ceil=10**(-1.2/20)):
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    g=np.minimum(1,ceil/(np.abs(x)+1e-12)); w=int(.004*SR)
    g=uniform_filter1d(minimum_filter1d(g,2*w+1),w); return np.clip(x*g,-ceil,ceil)
def finish(x,style,seed):
    rng=np.random.default_rng(seed)
    x=np.concatenate([np.zeros(int(.02*SR)),x/np.abs(x).max()*0.5,np.zeros(int(.06*SR))])
    if style=='odd':
        x=signal.sosfilt(signal.butter(2,65,'hp',fs=SR,output='sos'),x)
        x=shelf(x,220,2.0); x=compress(x,-22,2.2)
    else:
        bp=signal.butter(4,[260,4500],'bandpass',fs=SR,output='sos')
        x=signal.sosfilt(bp,x)
        x+=0.35*signal.sosfilt(signal.butter(2,[1600,3600],'bandpass',fs=SR,output='sos'),x)
        x=compress(x,-22,2.5); p=np.percentile(np.abs(x),99.5)
        x=np.tanh(1.5*x/p)*p/1.5
        x=signal.sosfilt(bp,x)
    for _ in range(3):
        x=limit(x*10**((TARGET-vlevel(x))/20))
    if style!='odd':
        nz=signal.sosfilt(signal.butter(3,[300,4200],'bandpass',fs=SR,output='sos'),rng.standard_normal(len(x)))
        hum=np.sin(2*np.pi*400*np.arange(len(x))/SR)
        nz=nz/nz.std()*10**((TARGET-40)/20)+hum*10**((TARGET-52)/20)
        f=int(.01*SR); nz[:f]*=np.linspace(0,1,f); nz[-f:]*=np.linspace(1,0,f); x=limit(x+nz)
    return x
def noisy(x,seed=1):
    y=signal.sosfilt(signal.butter(4,250,'hp',fs=SR,output='sos'),x)
    m,h,n=voiced_mask(x); p=np.mean(np.concatenate([y[i*h:(i+1)*h] for i in range(n) if m[i]])**2)
    return y+np.random.default_rng(seed).standard_normal(len(y))*np.sqrt(p/10**1.2)
def f0stats(x):
    f,t=pw.harvest(x,SR,f0_floor=90,f0_ceil=420,frame_period=5.0); v=f>0
    med=np.median(f[v]); st=12*np.log2(f[v]/med); st=st[np.abs(st)<12]
    c=np.interp(np.linspace(0,1,40),np.linspace(0,1,len(st)),st)
    return dict(med=float(med),sd=float(st.std()),contour=[round(float(a),2) for a in c])
def radio_break(x,text,seed):
    rng=np.random.default_rng(seed)
    ws=hear(x,True); names=[norm(w.word)[0] for w in ws]
    i=names.index("don't"); cut=ws[i].end
    a,b=int((cut-.08)*SR),int((cut+.10)*SR); h=int(.005*SR)
    e=[np.mean(x[j:j+h]**2) for j in range(a,b,h)]; c=a+int(np.argmin(e))*h
    x=x[:c].copy()
    def gap(t,d,att=0.04):
        i,j=int(t*SR),min(len(x),int((t+d)*SR)); r=int(.004*SR)
        g=np.full(j-i,att); g[:r]=np.linspace(1,att,r); g[-r:]=np.linspace(att,1,r); x[i:j]*=g
    def burst(t,d,lvl):
        i,j=int(t*SR),min(len(x),int((t+d)*SR))
        nz=signal.sosfilt(signal.butter(3,[350,4300],'bandpass',fs=SR,output='sos'),rng.standard_normal(j-i))
        env=np.minimum(1,np.minimum(np.arange(j-i),np.arange(j-i)[::-1])/(.006*SR))
        x[i:j]+=nz/nz.std()*10**(lvl/20)*env*(0.7+0.3*np.sign(np.sin(2*np.pi*37*np.arange(j-i)/SR)))
    W_={n:w for n,w in zip(names,ws)}
    # holes and static kept off the key noun
    gap((W_['just'].start+W_['just'].end)/2,0.06)
    burst(W_['went'].end+.09,0.18,-24)
    gap(W_['can'].start+.04,0.05)
    burst(W_['me'].end+.02,0.24,-20); gap(W_['me'].end+.10,0.09,0.0)
    gap(W_["don't"].start+.09,0.035,0.15)
    tail=np.zeros(int(.11*SR)); x=np.concatenate([x,tail]); burst(c/SR-.004,0.10,-18)
    return np.clip(x,-.9,.9)

def make(i,style,text,speed,split,pscale):
    seed=zlib.crc32(i.encode())
    src=text+' move from there.' if style=='broken' else text
    x,_=build(src,style,speed,split,pscale)
    x=finish(x,style,seed)
    if style=='broken':
        x=radio_break(x,text,seed)
        for _ in range(2): x=limit(x*10**((TARGET-vlevel(x))/20))
    return pcm(tighten(x,style))

def tighten(x,style):
    x=x[int(.015*SR):len(x) if style=='broken' else len(x)-int(.035*SR)].copy(); f=int(.004*SR)
    x[:f]*=np.linspace(0,1,f)
    if style!='broken': x[-f:]*=np.linspace(1,0,f)
    return x
def pcm(x): return np.round(np.clip(x,-1,1)*32767)/32768
def evaluate(x,text,style):
    ref=norm(text); c=hear(x); n=hear(noisy(x))
    ec,bc=align(ref,norm(c)); en,bn=align(ref,norm(n))
    return dict(clean=c,noisy=n,ec=ec,en=en,n=len(ref),crit=critbad(bc)+critbad(bn),bad=[bc,bn],**f0stats(x))

SPEEDS={'calm':[(0.94,True),(0.94,False),(0.90,True),(0.98,False),(0.88,False),(0.98,True),(0.85,True),(1.02,False)],
        'broken':[(0.94,True),(0.90,True),(0.98,True),(0.88,True)],
        'odd':[(0.82,True),(0.85,True),(0.79,True),(0.88,True),(0.82,False),(0.85,False),(0.76,True)]}
def score(r,style):
    s=100*len(r['crit'])+10*(r['ec']+r['en'])
    lo,hi=(1.0,3.6) if style=='odd' else (1.8,5.5)
    s+=5*(max(0,lo-r['sd'])+max(0,r['sd']-hi))
    return s
def write_json():
    d={}
    for l in open('/home/claude/work/deep/LINES.tsv'):
        if not l.strip() or l.startswith('id\t'): continue
        i,_,text=l.rstrip('\n').split('\t'); p=f'{OUT}/{i}.wav'
        if os.path.exists(p) and os.path.exists(f'{W}/takes/{i}.json'):
            d[i]={'text':text,'seconds':round(sf.info(p).duration,3)}
    with open(OUT+'/lines.json.tmp','w') as f: json.dump(d,f,indent=1,ensure_ascii=False)
    os.replace(OUT+'/lines.json.tmp',OUT+'/lines.json')
def run(i,style,text,force_from=0):
    best=None; tried=[]
    for k,(sp,split) in enumerate(SPEEDS[style]):
        if k<force_from: continue
        ps=1.0
        try: x=make(i,style,text,sp,split,ps)
        except (ValueError,KeyError) as e: print(i,'take fail',k,repr(e)); continue
        r=evaluate(x,text,style); r.update(take=k,speed=sp,split=split,score=score(r,style))
        tried.append(k)
        if best is None or r['score']<best[0]['score']: best=(r,x)
        if r['score']==0: break
    r,x=best; r['secs']=len(x)/SR
    sf.write(f'{OUT}/{i}.wav',x,SR,subtype='PCM_16')
    json.dump(r,open(f'{W}/takes/{i}.json','w'))
    write_json()
    print(i,style,r['take'],len(tried),f"{r['secs']:.2f}s err={r['ec']}/{r['en']} sd={r['sd']:.2f} f0={r['med']:.0f}",
          '' if not (r['ec'] or r['en']) else r['bad'],flush=True)
if __name__=='__main__':
    for i,style,text in LINES:
        if not os.path.exists(f'{W}/takes/{i}.json'): run(i,style,text)
    write_json(); print('DONE')
