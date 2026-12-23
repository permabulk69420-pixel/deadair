import numpy as np,soundfile as sf,glob
for db in (-32,-36,-40):
    L={};T={}
    for p in glob.glob('/home/claude/deep/voice/*.wav'):
        x,sr=sf.read(p); h=120
        e=np.array([np.sqrt(np.mean(x[k:k+h]**2)) for k in range(0,len(x),h)])
        on=np.where(e>e.max()*10**(db/20))[0]; n=p.split('/')[-1][:-4]
        L[n]=int(on[0]*5); T[n]=round((len(x)/sr-(on[-1]+1)*.005)*1000)
    print(db,'lead',max(L.values()),sum(v>40 for v in L.values()),'tail',max(T.values()),sum(v>150 for v in T.values()))
