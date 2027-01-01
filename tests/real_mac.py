import sys, time, traceback, threading, tempfile, subprocess
from pathlib import Path
sys.path[:0]=["cosmo","tests"]
import constants as C, approval, quick_tools as q, pc_ui, pc_send, pc_system, pc_files
from on_mac import desktop as d, controls, system
for n in ("QUESTION","ANSWER","REQUEST","HEARD","MARK"): setattr(approval,n,Path(tempfile.mkdtemp())/"n.json")
asked=[]
def user():
   while True:
      x=approval.read(approval.QUESTION)
      if x and x not in asked: asked.append(x); approval.write(approval.ANSWER,{"id":x["id"],"yes":True})
      time.sleep(.05)
threading.Thread(target=user,daemon=True).start()
q.apps=q.Apps()
def t(name,f,*a,**k):
   b=time.time()
   try: r=f(*a,**k)
   except Exception as e: r=f"-- {type(e).__name__}: {e}"
   print(f"[{name}] {time.time()-b:.2f}s "+str(r)[:1500].replace("\n","\n      "),flush=True)
t("open textedit",q.open_app,"textedit"); time.sleep(3); t("read",pc_ui.read_window)
t("new doc",pc_ui.click,"New Document"); time.sleep(1); t("list",q.list_windows)
t("draft",pc_send.write_draft,"Hello there, नमस्ते 👋 how are you?"); t("box",lambda:(controls.Box().kind,controls.Box().label,controls.Box().text))
for how in ("left","right","maximize","restore","minimize"): t(how,q.arrange_window,"textedit",how); time.sleep(1)
t("list",q.list_windows); t("switch",q.switch_window,"textedit")
t("web",q.open_web,"https://example.com"); time.sleep(3); t("front",d.program_in_front); t("read",pc_ui.read_window); t("link",pc_ui.click,"Learn more"); 
t("chrome",q.open_web,"https://www.wikipedia.org","chrome"); time.sleep(6); t("list",q.list_windows); t("read",pc_ui.read_window); t("search",pc_ui.type_into,"Search Wikipedia","lighthouse",True); time.sleep(4); t("list",q.list_windows); t("tabs",controls.tab_names,d.front())
t("find in chrome",pc_ui.point_at,"Log in")
t("finder",q.open_app,"finder"); t("item",pc_files.open_item,"Downloads"); time.sleep(2); t("list",q.list_windows); t("read",pc_ui.read_window)
for p in C.SETTINGS_PAGES: t("settings "+p,pc_system.open_settings,p); time.sleep(3); print("      ",d.title_of(d.front()))
t("read",pc_ui.read_window)
t("vol",q.media,"volume_up"); print(system.volume_level()) if True else 0
t("mute",q.media,"mute"); t("mute",q.media,"mute"); t("unmute",q.media,"unmute"); t("next",q.media,"next")
t("bright",pc_system.set_brightness,50); t("status",pc_system.pc_status)
(Path.home()/"Documents"/"zap.txt").write_text("x"); t("trash",pc_files.recycle_item,"Documents/zap.txt")
t("terminal",q.open_app,"terminal"); time.sleep(3); t("front",d.program_in_front); t("draft in shell",pc_send.write_draft,"rm stuff"); x=controls.Box(); print("  ",x.kind,x.name,repr((x.text or "")[-200:]))
t("force",q.force_quit,"calendar") ; t("fq textedit",q.force_quit,"textedit"); t("list",q.list_windows)
t("plan restart",system.shut_down,True,300); print(subprocess.run(["pgrep","-fl","power.py"],capture_output=True,text=True).stdout); t("cancel",system.cancel_shut_down); print("left:",subprocess.run(["pgrep","-fl","power.py"],capture_output=True,text=True).stdout)
print("asked",[a.get("text") or a for a in asked])
