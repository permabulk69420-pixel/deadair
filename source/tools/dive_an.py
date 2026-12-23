import numpy as np, scipy.signal as ss, json, sys
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sr=44100; x=np.load('dive.npy'); m=x.mean(1)
hp=ss.butter(4,250,'high',fs=sr,output='sos'); q=ss.sosfilt(hp,m)
def lev(a): return 10*np.log10(np.mean(a**2)+1e-12)
W=sr*5
print("Quest-speaker level per 5s:"); print(' '.join('%d:%.0f'%(i*5,lev(q[i*W:(i+1)*W])) for i in range(len(q)//W)))
f,t,S=ss.spectrogram(m,sr,nperseg=4096,noverlap=2048); S=10*np.log10(S+1e-12)
fig,ax=plt.subplots(3,1,figsize=(22,15))
n=S.shape[1]//3
for k in range(3):
    ax[k].pcolormesh(t[k*n:(k+1)*n:2],f[1:380],S[1:380,k*n:(k+1)*n:2],vmin=-110,vmax=-45,cmap='magma',shading='auto'); ax[k].set_yscale('log'); ax[k].set_ylim(40,4000)
plt.tight_layout(); plt.savefig('dive_spec.png',dpi=60)
