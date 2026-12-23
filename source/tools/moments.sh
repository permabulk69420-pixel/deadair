#!/bin/bash
O=$1; M=$2; PX=${3:-800}; mkdir -p $O; rm -f $O/*.png; cp /home/claude/deep/tests/moments.gd /home/claude/work/deep/int/tests/; cd /home/claude/work/deep/int
timeout ${T:-500} xvfb-run -a godot --path . --xr-mode off --rendering-method gl_compatibility --rendering-driver opengl3 -s tests/moments.gd -- --sim --out=$O --m=$M --px=$PX > $O/log.txt 2>&1
grep -E 'ERROR|SCRIPT|SHADER|shot ' $O/log.txt | grep -vE 'ALSA|snd_|OPEN|status' | sort | uniq -c | head -20
python3 - $O <<'P'
import sys,math,glob,os; from PIL import Image
o=sys.argv[1]; fs=sorted(glob.glob(o+"/*.png"),key=os.path.getmtime); ims=[Image.open(f).convert("RGB") for f in fs]
if ims:
    c=1 if len(ims)<2 else 2 if len(ims)<5 else 3; s=ims[0].width; r=math.ceil(len(ims)/c); w=Image.new("RGB",(c*s,r*s))
    for i,m in enumerate(ims): w.paste(m,((i%c)*s,(i//c)*s))
    k=min(1,1700/max(w.size)); w.resize((int(w.width*k),int(w.height*k)),Image.LANCZOS).save(o+"/all.jpg",quality=90)
P
