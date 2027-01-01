import json,os,cv2,numpy as np
from PIL import Image
P="public/bf"; I=lambda n:f"bf/{n}.jpg"
for n in ("pn-01","pn-06","a-03","a-05","b-10","b-03","c-07"):
    src=f"{P}/{'pay_' if n[0]!='p' else ''}{n}.jpg"; Image.open(src).convert("RGB").resize((1080,1920),Image.LANCZOS).save(f"{P}/{n}.jpg",quality=92)
def small(expr,s,x,top,dst,headtop=119):
    a=Image.open(f"/home/claude/bf/me/{expr}_cut.png"); b=a.resize((int(1080*s),int(1920*s)),Image.LANCZOS); W=Image.new("RGBA",(1080,1920),(0,0,0,0)); W.paste(b,(int(x-540*s),int(top-headtop*s)),b); W.save(f"{P}/{dst}")
small("intrigued",1.0,560,905,"f12.png")
if not os.path.exists(f"{P}/runner.png"):
    from rembg import new_session,remove
    im=Image.open(f"{P}/pn-01.jpg"); m=np.array(remove(im,session=new_session("isnet-general-use"),only_mask=True)); im.putalpha(Image.fromarray(m)); im.save(f"{P}/runner.png")
w=json.load(open("/home/claude/bf/words.json"))
fix={"nine":"9","21st,":"21,","Run":"Run"}
w=[[fix.get(a,a),b,c] for a,b,c in w]; w=[x for x in w if x[0]!=".mx."]
for x in w:
    if x[0]=="triathlon": x[0]="triathlon.mx"; x[2]=30.8
T=32.74; st=[0,4.64,6.42,8.96,12.28,14.36,16.0,18.2,19.84,21.9,26.8,28.54]
F=lambda d,n=48,top=119,chin=800:dict(dir=f"bf/{d}",n=n,synced=False,top=top,chin=chin)
S=[
 dict(type="talk",img=I("card"),title="Your first triathlon",titleAt=-.6,plate="starts in a pool",plateAt=-.3,hook=True,pipFrom=2.3,pipY=960,presenter=F("excited",48,85,800)),
 dict(type="map",img=I("card"),place="The Colony",country="Texas, USA",titleAt=4.72,plateAt=5.4,lon=-96.8864,lat=33.0890,countryId="840"),
 dict(type="photo",img=I("pn-01"),cut="bf/runner.png",band="top",title="Mar 21",titleAt=6.42,plate="2027",plateAt=7.74,ty=330,tx=452),
 dict(type="number",img=I("b-03"),cut="bf/f12.png",band="top",value=12,unit="weeks to prepare",titleAt=10.38,plateAt=10.7),
 dict(type="strike",img=I("a-03"),band="top",title="Open water",titleAt=12.35,plate="It's a pool",plateAt=13.3),
 dict(type="number",img=I("pn-06"),band="top",value=300,unit="meter swim",titleAt=14.66,plateAt=15.1),
 dict(type="route",img=I("b-10"),value=9,unit="miles",titleAt=16.28,plate="2 loops",plateAt=17.3,steps=["Swim 300 m"]),
 dict(type="number",img=I("a-05"),band="top",text="5K",value=5,titleAt=18.75,plate="run to finish",plateAt=19.05),
 dict(type="talk",img=I("pn-06"),title="The swim",titleAt=19.9,plate="may feel biggest",plateAt=20.6,presenter=F("shocked",48,100,800)),
 dict(type="list",img=I("pn-06"),titleAt=22,plateAt=22,items=[dict(text="Check start order",at=22.1),dict(text="Relaxed lengths",at=23.6),dict(text="Rest if needed",at=25.18)],presenter=F("loop",121,119,740)),
 dict(type="split",img=I("b-10"),titleAt=26.9,plateAt=27,top=6,bottom=12,topTitle="Course",topPlate="300 m · 9 mi · 5K",topAt=26.95,topPlateAt=27.2,bottomTitle="Costs",bottomPlate="$100 to $1,250",bottomAt=27.5,bottomPlateAt=27.75,topY=500,bottomY=560),
 dict(type="close",img=I("card"),title="Full race brief",titleAt=29.72,plateAt=30,pipTo=29.6,pipY=960,presenter=F("proud",48,117,730)),
]
for i,s in enumerate(S):
    s["s"]=st[i]; s["e"]=st[i+1] if i+1<len(st) else T; s["words"]=[x for x in w if s["s"]-.01<=x[1]<s["e"]-.01]
S[0]["room"]=S[11]["room"]=I("pn-06")
S[10]["bottom"]=3  # placeholder index replaced below
S[10]["botImg"]=I("c-07"); S[10]["topImg"]=I("b-10")
json.dump(dict(total=T,scenes=S,vo="bf/vo.mp3",bed="bf/bed.wav"),open("bf-props.json","w"),ensure_ascii=False)
json.dump(dict(scene=dict(S[0],title=" ",plate="",words=[],pipFrom=None,hook=False),line1="Your first triathlon",line2="starts in a pool",band="top"),open("bf-cover.json","w"))
b=sorted({round(v,2) for s in S for k,v in s.items() if k.endswith("At") and isinstance(v,(int,float)) and v>0.3}|{x["at"] for s in S for x in s.get("items",[])}|{2.3})
open("bf-beats.txt","w").write("\n".join(map(str,b))); open("bf.env","w").write(f'F={round(T*30)}\nC="{",".join(str(round((x-.1)*30)) for x in st[1:])}"\n')
