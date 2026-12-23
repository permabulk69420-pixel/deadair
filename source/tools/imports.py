import re,glob,os,sys
root="/home/claude/deep"
def setk(s,k,v): return re.sub(r"(?m)^"+re.escape(k)+r"=.*$",lambda m:k+"="+v,s)
for f in glob.glob(root+"/**/*.png.import",recursive=True):
    if "/.godot/" in f or "/android/" in f or "/build/" in f: continue
    s=open(f).read(); o=s; lm="lightmap" in f; nm="normal" in f
    s=setk(s,"compress/mode","0" if lm else "2"); s=setk(s,"compress/high_quality","false" if lm else "true")
    s=setk(s,"compress/normal_map","1" if nm else "2"); s=setk(s,"mipmaps/generate","true"); s=setk(s,"detect_3d/compress_to","0")
    if s!=o: open(f,"w").write(s); print("set",os.path.basename(f))
for f in glob.glob(root+"/world/*.glb.import")+glob.glob(root+"/sub/*.glb.import"):
    s=open(f).read(); o=s
    for k,v in {"nodes/use_name_suffixes":"false","nodes/use_node_type_suffixes":"false","meshes/generate_lods":"false","meshes/create_shadow_meshes":"false","meshes/light_baking":"0","meshes/ensure_tangents":"false"}.items(): s=setk(s,k,v)
    if s!=o: open(f,"w").write(s); print("set",os.path.basename(f))
