import json, re
src=open('gen.py').read()
src=src.replace("def evaluate(x,text,style):\n","""def tighten(x,style):
    x=x[int(.015*SR):len(x) if style=='broken' else len(x)-int(.035*SR)].copy(); f=int(.004*SR)
    x[:f]*=np.linspace(0,1,f)
    if style!='broken': x[-f:]*=np.linspace(1,0,f)
    return x
def pcm(x): return np.round(np.clip(x,-1,1)*32767)/32768
def evaluate(x,text,style):
""")
src=src.replace("    return x\n\ndef tighten","    return x\n\ndef tighten")
src=src.replace("        x=radio_break(x,text,seed)\n        for _ in range(2): x=limit(x*10**((TARGET-vlevel(x))/20))\n    return x\n","        x=radio_break(x,text,seed)\n        for _ in range(2): x=limit(x*10**((TARGET-vlevel(x))/20))\n    return pcm(tighten(x,style))\n")
src=src.replace("{'80':'eighty',","{'80':'eighty','50':'fifty',").replace(""".replace("'ll",' will')""",""".replace("'ll",' will').replace("'re",' are')""")
src=src.replace("burst(W_['went'].end+.03,0.22,-22)","burst(W_['went'].end+.09,0.18,-24)")
open('gen.py','w').write(src)
import gen as g, numpy as np, soundfile as sf
RETAKE={'lights1','find_arch','find_manta','air_low','dead1'}
for i,style,text in g.LINES:
    p=f'{g.OUT}/{i}.wav'
    if i not in RETAKE:
        x,_=sf.read(p); x=g.pcm(g.tighten(x,style)); sf.write(p,x,g.SR,subtype='PCM_16')
V=json.load(open('verify.json'))
others=np.array([V[i]['contour'] for i in V if i not in RETAKE])
for i,style,text in g.LINES:
    if i not in RETAKE: continue
    best=None
    for k,(sp,split) in enumerate(g.SPEEDS[style]):
        x=g.make(i,style,text,sp,split,1.0)
        r=g.evaluate(x,text,style)
        r.update(take=k,speed=sp,split=split)
        e2,b2=g.align(g.norm(text),g.norm(g.hear(g.noisy(x,7))))
        mc=max(float(np.corrcoef(r['contour'],o)[0,1]) for o in others)
        r['score']=100*(len(r['crit'])+len(g.critbad(b2)))+10*(r['ec']+r['en']+e2)+20*max(0,mc-.8)+5*max(0,1.8-r['sd'])
        print(i,k,r['ec'],r['en'],e2,round(mc,2),round(r['sd'],2),r['bad'] if r['ec']+r['en'] else '',flush=True)
        if best is None or r['score']<best[0]['score']: best=(r,x)
        if r['score']==0: break
    r,x=best; r['secs']=len(x)/g.SR
    sf.write(f'{g.OUT}/{i}.wav',x,g.SR,subtype='PCM_16'); json.dump(r,open(f'takes/{i}.json','w'))
    print('CHOSE',i,r['take'])
g.write_json()
