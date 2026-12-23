import glob,numpy as np,soundfile as sf,pyworld as pw,librosa,collections
from speechmos import dnsmos
from faster_whisper import WhisperModel
asr=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=2)
R=collections.defaultdict(lambda:collections.defaultdict(list))
for p in sorted(glob.glob('/home/claude/work/voice/cmp/*.wav')):
    v=p.split('/')[-1].rsplit('_',1)[0]; x,sr=sf.read(p)
    f,_=pw.harvest(x.astype(float),sr,f0_floor=70,f0_ceil=450); vv=f[f>0]
    y=librosa.resample(x,orig_sr=sr,target_sr=16000); y=(y/np.abs(y).max()*.9).astype('float32')
    R[v]['f0'].append(np.median(vv)); R[v]['sd_st'].append(np.std(12*np.log2(vv/np.median(vv))))
    R[v]['mos'].append(dnsmos.run(y,sr=16000)['ovrl_mos'])
    s=list(asr.transcribe(y,language='en')[0]); R[v]['lp'].append(np.mean([a.avg_logprob for a in s]))
    R[v]['dur'].append(len(x)/sr)
for v,d in R.items(): print(v,len(d['f0']),{k:round(float(np.mean(a)),3) for k,a in d.items()})
