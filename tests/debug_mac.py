import sys, time, tempfile
from pathlib import Path
sys.path[:0]=["cosmo","tests"]
import forms, constants as C, pc_ui, approval, quick_tools as q
from on_mac import ax, desktop as d, controls
def state():
   out=[]
   for p in dict.fromkeys(o for _,o in d.stack(False)):
      a=ax.as_app(p); w=ax.fact(a,"AXFocusedWindow"); r=d.running(p)
      out.append((p, r and r.localizedName(), ax.fact(a,"AXFrontmost"), ax.number_of(w) if w else None))
   return out
def find(t): return next((w for w,n in q.windows().items() if n.startswith(t)),None)
def up(t):
   e=time.time()+10
   while not find(t) and time.time()<e: time.sleep(.1)
   return find(t)
f=forms.form("F1"); w=up("F1"); print("F1",w,q.focus(w)); print(state())
r=controls.Reader(); r.read(w,False); b={c.name:c for c in r.controls}
t=time.time(); b["Save"].press()
for i in range(12): print(f"{time.time()-t:.2f}",d.front(),state()); time.sleep(.05)
title=b["Title"]
for text in ("new title","newer"):
   title.focus(); time.sleep(.3); print("box",repr(controls.Box().text)); title.select_all(); d.type_text(text)
   for i in range(6): print("  ",repr(controls.Box().text), ax.fact(title.thing,"AXSelectedText")); time.sleep(.1)
   time.sleep(.5)
f.kill()
t=Path(tempfile.mkdtemp())
ps=[forms.chat(n,k,t/n) for n,k in (("CA","lines"),("CB","line"),("CS","secret"))]
for n in ("CA","CB","CS"): up(n)
for n in ("CA","CB","CS","CA"):
   w=find(n); print(n,w,q.focus(w),d.front(),state()); time.sleep(.3); x=controls.Box(); print("   ",x.kind,x.label,x.password,repr(x.text),d.program_in_front())
   fe=ax.fact(ax.as_app(d.process_of(w)),"AXFocusedUIElement"); print("   ",fe and controls.read(fe))
[p.kill() for p in ps]
