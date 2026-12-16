"""Twenty-one-role, synthetic whole-vehicle functional demonstration.

This is an isolated logical model, not production control or ECU firmware.
All outputs are fixture quantities; route checks do not emulate wire behavior.
"""
# SPDX-License-Identifier: Apache-2.0
from .reference_graph_campaign import run_reference_graph
from .reference_topology import fingerprint
from hashlib import sha256

FLAG, SPEED, AMOUNT, TEMP, ANGLE = "flag", "fixture-speed", "fixture-amount", "fixture-temperature", "fixture-angle"


def clip(v, low, high):
    return max(low, min(high, v))


class Model:
    def __init__(self, initial, fn):
        self.initial, self.fn = initial, fn

    def reset(self):
        self.value = dict(self.initial)
        return dict(self.value)

    def step(self, time_ms, step_ms, inputs):
        self.value = self.fn(self.value, inputs)
        return dict(self.value)


def build_demo():
    """Return a fresh candidate topology, graph, model identity bytes and participants."""
    nodes, models = {}, {}
    def add(name, inputs, outputs, fn, **initial):
        nodes[name] = {"model": "zarc.fixture." + name + "/1", "inputs": inputs, "outputs": outputs}
        models[name] = Model({**dict.fromkeys(outputs, 0), **initial}, fn)
    add("sensor", {"speed": SPEED, "valid": FLAG}, {"speed": SPEED, "valid": FLAG},
        lambda s,i: {"speed": i["speed"] if i["valid"] else 0, "valid": i["valid"]}, valid=1)
    add("brake", {"pedal": AMOUNT}, {"decel": AMOUNT, "active": FLAG},
        lambda s,i: {"decel": i["pedal"]*4, "active": int(i["pedal"]>0)})
    add("steering", {"request": ANGLE, "speed": SPEED}, {"angle": ANGLE},
        lambda s,i: {"angle": clip(i["request"], -15 if i["speed"]>2000 else -30, 15 if i["speed"]>2000 else 30)})
    add("adas", {"valid": FLAG, "obstacle": FLAG}, {"limit": SPEED},
        lambda s,i: {"limit": 0 if not i["valid"] else 500 if i["obstacle"] else 4000}, limit=4000)
    def drive(s,i):
        ready = int(bool(i["valid"] and i["permit"] and not i["plugged"]))
        return {"ready": ready, "drive": clip((min(i["target"], i["limit"])-i["speed"])//10, 0, 200)
                if ready and not i["braking"] else 0}
    add("vcu", {"valid":FLAG,"speed":SPEED,"permit":FLAG,"plugged":FLAG,"target":SPEED,"limit":SPEED,"braking":FLAG},
        {"ready":FLAG,"drive":AMOUNT}, drive)
    def motor(s,i):
        load = 0 if i["plugged"] else i["drive"]
        return {"speed": clip(s["speed"]+load-i["decel"],0,4000), "load":load}
    add("motor", {"drive":AMOUNT,"decel":AMOUNT,"plugged":FLAG}, {"speed":SPEED,"load":AMOUNT}, motor)
    def battery(s,i):
        soc = clip(s["soc"]+i["charge"]-i["load"]//50,0,1000)
        return {"soc":soc,"permit":int(soc>100 and i["temp"]<70)}
    add("bms", {"charge":AMOUNT,"load":AMOUNT,"temp":TEMP},{"soc":AMOUNT,"permit":FLAG},battery,soc=600,permit=1)
    add("charger", {"plug":FLAG,"soc":AMOUNT},{"plugged":FLAG,"charge":AMOUNT},
        lambda s,i:{"plugged":i["plug"],"charge":10 if i["plug"] and i["soc"]<900 else 0})
    add("thermal", {"load":AMOUNT,"charge":AMOUNT},{"temp":TEMP},
        lambda s,i:{"temp":20+i["load"]//10+i["charge"]},temp=20)
    add("zone_fl", {"switch":FLAG},{"lamp_request":FLAG},lambda s,i:{"lamp_request":i["switch"]})
    add("body", {"lamp_request":FLAG},{"lamp":FLAG},lambda s,i:{"lamp":i["lamp_request"]})
    for role in ("zone_fr","zone_rr"):
        add(role,{"lamp":FLAG},{"lamp":FLAG},lambda s,i:{"lamp":i["lamp"]})
    add("zone_rl",{"braking":FLAG},{"brake_lamp":FLAG},lambda s,i:{"brake_lamp":i["braking"]})
    add("gateway",{"available":FLAG},{"health":FLAG},lambda s,i:{"health":i["available"]},health=1)
    add("diagnostic",{"valid":FLAG,"permit":FLAG,"health":FLAG},{"faults":AMOUNT},
        lambda s,i:{"faults":3-i["valid"]-i["permit"]-i["health"]})
    add("central",{"ready":FLAG,"faults":AMOUNT},{"ready":FLAG},lambda s,i:{"ready":int(i["ready"] and not i["faults"])})
    add("infotainment",{"ready":FLAG,"selection":AMOUNT},{"media":AMOUNT},lambda s,i:{"media":i["selection"] if i["ready"] else 0})
    display={"speed":SPEED,"soc":AMOUNT,"faults":AMOUNT,"lamp":FLAG}
    add("cluster",display,display,lambda s,i:dict(i))
    add("telematics",{"speed":SPEED,"soc":AMOUNT,"faults":AMOUNT},{"speed":SPEED,"soc":AMOUNT,"faults":AMOUNT},lambda s,i:dict(i))
    add("observer",{"speed":SPEED,"soc":AMOUNT,"faults":AMOUNT,"lamp":FLAG,"brake_lamp":FLAG,"angle":ANGLE,"media":AMOUNT},
        {"speed":SPEED,"soc":AMOUNT,"faults":AMOUNT,"lamp":FLAG,"brake_lamp":FLAG,"angle":ANGLE,"media":AMOUNT},lambda s,i:dict(i))
    links=[]
    def link(a,b,port,target=None):
        links.append([a,port,b,target or port])
    link("motor","sensor","speed"); link("motor","steering","speed")
    link("sensor","adas","valid"); link("sensor","vcu","valid"); link("sensor","vcu","speed")
    link("adas","vcu","limit"); link("brake","vcu","active","braking"); link("bms","vcu","permit")
    link("charger","vcu","plugged"); link("vcu","motor","drive"); link("brake","motor","decel"); link("charger","motor","plugged")
    link("motor","bms","load"); link("charger","bms","charge"); link("thermal","bms","temp"); link("bms","charger","soc")
    link("motor","thermal","load"); link("charger","thermal","charge")
    link("zone_fl","body","lamp_request"); link("body","zone_fr","lamp"); link("body","zone_rr","lamp"); link("brake","zone_rl","active","braking")
    link("sensor","diagnostic","valid"); link("bms","diagnostic","permit"); link("gateway","diagnostic","health")
    link("vcu","central","ready"); link("diagnostic","central","faults"); link("central","infotainment","ready")
    for role in ("cluster","telematics"):
        link("motor",role,"speed"); link("bms",role,"soc"); link("diagnostic",role,"faults")
    link("zone_fr","cluster","lamp"); link("cluster","observer","lamp"); link("cluster","observer","speed")
    link("telematics","observer","soc"); link("telematics","observer","faults"); link("zone_rl","observer","brake_lamp")
    link("steering","observer","angle"); link("infotainment","observer","media")
    domains={"front-left":["zone_fl","sensor","brake"],"front-right":["zone_fr","steering","adas"],
             "rear-left":["zone_rl","motor","bms"],"rear-right":["zone_rr","charger","thermal"],
             "backbone":["central","body","vcu","diagnostic","cluster","infotainment","telematics","observer"]}
    protocols={n: "ethernet" if n=="backbone" else "canfd" for n in domains}
    location={r:n for n,roles in domains.items() for r in roles}
    fixture_bytes={r:("ZARC synthetic model identity: "+r).encode() for r in nodes}
    profiles=[]
    for r in nodes:
        gateway=r=="gateway"
        profiles.append({"id":r,"provider":"functional-model","processor":"abstract","os":"abstract","target":r,
                         "firmware_sha256":sha256(fixture_bytes[r]).hexdigest(),"capabilities":["gateway" if gateway else "functional"],
                         "protocols":["canfd","ethernet"] if gateway else [protocols[location[r]]],
                         "route_pairs":[[a,b] for a in ("canfd","ethernet") for b in ("canfd","ethernet")] if gateway else []})
    catalog={"schema":"zarc.virtual-profile-catalog/1","protocols":["canfd","ethernet"],"profiles":profiles}
    routes,bindings={},[]
    for a,out,b,inp in links:
        rid=a+"-to-"+b
        if rid not in routes:
            left=location[b] if a=="gateway" else location[a]
            right=location[a] if b=="gateway" else location[b]
            routes[rid]={"id":rid,"source":a,"destination":b,"networks":[left] if left==right else [left,right],
                         "gateways":[] if left==right else ["gateway"]}
        bindings.append({"connection":[a,out,b,inp],"route":rid})
    topology={"schema":"zarc.reference-topology/1","id":"whole-vehicle-functional-fixture","catalog_sha256":fingerprint(catalog),
              "ecus":[{"id":p["id"],"profile":p["id"],"capabilities":p["capabilities"]} for p in profiles],
              "networks":[{"id":n,"protocol":protocols[n],"members":roles+["gateway"]} for n,roles in domains.items()],"routes":list(routes.values())}
    stimuli=[]
    for step in range(24):
        row={r:{} for r in nodes}
        row.update(sensor={"valid":int(not 6<=step<=9)},brake={"pedal":70 if 10<=step<=13 else 0},
                   steering={"request":12},adas={"obstacle":int(4<=step<=5)},vcu={"target":2500 if step<14 else 0},
                   charger={"plug":int(step>=16)},zone_fl={"switch":int(2<=step<15)},gateway={"available":int(not 12<=step<=14)},
                   infotainment={"selection":2})
        stimuli.append(row)
    campaign={"schema":"zarc.reference-graph-campaign/1","topology_sha256":fingerprint(topology),
              "graph":{"schema":"zarc.cosim-graph/1","step_ms":100,"steps":24,"components":nodes,"connections":links},
              "route_bindings":bindings,"stimuli":stimuli}
    return topology,catalog,campaign,fixture_bytes,models


def run_demo():
    topology,catalog,campaign,artifacts,models=build_demo()
    return run_reference_graph(topology,catalog,campaign,artifacts,models,
                               expected_topology_sha256=fingerprint(topology),expected_catalog_sha256=fingerprint(catalog),
                               expected_campaign_sha256=fingerprint(campaign))


if __name__ == "__main__":
    import json
    print(json.dumps(run_demo(),indent=2,sort_keys=True))
