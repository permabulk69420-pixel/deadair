from gen import *
R={};
for i,style,text in LINES:
    x,sr=sf.read(f'{OUT}/{i}.wav'); inf=sf.info(f'{OUT}/{i}.wav')
    assert (sr,inf.channels,inf.subtype)==(24000,1,'PCM_16')
    r=evaluate(x,text,style)
    h=int(.005*SR); e=np.array([np.sqrt(np.mean(x[k:k+h]**2)) for k in range(0,len(x),h)])
    on=np.where(e>e.max()*10**(-32/20))[0]
    r.update(style=style,secs=len(x)/SR,peak=float(np.abs(x).max()),lead=int(on[0]*5),tail=round((len(x)/SR-(on[-1]+1)*.005)*1000),
             lk=float(vlevel(x)),lp=float(vlevel(x,False)))
    R[i]=r
json.dump(R,open(W+'/verify.json','w'))
S=[r for r in R.values() if r['style']!='broken']
for k in ('ec','en'): print(k,sum(r[k] for r in S),sum(r['n'] for r in S),100*sum(r[k] for r in S)/sum(r['n'] for r in S))
for k in ('lk','lp','peak','lead','tail','sd','med'):
    v=[r[k] for r in R.values()]; print(k,min(v),np.median(v),max(v))
print('total',sum(r['secs'] for r in R.values()))
for i,r in R.items():
    if r['ec'] or r['en'] or r['crit'] or r['lead']>40 or r['tail']>150: print(i,r['bad'],r['crit'],r['lead'],r['tail'],r['clean'] if r['style']=='broken' else '')
    print(i,round(r['lk'],1),round(r['lp'],1),round(r['sd'],2),end='; ')
ids=list(R); C=np.array([R[i]['contour'] for i in ids]); cc=np.corrcoef(C); np.fill_diagonal(cc,0)
print('\nmax contour corr',cc.max(),'pairs>0.7',[(ids[a],ids[b],round(float(cc[a,b]),2)) for a in range(len(ids)) for b in range(a+1,len(ids)) if cc[a,b]>0.7],'mean',cc.sum()/(len(ids)*(len(ids)-1)))
