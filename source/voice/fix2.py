import gen as g, numpy as np, soundfile as sf, json
for i,style,text in g.LINES:
    if i in ('squeeze1','turn1','mark1') : g.run(i,style,text)
# one line with a weak word under noise: try punctuation variants (spoken text unchanged)
i,style,text=next(l for l in g.LINES if l[0]=='lights1')
for k,(src,sp,split) in enumerate([(text.replace('pull above your head','pull, above your head,'),sp,s) for sp,s in ((.94,True),(.9,True),(.86,True),(.98,False))]+
        [(text.replace('a pull above','a pull... above'),sp,True) for sp in (.94,.88)]+[(text,sp,True) for sp in (.92,.96,.82)]):
    x=g.make(i,style,src,sp,split,1.0)
    ref=g.norm(text); hy=[g.align(ref,g.norm(g.hear(x)))]+[g.align(ref,g.norm(g.hear(g.noisy(x,s)))) for s in (1,7,11)]
    errs=[h[0] for h in hy]; print('lv',k,errs,flush=True)
    if errs[0]==0 and errs[1]==0 and sum(errs)<=1:
        r=g.evaluate(x,text,style); r.update(take=f'v{k}',speed=sp,split=split,secs=len(x)/g.SR)
        sf.write(f'{g.OUT}/{i}.wav',x,g.SR,subtype='PCM_16'); json.dump(r,open('takes/lights1.json','w')); print('CHOSE',k); break
g.write_json()
