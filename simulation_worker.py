"""Offline embedded RocketSim preview: render real engine state, not key animations."""
import json
import sys
from pathlib import Path

def main():
    import rocketsim as rs
    root=Path.home()/".local/share/rl-simulation"
    rs.init(str(root/"collision_meshes"))
    def reset():
        arena=rs.Arena(rs.GameMode.SOCCAR,seed=7)
        cfg=arena.config.mutators
        cfg.boost_used_per_second=0.0
        cfg.car_spawn_boost_amount=100.0
        arena.set_mutator_config(cfg)
        car=arena.add_car(rs.Team.BLUE)
        arena.set_car_boost(car,100.0)
        arena.step(120)
        return arena,car
    arena,car=reset()
    def emit():
        state=arena.car_state(car)
        p=state.phys.position
        v=state.phys.velocity
        rot=state.phys.rotation
        vec=lambda x:[x.x,x.y,x.z]
        print(json.dumps(dict(position=vec(p),velocity=vec(v),axes=[vec(rot.x_axis),vec(rot.y_axis),vec(rot.z_axis)],boost=state.boost)),flush=True)
    emit()
    for line in sys.stdin:
        try:
            req=json.loads(line)
            if req.get("reset"):
                arena,car=reset()
            else:
                for controls in req["ticks"]:
                    arena.set_car_controls(car,rs.CarControls(**controls))
                    arena.step(1)
            emit()
        except Exception as e:
            print(json.dumps({"error":str(e)}),flush=True)

if __name__=="__main__":
    main()
