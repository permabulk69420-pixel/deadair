import sys,numpy as np,glob
sys.path.insert(0,'/home/claude/work/deep/audio')
from lib import *
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
def band(x,fs,lo=500,hi=4000):
    return sg.sosfilt(sg.butter(4,[lo,hi],"bp",fs=fs,output="sos"),x,axis=0)
def itd(x,fs):
    a,b=band(x,fs,300,1500).T
    lags=np.arange(-40,41); n=len(a)
    c=[np.dot(a[40:n-40],np.roll(b,l)[40:n-40]) for l in lags]
    return lags[int(np.argmax(c))]/fs*1e6
print("-- spatial (ILD = right minus left after speaker filter; ITD + = left ear later, source on the right)")
for n in ('sea_bubbles','sea_seeker','cab_knob'):
    for y in (0,90,180,270):
        x,fs=load(f'an/{n}_{y}.wav'); s=spk(x,fs)
        print(f"{n:12s} yaw {y:3d}: ILD {db(rms(s[:,1]))-db(rms(s[:,0])):6.1f} dB  ITD {itd(x[:int(1.5*fs)],fs):6.0f} us  level {db(rms(s)):6.1f}")
for d in (6,20,60,200):
    x,fs=load(f'an/dist_{d}.wav'); s=spk(x,fs)
    f,P=sg.welch(x.mean(1),fs,nperseg=4096); print(f"distance {d:3d} m: loud {loud(s,fs):6.1f}  spectral centre {(f*P).sum()/P.sum():5.0f} Hz")
print("-- speech over everything, 500-4000 Hz, 400 ms windows where the voice is sounding")
for r,nm in enumerate(('RADIO','SEA')):
    both,fs=load(f'an/speech_r{r}_p0.wav'); sp,_=load(f'an/speech_r{r}_p1.wav'); ot,_=load(f'an/speech_r{r}_p2.wav')
    S=band(sp,fs); B=band(both,fs); O=B-S       # the rest = mix minus the voice (limiter differences count against us)
    n=int(.4*fs); marg=[]; marg_w=[]
    levs=[rms(S[i:i+n]) for i in range(int(1.4*fs),int(13.5*fs)-n,n//2)]
    thr=max(levs)*10**(-10/20)
    for i in range(int(1.4*fs),int(13.5*fs)-n,n//2):
        if rms(S[i:i+n])>thr: marg.append(db(rms(S[i:i+n]))-db(rms(O[i:i+n])))
    before=band(ot,fs)
    print(f"{nm}: margin min {min(marg):5.1f} dB, median {np.median(marg):5.1f}; speech {db(rms(S[int(2*fs):int(13*fs)])):6.1f} dBFS, the rest alone before ducking {db(rms(before[int(2*fs):int(13*fs)])):6.1f}")
print("-- clicks: largest second difference vs local level (values over 12 are flagged)")
for n in ('jumps','jumps_amb','jumps_tone','stress','demo_dive_70s','demo_cabin','demo_calls'):
    p=f'an/{n}.wav'
    if not glob.glob(p): p=f'out/{n}.wav'
    if not glob.glob(p): continue
    x,fs=load(p)
    hp=sg.sosfilt(sg.butter(4,9000,'hp',fs=fs,output='sos'),x,axis=0)
    w=int(.01*fs); m=np.abs(hp).max(1); k=len(m)//w
    pk=m[:k*w].reshape(k,w).max(1); r=np.sqrt((hp[:k*w]**2).mean(1).reshape(k,w).mean(1))
    ref=np.array([np.median(r[max(0,i-15):i+16]) for i in range(k)])
    ratio=np.where(pk>0.02,pk/(ref+1e-4),0)
    d=np.abs(np.diff(x,axis=0)).max()
    print(f"{n:14s} peak {db(np.abs(x).max()):6.1f}  max sample step {d:.3f}  HF spike ratio max {ratio.max():6.1f} at {ratio.argmax()*.01:5.2f}s  samples>=0.95: {(np.abs(x)>=0.95).sum()}")
def spec(names,out):
    fig,ax=plt.subplots(len(names),1,figsize=(14,2.7*len(names)))
    for a,p in zip(np.atleast_1d(ax),names):
        x,fs=load(p); a.specgram(x.mean(1)+1e-9,NFFT=2048,Fs=fs,noverlap=1024,vmin=-120,vmax=-35,cmap='magma'); a.set_ylim(0,6000); a.set_title(p.split('/')[-1])
    plt.tight_layout(); plt.savefig(out,dpi=80); plt.close()
spec(['out/demo_dive_70s.wav','out/demo_depth_sweep.wav','out/demo_calls.wav','out/demo_cabin.wav'],'an/spec_demo.png')
spec(['an/jumps.wav','an/jumps_tone.wav','an/speech_r0_p0.wav','an/speech_r1_p0.wav'],'an/spec_checks.png')
