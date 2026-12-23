from PIL import Image, ImageDraw, ImageEnhance
import math
a=Image.open('/home/claude/work/deep/m9/icon.png').convert('RGB').resize((432,432),Image.LANCZOS)
c=ImageEnhance.Contrast(ImageEnhance.Brightness(a).enhance(1.3)).enhance(1.15); S=4
m=Image.new('L',(512*S,512*S),0); ImageDraw.Draw(m).ellipse([44*S,44*S,468*S,468*S],fill=255); m=m.resize((512,512),Image.LANCZOS)
o=Image.new('RGB',(512,512),(9,34,52)); p=Image.new('RGB',(512,512)); p.paste(c,(40,40)); o.paste(p,(0,0),m)
r=Image.new('RGBA',(512*S,512*S),(0,0,0,0)); d=ImageDraw.Draw(r); d.ellipse([28*S,28*S,484*S,484*S],outline=(214,138,44,255),width=22*S)
for i in range(8):
    t=math.tau*i/8+.39; x=256+217*math.cos(t); y=256+217*math.sin(t); d.ellipse([(x-6)*S,(y-6)*S,(x+6)*S,(y+6)*S],fill=(120,72,20,255))
o=o.convert('RGBA'); o.alpha_composite(r.resize((512,512),Image.LANCZOS)); o.convert('RGB').save('/home/claude/deep/icon.png')
