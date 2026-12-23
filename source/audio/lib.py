import numpy as np, scipy.signal as sg, wave
def load(p):
    w=wave.open(p); fs=w.getframerate()
    return np.frombuffer(w.readframes(w.getnframes()),np.int16).reshape(-1,2).astype(np.float64)/32768, fs
def spk(x,fs):
    """what small open speakers deliver to the ear: 250 Hz high-pass, then A-weighting (per channel)"""
    hp=sg.butter(3,250,"hp",fs=fs,output="sos"); x=sg.sosfilt(hp,x,axis=0)
    X=np.fft.rfft(x,axis=0); f=np.fft.rfftfreq(len(x),1/fs)+1e-3
    A=(12194**2*f**4)/((f**2+20.6**2)*np.sqrt((f**2+107.7**2)*(f**2+737.9**2))*(f**2+12194**2))
    A*=10**(2.0/20)
    return np.fft.irfft(X*A[:,None],n=len(x),axis=0)
def db(v): return 20*np.log10(v+1e-9)
def rms(x): return np.sqrt((x**2).mean())
def loud(x,fs,win=0.4):
    n=int(win*fs); p=(x**2).mean(1); c=np.concatenate([[0],np.cumsum(p)])
    if len(p)<=n: return db(np.sqrt(p.mean()))
    return db(np.sqrt(max(((c[n:]-c[:-n])/n).max(),0)))
