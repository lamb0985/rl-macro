"""Source-derived timing data, expressed as Rocket League actions, not copied executable code."""
def source_presets():
    result=[]
    def add(name,source,events,repeat_from=None):
        steps=[dict(control=a,value=v,delay=d) for a,v,d in events]
        p=dict(name=name,source=source,steps=steps)
        if repeat_from is not None:p['repeat_from']=repeat_from
        result.append(p)
    for side in ('Left','Right'):
        yaw='Yaw '+side;roll='Air Roll '+side
        # Fixed direction version of the published keyboard sequence.
        add('Speed Flip '+side+' (v2 timing)','https://github.com/rootshx/speedflip/blob/main/speedflip.py',[
            ('Jump',1,60),('Jump',0,12),('Pitch Down',-32767,0),(yaw,32767,7),
            ('Jump',1,12),('Jump',0,12),('Pitch Down',0,0),(yaw,0,12),
            ('Pitch Up',32767,0),(roll,1,600),(yaw,32767,150),
            (yaw,0,0),('Pitch Up',0,100),(roll,0,0)])
    add('Horse Dash (published timing)','https://github.com/rootshx/horsedash/blob/main/horsedash.py',[
        ('Jump',1,100),('Jump',0,0),('Pitch Down',-32767,50),('Pitch Down',0,0),
        ('Air Roll Right',1,50),('Air Roll Right',0,1000),
        ('Pitch Up',32767,0),('Jump',1,64),('Pitch Up',0,0),('Jump',0,64),
        ('Pitch Down',-32767,0),('Jump',1,64),('Pitch Down',0,0),('Jump',0,74)],6)
    for direction,action,value in [('Forward','Pitch Down',-32767),('Left','Yaw Left',32767),('Right','Yaw Right',32767)]:
        add('Wavedash '+direction+' (published timing)','https://github.com/exeHers/Python_Macros-For-Rocket-League/blob/main/Main_Macros.py',[
            ('Jump',1,15),('Jump',0,93.5),(action,value,0),('Jump',1,15),('Jump',0,0),(action,0,0)])
    return result
