import json,os,sys,math,cv2,numpy as np
from PIL import Image,ImageDraw
from rembg import new_session,remove
R="/home/claude/trilaunchpad-brief-explainer"; P=f"{R}/public/bf"; os.makedirs(P,exist_ok=True)
S=new_session("isnet-general-use")
def cutout(path,dst):
    if os.path.exists(dst): return
    im=Image.open(path).convert("RGB").resize((1080,1920),Image.LANCZOS); m=np.array(remove(im,session=S,only_mask=True))
    m=cv2.erode(np.clip((m.astype(int)-40)*1.3,0,255).astype(np.uint8),np.ones((3,3),np.uint8)); im.putalpha(Image.fromarray(m)); im.save(dst)
# founder expressions -> gently moving loops (48 frames, 24 fps)
for n in ("excited","intrigued","shocked","proud","amused"):
    cutout(f"me/{n}.png",f"me/{n}_cut.png")
    d=f"{P}/{n}"; os.makedirs(d,exist_ok=True)
    if len(os.listdir(d))<48:
        a=cv2.imread(f"me/{n}_cut.png",cv2.IMREAD_UNCHANGED)
        for k in range(48):
            q=k/47; amp=2.4 if n=="excited" else 1.0
            ang=math.sin(q*math.pi*2)*1.1*amp; dy=-abs(math.sin(q*math.pi*3))*9*amp; sy=1+0.006*math.sin(q*math.pi*4)*amp
            M=cv2.getRotationMatrix2D((540,1700),ang,sy); M[1,2]+=dy
            cv2.imwrite(f"{d}/{k:03d}.webp",cv2.warpAffine(a,M,(1080,1920),flags=cv2.INTER_CUBIC,borderValue=(0,0,0,0)),[cv2.IMWRITE_WEBP_QUALITY,88])
d=f"{P}/loop"; os.makedirs(d,exist_ok=True)
if len(os.listdir(d))<100:
    c=cv2.VideoCapture("me/loop.mp4"); k=0
    while True:
        o,f=c.read()
        if not o: break
        f=cv2.resize(f,(1080,1920),interpolation=cv2.INTER_CUBIC); m=np.array(remove(Image.fromarray(f[:,:,::-1]),session=S,only_mask=True))
        cv2.imwrite(f"{d}/{k:03d}.webp",np.dstack([f,cv2.erode(m,np.ones((3,3),np.uint8))]),[cv2.IMWRITE_WEBP_QUALITY,88]); k+=1
# race card frame: map + name only
W=Image.new("RGB",(1080,1920),"#008F89"); c=Image.open("card.png").convert("RGB").crop((0,150,1000,925)); w=940; h=int(775*.94); c=c.resize((w,h),Image.LANCZOS)
m=Image.new("L",(w,h),0); ImageDraw.Draw(m).rounded_rectangle((0,0,w-1,h-1),40,fill=255); W.paste(c,(70,700),m); W.save(f"{P}/card.jpg",quality=93)
print("done",{x:len(os.listdir(f"{P}/{x}")) for x in ("excited","loop")})
