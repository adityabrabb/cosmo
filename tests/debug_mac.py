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
real=d.front
def front():
   x=real()
   if x!=w: print("   front was",x,state())
   return x
import pc_send; pc_ui.front=pc_send.front=d.front=front; C.TERMINALS=set()
for i in range(4): print("click",i,pc_ui.click("Save")[:90])
d.front=pc_ui.front=pc_send.front=real
r=controls.Reader(); r.read(w,False); b={c.name:c for c in r.controls}
title=b["Title"]
for text in ("new title","newer"):
   title.focus(); time.sleep(.3); print("box",repr(controls.Box().text)); title.select_all(); d.type_text(text)
   for i in range(6): print("  ",repr(controls.Box().text), ax.fact(title.thing,"AXSelectedText")); time.sleep(.1)
   time.sleep(.5)
f.kill()
t=Path(tempfile.mkdtemp())
ps=[forms.chat(n,k,t/n) for n,k in (("CA","lines"),("CB","line"),("CS","secret"))]
for n in ("CA","CB","CS"): up(n)
import ctypes
from AppKit import NSRunningApplication, NSWorkspace
def M1(w): d.running(d.process_of(w)).activateWithOptions_(2)
def M2(w): ax.put(ax.as_app(d.process_of(w)),"AXFrontmost",True)
def M3(w): d.running(d.process_of(w)).activateWithOptions_(3)
hi=ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
def M4(w):
   psn=(ctypes.c_uint32*2)(); print("   gp",hi.GetProcessForPID(d.process_of(w),psn)); print("   sf",hi.SetFrontProcessWithOptions(psn,1))
def M5(w): d.to_front(w)
for m in (M1,M2,M3,M4,M5):
   for n in ("CA","CB"):
      w=find(n); m(w); time.sleep(.6); print(m.__name__,n,w,d.front(),[x[1:] for x in state()])
[p.kill() for p in ps]
