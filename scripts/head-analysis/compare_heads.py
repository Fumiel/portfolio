"""Run with Blender in background. See docs/head-comparison.md."""
import sys
import io
from pathlib import Path
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

if not bpy.app.background:
    raise RuntimeError("Use an isolated background process")
out = Path(sys.argv[sys.argv.index("--")+1]).resolve()
root = Path(__file__).resolve().parents[2]
if out.is_relative_to(root) or not out.is_dir():
    raise ValueError("Create a separate output directory outside this repository")
sys.path[:0] = [str(out/"lib"), str(Path(__file__).parent)]
from inspect_glb import read_glb
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import fast_simplification as fs


def raw(kind):
    _, _, g, data = read_glb(root/"assets/raw"/f"head-meshy75-multiview-v01-{kind}.glb")
    p = g["meshes"][0]["primitives"][0]

    def array(index, width):
        a = g["accessors"][index]
        b = g["bufferViews"][a["bufferView"]]
        assert "byteStride" not in b
        return np.frombuffer(data, {5126:"<f4",5125:"<u4",5123:"<u2"}[a["componentType"]],
                             a["count"]*width, b.get("byteOffset",0)+a.get("byteOffset",0)).reshape(-1,width)

    v = array(p["attributes"]["POSITION"],3)[:,[0,2,1]].copy()
    v[:,1] *= -1
    f = array(p["indices"],1).reshape(-1,3)
    if kind == "high":
        return v,f
    uv = array(p["attributes"]["TEXCOORD_0"],2)
    print(kind,"UV components",components(len(v),f))
    if kind == "low":
        return v,f,uv[f]
    images = []
    for i in g["images"]:
        b = g["bufferViews"][i["bufferView"]]
        start = b["byteOffset"]
        images.append(np.asarray(Image.open(io.BytesIO(data[start:start+b["byteLength"]])).convert("RGB")))
    return v,f,uv[f],images


def components(n,f):
    return connected_components(coo_matrix((np.ones(f.size),(f.ravel(),f[:,[1,2,0]].ravel())),
                                          shape=(n,n)),directed=False,return_labels=False)


def weld(v,f):
    w,i = np.unique(v,axis=0,return_inverse=True)
    return w,i.ravel()[f]


def canonical(f):
    t = f[np.arange(len(f))[:,None],(f.argmin(1)[:,None]+np.arange(3))%3]
    return t[np.lexsort(t.T)]


def tree(v,f):
    return BVHTree.FromPolygons(v.tolist(),f.tolist(),all_triangles=True)


def check(v,f):
    e = np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    _,counts = np.unique(np.sort(e,axis=1),axis=0,return_counts=True)
    b = tree(v,f)
    hits = sum(i<j and not set(f[i]).intersection(f[j]) for i,j in b.overlap(b))
    print("V F parts badEdges intersections",len(v),len(f),components(len(v),f),sum(counts!=2),hits)
    return b


def trials():
    v,f = raw("high")
    for n in (3000,4900,8000):
        a,b = fs.simplify(v.copy(),f.astype('int32'),target_count=n,agg=5)
        check(a,b)
        np.savez(out/f"trial{n}",v=a,f=b)


if "trials" in sys.argv:
    trials()

from scipy.spatial import cKDTree


def match():
    v,f = raw("high")
    x,y = weld(cv,cf)
    d,i = cKDTree(v).query(x)
    print("nearest mean max unique oriented faces",d.mean(),d.max(),len(np.unique(i)),
          np.array_equal(canonical(f),canonical(i[y])))


def unit(x):
    return x/np.maximum(1e-20,np.linalg.norm(x,axis=-1,keepdims=True))


def weights(p,t):
    a,b,c = (t[:,k] for k in range(3))
    u,v,r = b-a,c-a,p-a
    dot = lambda a,b: (a*b).sum(1)
    n = np.cross(u,v)
    m = np.maximum(dot(n,n),1e-30)
    j,k = dot(np.cross(r,v),n)/m,dot(np.cross(u,r),n)/m
    return np.stack((1-j-k,j,k),1)


def sample(tex,uv):
    return tex[tuple(((uv[:,::-1]*tex.shape[:2]).astype(int)%tex.shape[:2]).T)]


def transfer(v,f,uv,n=1536):
    # Rasterize UV triangles, then sample closest surface in XYZ.
    buf = np.zeros((n,n,3),np.float32)
    valid = np.zeros((n,n),bool)
    for tri,t in zip(v[f],uv*n-.5):
        lo = np.maximum(0,np.ceil(t.min(0)).astype(int))
        hi = np.minimum(n,np.floor(t.max(0)).astype(int)+1)
        y,x = np.mgrid[lo[1]:hi[1],lo[0]:hi[0]]
        if not x.size:
            continue
        w = weights(np.stack([x.ravel(),y.ravel(),np.zeros(x.size)],1),
                    np.pad(t,((0,0),(0,1)))[None].astype(float))
        ok = w.min(1)>=0
        idx = y.ravel()[ok],x.ravel()[ok]
        buf[idx] = w[ok]@tri
        valid[idx] = True
    colors = np.zeros_like(buf,dtype=np.uint8)
    indices = np.where(valid)
    for start in range(0,len(indices[0]),100000):
        idx = tuple(a[start:start+100000] for a in indices)
        hits = [source.find_nearest(p) for p in buf[idx].tolist()]
        ids = np.array([h[2] for h in hits])
        w = weights(np.array([h[0][:] for h in hits],float),cv[cf[ids]].astype(float))
        colors[idx] = sample(maps[0],(cuv[ids]*w[:,:,None]).sum(1))
    dist,near = ndimage.distance_transform_edt(~valid,return_indices=True)
    colors = colors[tuple(near)]
    colors[dist>8] = 128
    return Image.fromarray(colors)


def build(name,v,f,uv=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m = bpy.data.meshes.new(name)
    m.from_pydata(v.tolist(),[],f.tolist())
    obj = bpy.data.objects.new(name,m)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if uv is None:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=.85,island_margin=.002)
        bpy.ops.object.mode_set(mode="OBJECT")
        uv = np.empty(f.size*2,'f')
        m.uv_layers.active.data.foreach_get("uv",uv)
        uv = uv.reshape(-1,3,2)
        uv[:,:,1] = 1-uv[:,:,1]
    else:
        layer = m.uv_layers.new()
        layer.data.foreach_set("uv",(uv*[1,-1]+[0,1]).astype('f').ravel())
    path = str(out/(name+".jpg"))
    transfer(v,f,uv).save(path,quality=87,subsampling=0)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tex.image.pack()
    bs = nt.nodes.get("Principled BSDF")
    bs.inputs["Roughness"].default_value = .85
    nt.links.new(tex.outputs[0],bs.inputs["Base Color"])
    m.materials.append(mat)
    bpy.ops.wm.save_as_mainfile(filepath=str(out/(name+".blend")))
    glb = str(out/(name+".glb"))
    bpy.ops.export_scene.gltf(filepath=glb,export_image_format="AUTO")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    mesh = bpy.context.object.data
    co = np.empty(len(mesh.vertices)*3,'f')
    mesh.vertices.foreach_get("co",co)
    ids = np.empty(len(mesh.loops),'i')
    mesh.loops.foreach_get("vertex_index",ids)
    u = np.empty(len(ids)*2,'f')
    mesh.uv_layers.active.data.foreach_get("uv",u)
    u = u.reshape(-1,3,2)
    u[:,:,1] = 1-u[:,:,1]
    a,b = weld(co.reshape(-1,3),ids.reshape(-1,3))
    print(name,"roundtrip",len(co)//3,len(mesh.materials),len(mesh.uv_layers),
          abs(co.reshape(-1,3)[ids]-v[f].reshape(-1,3)).max(),abs(u-uv).max())
    check(a,b)
    np.savez(out/name,v=a,f=b,uv=u)


def metrics(v,f):
    b = check(v,f)
    rng = np.random.default_rng(1)
    for x,y,other in [(cv,cf,b),(v,f,source)]:
        a,c,d = x[y].transpose(1,0,2)
        cross = np.cross(c-a,d-a)
        area = np.linalg.norm(cross,axis=1).astype(float)
        ids = rng.choice(len(y),60000,p=area/area.sum())
        p = (x[y[ids]]*rng.dirichlet([1]*3,len(ids))[:,:,None]).sum(1)
        hits = [other.find_nearest(q) for q in p.tolist()]
        err = np.array([h[3] for h in hits])
        angle = np.degrees(np.arccos(np.clip((unit(cross[ids])*np.array([h[1][:] for h in hits])).sum(1),-1,1)))
        print("mean p95 max angle50 angle95",err.mean(),np.percentile(err,95),err.max(),*np.percentile(angle,[50,95]))


if "build" in sys.argv:
    cv,cf,cuv,maps = raw("high-textured")
    match()
    source = tree(cv,cf)
    l,g,uv = raw("low")
    a,b = weld(l,g)
    metrics(a,b)
    for n in (3000,4900,8000):
        metrics(**np.load(out/f"trial{n}.npz"))
    build("A",a,b,uv)
    build("B",**np.load(out/"trial4900.npz"))

views = dict(front=0,left45=-45,right45=45,left=-90,right=90,back=180,eyes=0,mouth=0)
modes = ("base","flat","clay","wire")
refs = {}


def render(name,v,f,uv,tex):
    b = tree(v,f)
    for key,angle in views.items():
        s,c = np.sin(np.radians(angle)),np.cos(np.radians(angle))
        forward = np.array([-s,c,0])
        right = np.array([c,s,0])
        width,z = {"eyes":(.8,-.05),"mouth":(.65,-.48)}.get(key,(2.08,0))
        W,H = (960,360) if width<1 else (640,640)
        y,x = np.indices((H,W))
        origins = ((x.ravel()[:,None]+.5-W/2)*width/W*right-2*forward)
        origins[:,2] = z+(H/2-y.ravel()-.5)*width/W
        hits = [b.ray_cast(p,forward) for p in origins.tolist()]
        mask = np.array([h[2] is not None for h in hits])
        hits = [h for h in hits if h[2] is not None]
        ids = np.array([h[2] for h in hits])
        n = np.array([h[1][:] for h in hits])
        p = np.array([h[0][:] for h in hits])
        w = weights(p,v[f[ids]].astype(float))
        rgb = sample(tex,(uv[ids]*w[:,:,None]).sum(1))
        shade = (.52+.58*np.maximum(0,n@unit(-forward-.48*right+[0,0,.7])))[:,None]
        clay = shade*np.array([199,203,210])
        labels = np.full(W*H,-1)
        labels[mask] = ids
        labels = labels.reshape(H,W)
        edge = ((labels!=np.roll(labels,1,0))|(labels!=np.roll(labels,1,1))).ravel()[mask]
        for mode,colors in zip(modes,[rgb,shade*rgb,clay,np.where(edge[:,None],30,clay)]):
            pixels = np.full((W*H,3),[230,235,240],dtype=np.uint8)
            pixels[mask] = colors.clip(0,255)
            Image.fromarray(pixels.reshape(H,W,3)).save(out/f"{name}_{key}_{mode}.png")
            if mode=="base":
                if name=="Source":
                    refs[key] = mask,pixels
                else:
                    ref,orig = refs[key]
                    common = ref & mask
                    print(name,key,"IoU MAE",common.sum()/(ref|mask).sum(),
                          abs(orig[common].astype(float)-pixels[common]).mean(),flush=True)


def sheets():
    for mode in modes:
        sheet = Image.new("RGB",(1440,6*480+360),"#19263a")
        draw = ImageDraw.Draw(sheet)
        for j,name in enumerate(("Source","A","B")):
            for i,key in enumerate(views):
                im = Image.open(out/f"{name}_{key}_{mode}.png")
                h = 480 if i<6 else 180
                pos = j*480,min(i,6)*480+max(i-6,0)*180
                sheet.paste(im.resize((480,h)),pos)
                draw.text((pos[0]+8,pos[1]+6),f"{name}  /  {key}  /  {mode}",fill="#20354a",stroke_width=2,stroke_fill="#e6ebf0",font_size=16)
        sheet.save(out/f"sheet_{mode}.png")
        preview = Image.new("RGB",(1440,1320))
        preview.paste(sheet.crop((0,0,1440,960)))
        preview.paste(sheet.crop((0,2880,1440,3240)),(0,960))
        preview.resize((900,825)).save(out/f"preview_{mode}.png")


if "render" in sys.argv:
    v,f,u,images = raw("high-textured")
    render("Source",v,f,u,images[0])
    for name in ("A","B"):
        _,_,g,data = read_glb(out/(name+".glb"))
        view = g["bufferViews"][g["images"][0]["bufferView"]]
        offset = view.get("byteOffset",0)
        jpg = data[offset:offset+view["byteLength"]]
        print(name,"embedded unchanged",jpg==(out/(name+".jpg")).read_bytes())
        render(name,**np.load(out/(name+".npz")),tex=np.array(Image.open(io.BytesIO(jpg))))
    sheets()

def gaze():
    rgb = np.asarray(Image.open(out/"Source_eyes_base.png")).astype(float)
    for start,row in [(0,220),(480,187)]:
        for y in [row-5,row,row+5]:
            line = rgb[y,start:start+480]
            dark = np.where(line.max(1)<40)[0]+start
            dark = max(np.split(dark,np.where(np.diff(dark)>1)[0]+1),key=len)
            white = np.where((line.min(1)>150)&(np.ptp(line,axis=1)<35))[0]+start
            print(y,"iris, whites",dark.min(),dark.max(),white.min(),white.max(),
                  "offset",(dark.min()+dark.max()-white.min()-white.max())/2)


if "gaze" in sys.argv:
    gaze()


def beauty(name,path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 0
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (.68,.68,.68)
    bpy.ops.object.light_add(type="SUN",rotation=(.8,0,-.48))
    bpy.context.object.data.energy = 1.8
    bpy.context.object.data.use_shadow = False
    bpy.ops.object.camera_add()
    camera = scene.camera = bpy.context.object
    camera.data.type = "ORTHO"
    scene.render.resolution_percentage = 100
    from mathutils import Vector
    for key,angle in list(views.items())+[("eyesL",-45),("eyesR",45)]:
        s,c = np.sin(np.radians(angle)),np.cos(np.radians(angle))
        aim = Vector((0,-.53,-.05) if key.startswith("eyes") else
                     (0,0,-.48) if key=="mouth" else (0,0,0))
        camera.location = aim+Vector((s,-c,0))*3
        camera.rotation_euler = (aim-camera.location).to_track_quat("-Z","Y").to_euler()
        detail = key.startswith("eyes") or key=="mouth"
        camera.data.ortho_scale = (.65 if key=="mouth" else .8) if detail else 2.08
        scene.render.resolution_x,scene.render.resolution_y = (960,360) if detail else (640,640)
        scene.render.filepath = str(out/f"{name}_{key}_material.png")
        bpy.ops.render.render(write_still=True)


if "beauty" in sys.argv:
    beauty("Source",next((root/"assets/raw").glob("*-high-textured.glb")))
    for name in ("A","B"):
        beauty(name,out/f"{name}.glb")
    modes = ("material",)
    sheets()

    board = Image.new("RGB",(1920,3*240))
    for i,name in enumerate(("Source","A","B")):
        for j,key in enumerate(("eyesL","eyes","eyesR")):
            im = Image.open(out/f"{name}_{key}_material.png").resize((640,240))
            ImageDraw.Draw(im).text((8,8),name+" / "+key,fill="white",stroke_width=2,stroke_fill="black",font_size=16)
            board.paste(im,(640*j,240*i))
    board.save(out/"gaze.png")


def planes(v,f):
    a,b,c = v[f].transpose(1,0,2)
    cross = np.cross(b-a,c-a)
    n = unit(cross)
    edges = np.stack([f,f[:,[1,2,0]]],2).reshape(-1,2)
    pairs = np.argsort(np.sort(edges,axis=1)@[len(v),1]).reshape(-1,2)//3
    joined = pairs[(n[pairs[:,0]]*n[pairs[:,1]]).sum(1)>np.cos(np.radians(2))]
    count,labels = connected_components(coo_matrix((np.ones(len(joined)),joined.T),
                                                   shape=(len(f),len(f))),directed=False)
    areas = np.sort(np.bincount(labels,np.linalg.norm(cross,axis=1)))[::-1]
    print(len(f),"patches and 90% coverage",count,np.searchsorted(areas.cumsum(),areas.sum()*.9)+1)


if "planes" in sys.argv:
    for file in ("A","trial3000","trial4900","trial8000"):
        data = np.load(out/(file+".npz"))
        planes(data["v"],data["f"])
