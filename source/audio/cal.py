import sys,re,glob,numpy as np
sys.path.insert(0,'/home/claude/work/deep/audio')
from lib import *
T=dict(PING=-17,PING_ECHO=-22,CLAW_GRAB=-21,CLAW_DROP=-19,BUMP=-17,SCRAPE=-23,HULL_GROAN=-23,GLASS_TICK=-30,LIGHT_SWITCH=-28,
 POWER_DOWN=-21,POWER_UP=-21,WHALE=-21,DOLPHIN_CLICKS=-24,FISH_BURST=-25,BUBBLES=-25,STEEL_GROAN=-21,MACHINE_CALL=-16,SEEKER_CALL=-17,
 CHIME=-20,RADIO_CLICK=-28,KNOB=-29,GRAB=-28,CLOTH=-34)
L=dict(THRUSTER=-29,WATER_RUSH=-34,CABIN_HUM=-43,AIR=-40,SONAR_IDLE=-45,ARM_SERVO=-28,RADIO_LINE=-35,MACHINE=-28,SEEKER=-26,KELP=-31)
names=list(T); lnames=list(L)
d=sys.argv[1]; res={}
print(f"{'sound':16s} {'spkA':>7s} {'target':>7s} {'peak':>6s} {'rawRMS':>7s}")
for pre,tab in (('e_',T),('l_',L)):
    for n,t in tab.items():
        x,fs=load(f"{d}/{pre}{n}.wav"); y=spk(x,fs)
        if pre=='e_': m=loud(y,fs); raw=loud(x,fs)
        else: m=db(rms(y[4*fs:])); raw=db(rms(x[4*fs:]))
        res[pre+n]=(m,t)
        print(f"{n:16s} {m:7.1f} {t:7.0f} {db(abs(x).max()):6.1f} {raw:7.1f}")
for f in sorted(glob.glob(f"{d}/a_*.wav"))+sorted(glob.glob(f"{d}/m_*.wav")):
    x,fs=load(f); y=spk(x,fs)
    print(f"{f.split('/')[-1]:18s} spkA {db(rms(y[5*fs:])):6.1f}  loudest400 {loud(y,fs):6.1f}  peak {db(abs(x).max()):6.1f}  raw {db(rms(x[5*fs:])):6.1f}")
if len(sys.argv)>2:
    p='/home/claude/deep/native/abyss/core/mix.h'; s=open(p).read()
    def fix(s,arr,pre,order):
        a=s.index(arr); a=s.index('{',a)+1; b=s.index('};',a)
        lines=s[a:b].split('\n'); out=[]; i=0
        for ln in lines:
            mm=re.match(r'(\s*)(-?[\d.]+)f,(\s*//.*)',ln)
            if mm:
                m,t=res[pre+order[i]]; v=float(mm[2])+(t-m); out.append(f"{mm[1]}{v:.1f}f,{mm[3]}"); i+=1
            else: out.append(ln)
        assert i==len(order)
        return s[:a]+'\n'.join(out)+s[b:]
    s=fix(s,'LOOP_DB[10]','l_',lnames); s=fix(s,'EVENT_DB[23]','e_',names)
    open(p,'w').write(s); print("mix.h updated")
