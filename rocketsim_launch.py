"""Independent RocketSim runtime. Import saved RL Macro bindings every launch."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE if HERE.name == 'rl-simulation' else Path(os.environ.get('RL_MACRO_HOME') or HERE)/'rl-simulation'
HOME = Path.home()
ACTIONS = {
    "Accelerate":"ThrottleForward", "Brake / Reverse":"ThrottleBack",
    "Steer Left":"SteerLeft", "Steer Right":"SteerRight",
    "Pitch Down":"PitchForward", "Pitch Up":"PitchBack",
    "Yaw Left":"YawLeft", "Yaw Right":"YawRight", "Air Roll Left":"RollLeft",
    "Air Roll Right":"RollRight", "Jump":"Jump", "Boost":"Boost",
    "Powerslide":"Handbrake", "Air Roll":"AirRoll", "Ball Camera":"BallCam",
}
KB = dict(zip(ACTIONS, ["key:w","key:s","key:a","key:d","key:w","key:s","key:a","key:d","key:q","key:e","mouse:right","mouse:left","key:shift","key:shift","key:space"]))
PAD = dict(zip(ACTIONS, ["R2","L2","LX-","LX+","LY-","LY+","LX-","LX+","L1","R1","A","B","X","X","Y"]))
BUTTONS = dict(zip("A B X Y L1 R1 L2 R2 LS RS L3 R3 BACK START UP DOWN LEFT RIGHT".split(),
                   "South East West North LeftTrigger RightTrigger LeftTrigger2 RightTrigger2 LeftThumb RightThumb LeftThumb RightThumb Select Start DPadUp DPadDown DPadLeft DPadRight".split()))
AXES = {"LX":"LeftStickX","LY":"LeftStickY","RX":"RightStickX","RY":"RightStickY"}

def src(kind,value=None):
    return {"type":kind} if value is None else {"type":kind,"value":value}

def convert(binding,action):
    binding=(binding or "").strip()
    if not binding:
        return src("Unbound")
    if binding.startswith("key:"):
        key=binding[4:].lower()
        names={"esc":"Escape","escape":"Escape","ctrl":"Ctrl","control":"Ctrl","return":"Enter","up":"ArrowUp","down":"ArrowDown","left":"ArrowLeft","right":"ArrowRight","pageup":"PageUp","pagedown":"PageDown","backspace":"Backspace","leftshift":"ShiftLeft","rightshift":"ShiftRight"}
        return src("Key",names.get(key,"Num"+key if len(key)==1 and key.isdigit() else key.capitalize()))
    if binding.startswith("mouse:"):
        return src("Mouse",{"left":"Primary","right":"Secondary","middle":"Middle","x1":"Extra1","x2":"Extra2"}[binding[6:]])
    if binding in BUTTONS:
        return src("PadButton",BUTTONS[binding])
    if binding in AXES:
        binding += "-" if action in ("Steer Left","Yaw Left","Pitch Down") else "+"
    if binding[:-1] in AXES and binding[-1:] in ("+","-"):
        sign=1 if binding[-1]=="+" else -1
        # RL Macro uses the same signed stick convention as the viewer.
        # Preserve explicit directions; never reverse Y independently.
        return src("PadAxis",{"axis":AXES[binding[:-1]],"sign":sign})
    raise ValueError("Unsupported binding: "+binding)

def defaults():
    result={}
    keys={"KickoffReset":"Backspace","Dribble":"F2","Launch":"F4","Director":"Num9","AutoCam":"Num0","FreeCam":"F","NextCam":"C","MenuToggle":"Escape","MenuAccept":"Enter","MenuBack":"Backspace","MenuUp":"ArrowUp","MenuDown":"ArrowDown","MenuLeft":"ArrowLeft","MenuRight":"ArrowRight","FreeFast":"Ctrl","FreeReset":"R","FreeForward":"W","FreeBack":"S","FreeLeft":"A","FreeRight":"D","FreeUp":"Space","FreeDown":"Shift","ToggleDebug":"F3"}
    keys.update({f"Follow{i}":f"Num{i}" for i in range(1,9)})
    for a,k in keys.items():
        result[a]=[src("Key",k),src("Unbound")]
    for a,b in {"MenuToggle":"Start","MenuAccept":"South","MenuBack":"East","MenuUp":"DPadUp","MenuDown":"DPadDown","MenuLeft":"DPadLeft","MenuRight":"DPadRight","FreeUp":"RightTrigger2","FreeDown":"LeftTrigger2","FreeFast":"LeftThumb","FreeReset":"RightThumb"}.items():
        result[a][1]=src("PadButton",b)
    for a,axis,sign in [("LookLeft","X",-1),("LookRight","X",1),("LookUp","Y",-1),("LookDown","Y",1)]:
        result[a]=[src("MouseAxis",{"axis":axis,"sign":sign}),src("Unbound")]
    for a,axis,sign in [("LookLeft","RightStickX",-1),("LookRight","RightStickX",1),("LookUp","RightStickY",1),("LookDown","RightStickY",-1),("SwivelLeft","RightStickX",-1),("SwivelRight","RightStickX",1),("SwivelUp","RightStickY",1),("SwivelDown","RightStickY",-1),("FreeLeft","LeftStickX",-1),("FreeRight","LeftStickX",1),("FreeForward","LeftStickY",1),("FreeBack","LeftStickY",-1)]:
        result.setdefault(a,[src("Unbound"),src("Unbound")])[1]=src("PadAxis",{"axis":axis,"sign":sign})
    for a,s in [("FreeDollyForward",1),("FreeDollyBack",-1)]:
        result[a]=[src("Wheel",{"axis":"Y","sign":s}),src("Unbound")]
    return result

def toml(v):
    if isinstance(v,dict):
        return "{ "+", ".join(f"{json.dumps(k)} = {toml(x)}" for k,x in v.items())+" }"
    if isinstance(v,list):
        return "["+", ".join(map(toml,v))+"]"
    return json.dumps(v)

def write_settings(config,data):
    lines=[]
    def table(obj,path=()):
        if path:
            lines.append("["+".".join(json.dumps(k) for k in path)+"]")
        for k,v in obj.items():
            if not isinstance(v,dict):
                lines.append(f"{json.dumps(k)} = {toml(v)}")
        for k,v in obj.items():
            if isinstance(v,dict):
                table(v,(*path,k))
    table(data)
    output="\n".join(lines)+"\n"
    if tomllib.loads(output)!=data:
        raise ValueError("Settings round-trip failed")
    config.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=config.parent,delete=False) as f:
        f.write(output)
    os.replace(f.name,config)

def sync():
    source=Path(os.environ.get("RL_MACRO_HOME") or ROOT.parent)/"dashboard.json"
    data=json.loads(source.read_text()) if source.exists() else {}
    config=ROOT/"rocketsim-vis/settings.toml"
    existing=tomllib.loads(config.read_text()) if config.exists() else {}
    updated=dict(existing.get("action_bindings",{}).get("bindings",defaults()))
    for action,target in ACTIONS.items():
        updated[target]=[convert(data.get("keyboard",{}).get(action,KB[action]),action),convert(data.get("controller",{}).get(action,PAD[action]),action)]
    startup={"fps_limit_hz":120,"vsync":False,"spectate_only":False,"start_camera":"follow0"}
    if existing.get("action_bindings",{}).get("bindings")==updated and all(existing.get(k)==v for k,v in startup.items()):
        print("RL Macro bindings and 120 FPS driving settings already synchronized")
        return
    existing.setdefault("action_bindings",{})["bindings"]=updated
    existing.update(startup)
    if config.exists() and not config.with_suffix(".toml.bak").exists():
        shutil.copy2(config,config.with_suffix(".toml.bak"))
    write_settings(config,existing)
    print("RL Macro bindings synchronized:",source)

def macro_controls(active):
    diff=lambda p,n:float(p in active)-float(n in active)
    steer=diff("Steer Right","Steer Left")
    yaw=diff("Yaw Right","Yaw Left") if ("Yaw Right" in active or "Yaw Left" in active) else steer
    roll=diff("Air Roll Right","Air Roll Left")
    if "Air Roll" in active:
        roll+=steer
        yaw=0.0
    return dict(throttle=diff("Accelerate","Brake / Reverse"),steer=steer,
                pitch=diff("Pitch Down","Pitch Up"),yaw=yaw,roll=max(-1.0,min(1.0,roll)),
                jump="Jump" in active,boost="Boost" in active,handbrake="Powerslide" in active)

class TurboEngine:
    """Simulator-only overrides, clocked by the physics tick, never OS input."""
    def __init__(self,root):
        self.root=root
        self.tick=0
        self.phases={}
        self.snapshot={}
        self.last_status=-120
    def poll(self):
        path=self.root/"turbo-input.json"
        try:
            data=json.loads(path.read_text())
            if not 0<=time.monotonic()-float(data["stamp"])<0.5:
                data={}
        except (OSError,ValueError,TypeError,KeyError):
            data={}
        self.snapshot=data
    def apply(self,rs,base):
        wanted=self.snapshot.get("actions",{})
        overrides={}
        for action,phase in list(self.phases.items()):
            if action not in wanted:self.phases.pop(action)
        for action,delay in wanted.items():
            if action not in ACTIONS or action=="Ball Camera":continue
            try:
                delay=float(delay)
                if not 1<=delay<=60000:continue
            except (TypeError,ValueError):continue
            phase=self.phases.get(action)
            if phase is None or phase["delay"]!=delay:
                phase=dict(start=self.tick,delay=delay,pressed=True,edges=0,last=self.tick,actual_ms=None,cycles=0)
                self.phases[action]=phase
            # At most one transition per tick. No pulses shorter than a physics tick.
            interval=max(1,round(delay*120/1000))
            if self.tick-phase["last"]>=interval:
                phase["actual_ms"]=(self.tick-phase["last"])*1000/120
                phase["last"]=self.tick
                phase["pressed"]=not phase["pressed"]
                phase["edges"]+=1
                phase["cycles"]=phase["edges"]//2
            overrides[action]=phase["pressed"]
        fields={k:getattr(base,k) for k in ("throttle","steer","pitch","yaw","roll","jump","boost","handbrake")}
        for field,action in (("jump","Jump"),("boost","Boost"),("handbrake","Powerslide")):
            if action in overrides:fields[field]=overrides[action]
        for field,pos,neg in (("throttle","Accelerate","Brake / Reverse"),("steer","Steer Right","Steer Left"),("pitch","Pitch Down","Pitch Up"),("yaw","Yaw Right","Yaw Left"),("roll","Air Roll Right","Air Roll Left")):
            if pos in overrides or neg in overrides:
                original=fields[field]
                p=float(overrides[pos]) if pos in overrides else max(0.0,original)
                n=float(overrides[neg]) if neg in overrides else max(0.0,-original)
                fields[field]=p-n
        if "Air Roll" in overrides:
            fields["roll"]=fields["steer"] if overrides["Air Roll"] else 0.0
            if overrides["Air Roll"]:fields["yaw"]=0.0
        self.tick+=1
        if self.tick-self.last_status>=6:
            self.last_status=self.tick
            status=dict(stamp=time.monotonic(),phases=self.phases,raw=self.snapshot.get("raw",[]),test=self.snapshot.get("test"))
            tmp=self.root/"turbo-status.tmp"
            tmp.write_text(json.dumps(status));os.replace(tmp,self.root/"turbo-status.json")
        return rs.CarControls(**fields) if overrides else base

class MacroReplay:
    def __init__(self):
        self.request=ROOT/"macro-test.json"
        self.status=ROOT/"macro-test-status.json"
        self.job=None
        self.tick=0
        self.cursor=0
        self.active=set()

    def report(self, job_id, state, message):
        tmp=self.status.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(id=job_id,state=state,message=message)))
        os.replace(tmp,self.status)

    def poll(self):
        # Atomic rename by the producer; claim the exact request before reading.
        # A newer request, if any, remains pending for the next tick.
        claimed=self.request.with_suffix(".claimed")
        try:
            os.replace(self.request,claimed)
        except FileNotFoundError:
            return
        try:
            req=json.loads(claimed.read_text())
        finally:
            claimed.unlink(missing_ok=True)
        if req.get("stop"):
            self.job=None
            self.active.clear()
            self.report(req["id"],"stopped","Macro test stopped")
            return
        self.job=req
        self.tick=0
        self.cursor=0
        self.active.clear()
        self.report(req["id"],"running","Running macro in RocketSim")

    def controls(self,rs):
        if self.job is None:
            return None
        elapsed=self.tick*1000/120
        edges=self.job["edges"]
        while self.cursor<len(edges) and edges[self.cursor][0]<=elapsed+1e-7:
            _,action,pressed=edges[self.cursor]
            self.cursor+=1
            if pressed:self.active.add(action)
            else:self.active.discard(action)
        if elapsed>=self.job["duration"]:
            job_id=self.job["id"]
            self.job=None
            self.active.clear()
            self.report(job_id,"finished","Macro test complete")
            return rs.CarControls()
        self.tick+=1
        return rs.CarControls(**macro_controls(self.active))

def main():
    import fcntl
    import rocketsim as rs
    from rocketsim import vis
    with (ROOT/".session.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("RocketSim already running; close and reopen to reload bindings.")
            return
        sync()
        rs.init(str(ROOT/"collision_meshes"))
        arena=rs.Arena(rs.GameMode.SOCCAR,seed=7)
        from dataclasses import replace
        mutators=replace(arena.config.mutators,boost_used_per_second=0.0,car_spawn_boost_amount=100.0)
        arena.set_mutator_config(mutators)
        car=arena.add_car(rs.Team.BLUE)
        arena.set_car_boost(car,100.0)
        arena.step(120)
        env=dict(os.environ,XDG_CONFIG_HOME=str(ROOT),XDG_CACHE_HOME=str(ROOT/"cache"),XDG_DATA_HOME=str(ROOT/"data"),XDG_STATE_HOME=str(ROOT/"state"),TMPDIR=str(ROOT/"tmp"),__GL_SHADER_DISK_CACHE_PATH=str(ROOT/"cache/nvidia"))
        viewer=subprocess.Popen([str(ROOT/"viewer-0.4.2/bin/rocketsim-viewer"),"39201","follow0","--no-menu"],cwd=ROOT,env=env)
        try:
            time.sleep(2)
            if viewer.poll() is not None:
                raise RuntimeError("Viewer exited during startup")
            with vis.connect(arena) as session:
                replay=MacroReplay()
                turbo=TurboEngine(ROOT)
                pacer=vis.TickPacer()
                while viewer.poll() is None:
                    msg=session.latest_controls()
                    replay.poll()
                    turbo.poll()
                    ticks=pacer.wait()
                    for _ in range(ticks):
                        base=msg.controls if msg is not None and msg.car_index==0 else rs.CarControls()
                        if replay.job is not None:
                            base=replay.controls(rs) or rs.CarControls()
                        arena.set_car_controls(car,turbo.apply(rs,base))
                        arena.advance(1)
        finally:
            if viewer.poll() is None:
                viewer.terminate()
                try:
                    viewer.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    viewer.kill()
                    viewer.wait()

if __name__=="__main__":
    main()
