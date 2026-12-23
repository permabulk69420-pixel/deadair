#!/bin/bash
# look.sh out px spot...
O=$1; PX=$2; shift 2; A=""; N=(); for p in "$@"; do A="$A --at=$p"; N+=("${p%%:*}"); done
rm -rf $O; mkdir -p $O; cd /home/claude/work/deep/int
timeout ${T:-280} xvfb-run -a godot --path . --xr-mode off --rendering-method gl_compatibility --rendering-driver opengl3 -s tests/stills.gd -- --sim --out=$O --px=$PX $A > $O/log.txt 2>&1
grep -E '^shot|SCRIPT|SHADER|ERROR|error' $O/log.txt | grep -vE 'ALSA|snd_|OPEN|status' | sort | uniq -c | sort -rn | head -${H:-16}
python3 - $O ${N[@]} <<'P'
import sys,math,os; from PIL import Image
o=sys.argv[1]; ims=[Image.open(f"{o}/{n}.png").convert("RGB") for n in sys.argv[2:] if os.path.exists(f"{o}/{n}.png")]
if ims:
    c=2 if len(ims)>1 else 1; s=ims[0].width; r=math.ceil(len(ims)/c); w=Image.new("RGB",(c*s,r*s))
    for i,m in enumerate(ims): w.paste(m,((i%c)*s,(i//c)*s))
    k=min(1,1700/max(w.size)); w.resize((int(w.width*k),int(w.height*k)),Image.LANCZOS).save(o+"/all.jpg",quality=90)
P
