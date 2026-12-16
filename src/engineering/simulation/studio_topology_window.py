# SPDX-License-Identifier: Apache-2.0
"""Local graphical authoring for admitted topology candidates, not a simulator."""
import argparse
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .reference_topology import fingerprint
from .studio_topology_editor import TopologyEditor


class TopologyWindow:
    def __init__(self, root, editor, catalog):
        self.editor, self.root = editor, root
        root.title("ZARC Studio | Native topology candidate")
        root.geometry("1000x760")
        self.status = tk.StringVar(value="Configuration only — execution NOT RUN")
        self.selection = tk.StringVar()
        self.profile = tk.StringVar()
        self.capabilities = tk.StringVar()
        self.profiles = {p["id"]:p for p in catalog["profiles"]}
        bar=ttk.Frame(root,padding=10)
        bar.pack(fill="x")
        ttk.Label(bar,text="E/E topology and firmware allocation").pack(anchor="w")
        ttk.Label(bar,textvariable=self.status,wraplength=900).pack(anchor="w")
        self.canvas=tk.Canvas(root,height=310,background="#172635",highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,padx=10)
        scroll=ttk.Scrollbar(root,orient="horizontal",command=self.canvas.xview)
        scroll.pack(fill="x",padx=10)
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<Configure>",lambda _:self.draw())
        row=ttk.Frame(root,padding=8)
        row.pack(fill="x")
        ttk.Label(row,text="Selected ECU").grid(row=0,column=0,sticky="w")
        ttk.Entry(row,textvariable=self.selection,state="readonly").grid(row=0,column=1,sticky="ew")
        ttk.Label(row,text="Firmware profile").grid(row=1,column=0,sticky="w")
        ttk.Combobox(row,textvariable=self.profile,values=list(self.profiles),state="readonly").grid(row=1,column=1,sticky="ew")
        ttk.Label(row,text="Capabilities (comma-separated)").grid(row=2,column=0,sticky="w")
        ttk.Entry(row,textvariable=self.capabilities).grid(row=2,column=1,sticky="ew")
        ttk.Button(row,text="Allocate selected firmware",command=lambda:self.guard(self.allocate)).grid(row=3,column=1,sticky="w")
        self.network = tk.StringVar()
        self.member = tk.StringVar()
        ttk.Label(row,text="Network").grid(row=4,column=0,sticky="w")
        self.network_box=ttk.Combobox(row,textvariable=self.network,state="readonly")
        self.network_box.grid(row=4,column=1,sticky="ew")
        ttk.Label(row,text="ECU membership").grid(row=5,column=0,sticky="w")
        self.member_box=ttk.Combobox(row,textvariable=self.member,state="readonly")
        self.member_box.grid(row=5,column=1,sticky="ew")
        ttk.Button(row,text="Connect ECU",command=lambda:self.guard(lambda:self.membership(True))).grid(row=6,column=0,sticky="w")
        ttk.Button(row,text="Disconnect ECU",command=lambda:self.guard(lambda:self.membership(False))).grid(row=6,column=1,sticky="w")
        row.columnconfigure(1,weight=1)
        ttk.Label(root,text="Edit ECU, network and route inventories together; commit validates every dependency.").pack(anchor="w",padx=10)
        self.draft=tk.Text(root,height=12,wrap="none",undo=True)
        self.draft.pack(fill="both",expand=True,padx=10)
        actions=ttk.Frame(root,padding=8)
        actions.pack(fill="x")
        for label,fn in (("Validate and apply edit",self.apply),("Revert draft",self.refresh),("Export validated topology",self.export)):
            ttk.Button(actions,text=label,command=lambda action=fn:self.guard(action)).pack(side="left",padx=4)
        self.refresh()

    def guard(self, operation):
        try:
            operation()
        except (ValueError,OSError,KeyError,TypeError) as error:
            self.status.set("Edit refused: "+str(error))
            messagebox.showerror("Topology edit refused",str(error),parent=self.root)

    def refresh(self):
        value=self.editor.snapshot()
        for variable, combo, values in ((self.network,self.network_box,[n["id"] for n in value["networks"]]),
                                        (self.member,self.member_box,[e["id"] for e in value["ecus"]])):
            combo.configure(values=values)
            if variable.get() not in values:
                variable.set(values[0] if values else "")
        self.draft.delete("1.0","end")
        self.draft.insert("1.0",json.dumps({k:value[k] for k in ("ecus","networks","routes")},indent=2))
        self.draw()

    def draw(self):
        graph=self.editor.graph()
        c=self.canvas
        c.delete("all")
        positions={}
        for kind,nodes,y in (("ecu",[n for n in graph["nodes"] if n["key"].startswith("ecu:")],75),
                             ("bus",[n for n in graph["nodes"] if n["key"].startswith("bus:")],225)):
            width=max(c.winfo_width(),len(nodes)*145,200)
            for i,node in enumerate(nodes):
                positions[node["key"]]=((i+.5)*width/max(1,len(nodes)),y)
        c.configure(scrollregion=c.bbox("all") or (0,0,max(c.winfo_width(),200),310))
        for edge in graph["edges"]:
            c.create_line(*positions[edge["source"]],*positions[edge["destination"]],fill="#78b8cf",width=2)
        for node in graph["nodes"]:
            x,y=positions[node["key"]]
            tag=node["key"]
            is_ecu=tag.startswith("ecu:")
            c.create_rectangle(x-60,y-23,x+60,y+23,fill="#25647b" if is_ecu else "#28684b",outline="#d5e6ef",tags=(tag,))
            c.create_text(x,y,text=node["label"],fill="white",width=115,tags=(tag,))
            if is_ecu:
                c.tag_bind(tag,"<Button-1>",lambda _,ident=node["label"]:self.select(ident))
        if c.bbox("all"):
            c.configure(scrollregion=c.bbox("all"))

    def select(self, ident):
        ecu=next(e for e in self.editor.snapshot()["ecus"] if e["id"]==ident)
        self.selection.set(ident)
        self.member.set(ident)
        self.profile.set(ecu["profile"])
        self.capabilities.set(",".join(ecu["capabilities"]))

    def apply(self):
        value=json.loads(self.draft.get("1.0","end"))
        if type(value) is not dict or set(value)!={"ecus","networks","routes"}:
            raise ValueError("Expected ECU, network and route inventories")
        self.editor.replace(**value)
        self.selection.set("")
        self.refresh()
        self.status.set("Validated configuration — native execution NOT RUN")

    def require_clean_draft(self):
        current = self.editor.snapshot()
        if json.loads(self.draft.get("1.0","end")) != {k:current[k] for k in ("ecus","networks","routes")}:
            raise ValueError("Apply or revert the pending JSON draft first")

    def membership(self, connected):
        self.require_clean_draft()
        self.editor.set_membership(self.network.get(), self.member.get(), connected)
        self.refresh()
        self.status.set("Validated network membership — native execution NOT RUN")

    def allocate(self):
        self.require_clean_draft()
        self.editor.allocate(self.selection.get(),self.profile.get(),
                             [s.strip() for s in self.capabilities.get().split(",") if s.strip()])
        self.refresh()
        self.status.set("Firmware profile allocated — native execution NOT RUN")

    def export(self):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json")
        if not path:
            return
        value=self.editor.snapshot()
        with Path(path).open("x",encoding="utf-8") as file:
            json.dump(value,file,indent=2)
        self.status.set("Exported validated topology; SHA-256 "+fingerprint(value))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topology",type=Path)
    parser.add_argument("catalog",type=Path)
    parser.add_argument("--topology-sha256",required=True)
    parser.add_argument("--catalog-sha256",required=True)
    args=parser.parse_args()
    def read(path):
        with path.open("rb") as file:
            raw=file.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:
            raise ValueError("Inventory exceeds limit")
        return json.loads(raw)
    catalog=read(args.catalog)
    editor=TopologyEditor(read(args.topology),catalog,
        expected_topology_sha256=args.topology_sha256,
        expected_catalog_sha256=args.catalog_sha256)
    root=tk.Tk()
    TopologyWindow(root,editor,catalog)
    root.mainloop()


if __name__=="__main__":
    main()
