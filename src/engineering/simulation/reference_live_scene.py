"""Deterministic projected 3D scene for a completed host-fixture frame."""
# SPDX-License-Identifier: Apache-2.0
from xml.sax.saxutils import escape
from .reference_twin import POSITIONS


def project_scene(frame):
    if type(frame) is not dict or set(frame.get("outputs", {})) != set(POSITIONS):
        raise ValueError("unexpected scene frame inventory")
    observer = frame["outputs"]["observer"]
    if any(type(observer.get(k)) is not int or observer[k] not in (0, 1) for k in ("lamp", "brake_lamp")):
        raise ValueError("invalid fixture lamp state")
    # Fixed orthographic isometric projection; dimensions are illustrative.
    def project(p):
        x, y, z = p
        return (360 + 88*(x-z), 215 - 88*y + 34*(x+z))
    faces = []
    markers = []
    def box(name, center, size, color, role=False):
        x,y,z = center
        a,b,c = (v/2 for v in size)
        vertices = [(x+dx*a,y+dy*b,z+dz*c) for dx,dy,dz in ((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1))]
        for face, opacity in (((3,2,6,7),1),((1,5,6,2),.75),((4,5,6,7),.55)):
            pts = [vertices[i] for i in face]
            depth = sum(p[0]+p[2]+p[1] for p in pts)/4
            polygon = ' '.join(f'{u:.2f},{v:.2f}' for u,v in map(project,pts))
            faces.append((depth,f'<polygon points="{polygon}" fill="{color}" fill-opacity="{opacity}" stroke="#152536" stroke-width="0.7"><title>{escape(name)}</title></polygon>'))
        if role:
            u,v=project((x,y+b,z))
            markers.append(f'<circle cx="{u:.2f}" cy="{v:.2f}" r="3" fill="#dbfff5" data-role="{escape(name)}"><title>{escape(name)}</title></circle>')
    box("Chassis",(0,.25,0),(4,.45,1.8),"#426582")
    for x in (-1.3,1.3):
        for z in (-.95,.95):
            box("Wheel",(x,.25,z),(.65,.65,.3),"#263445")
    for role,position in POSITIONS.items():
        box(role,position,(.18,.18,.18),"#42b9a2",True)
    for z in (-.65,.65):
        box("Headlamp",(2,.5,z),(.1,.15,.3),"#fff4b0" if observer["lamp"] else "#526273")
        box("Brake lamp",(-2,.5,z),(.1,.15,.3),"#fb5757" if observer["brake_lamp"] else "#526273")
    geometry=''.join(v for _,v in sorted(faces,key=lambda v:v[0]))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 380" role="img" aria-label="Illustrative 3D vehicle projection">'
            '<rect width="720" height="380" fill="#101a28"/>' + geometry + ''.join(markers) +
            '<text x="18" y="355" fill="#bed0e3" font-family="sans-serif" font-size="13">Logical host fixture | illustrative geometry | no control authority</text></svg>')
