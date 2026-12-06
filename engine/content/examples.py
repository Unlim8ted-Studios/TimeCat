"""Small fully editable node entities; also available in native releases."""
import copy


def node(identifier,operation,inputs=None,**values):
    return {"id":identifier,"op":operation,"inputs":inputs or {},"editor":{"x":0,"y":0},**values}


def link(a,ap,b,bp):return {"from":[a,ap],"to":[b,bp]}


def graph(nodes,links):
    for index,item in enumerate(nodes):item["editor"]={"x":(index%4)*260,"y":(index//4)*220}
    return {"nodes":nodes,"links":links,"variables":{}}


def examples():
    self_node=node("self","entity.self")
    draw_nodes=[node("draw","event.draw"),copy.deepcopy(self_node),node("position","entity.get",{"property":"position"}),
                node("paint","draw.rectangle",{"size":[9,2],"color":[160,190,120]})]
    draw_links=[link("draw","exec","paint","exec"),link("self","value","position","entity"),link("position","value","paint","position")]
    button={"format":"timecat","version":1,"kind":"entity","id":"ExampleButton","official":False,
            "properties":{"pressed":{"type":"boolean","default":False},"width":{"type":"number","default":9},"height":{"type":"number","default":2}},
            "graphs":{"update":graph([node("tick","event.update"),copy.deepcopy(self_node),node("cat","entity.reference",{"id":"player"}),
                                      node("touch","physics.overlap"),node("pressed","entity.set",{"property":"pressed"})],
                                     [link("tick","exec","pressed","exec"),link("self","value","touch","a"),link("cat","value","touch","b"),link("self","value","pressed","entity"),link("touch","value","pressed","value")]),
                      "draw":graph(copy.deepcopy(draw_nodes),copy.deepcopy(draw_links))},"children":[],"functions":{},"editor":{}}
    door={"format":"timecat","version":1,"kind":"entity","id":"ExampleDoor","official":False,
          "properties":{"open":{"type":"boolean","default":False},"solid":{"type":"boolean","default":True},"enabled":{"type":"boolean","default":True},"width":{"type":"number","default":5},"height":{"type":"number","default":14}},
          "graphs":{"update":graph([node("tick","event.update"),copy.deepcopy(self_node),node("open","entity.get",{"property":"open"}),
                                    node("invert","logic.not"),node("solid","entity.set",{"property":"enabled"})],
                                   [link("tick","exec","solid","exec"),link("self","value","open","entity"),link("open","value","invert","value"),link("self","value","solid","entity"),link("invert","value","solid","value")]),
                    "draw":graph(copy.deepcopy(draw_nodes),copy.deepcopy(draw_links))},"children":[],"functions":{},"editor":{}}
    door["graphs"]["draw"]["nodes"][-1]["inputs"].update(size=[5,14],color=[95,150,180])
    return [button,door]


def write_examples(directory):
    from pathlib import Path
    from engine.content.files import write
    for data in examples():write(Path(directory)/(data["id"].lower()+".timecat"),data)
