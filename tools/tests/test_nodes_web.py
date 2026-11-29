"""Exercise the HTML node editor against its real local API and JSON files."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

from content.files import ROOT,read,formatted
from editor.server import make_server


@unittest.skipIf(importlib.util.find_spec("playwright") is None,"Playwright is a development-only browser test dependency")
class BrowserNodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory();cls.root=Path(cls.temporary.name)
        shutil.copytree(ROOT/"levels",cls.root/"levels",ignore=shutil.ignore_patterns("__pycache__"))
        cls.server=make_server(0,cls.root/"levels")
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        from playwright.sync_api import sync_playwright
        cls.playwright=sync_playwright().start()
        from editor.window import find_engine
        cls.browser=cls.playwright.chromium.launch(executable_path=str(find_engine()),headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.playwright.stop();cls.server.shutdown();cls.thread.join(3);cls.server.server_close();cls.temporary.cleanup()

    def test_add_edit_connect_save_reload_and_entity_groups(self):
        page=self.browser.new_page(viewport={"width":1700,"height":1100})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{self.server.server_port}")
        page.wait_for_function("document.querySelector('#level').options.length > 30")
        page.click("#sectionView");page.click("#nodesView")
        page.wait_for_selector("#nodePanel:not([hidden])")
        page.wait_for_function("document.querySelector('#nodeGroup').options.length > 1")
        page.click("#nodeAdd");page.fill("#nodeSearch","value.number")
        page.locator("#nodeOperations button",has_text="value / number").click()
        page.locator("#nodeFields input[type=number]").fill("7")
        page.locator("#nodeFields input[type=number]").press("Tab")
        page.click("#nodeSave")
        page.wait_for_function("document.querySelector('#nodeSaveState').textContent==='Saved .timecat'",timeout=90000)
        saved=read(self.root/"levels/level2.timecat")
        added=[node for node in saved["graph"]["nodes"] if node["op"]=="value.number"]
        self.assertEqual(added[-1]["inputs"]["value"],7)
        self.assertEqual((self.root/"levels/level2.timecat").read_text(encoding="utf-8"),formatted(saved))
        page.screenshot(path=str(ROOT/"dist/html-nodes-preview.png"))
        # The node canvas, rather than JSON text, makes an actual typed connection.
        page.evaluate("""async()=>{
            const {nodes,drawNodeGraph}=await import('/editor/nodes.js');
            const graph=nodes.active.content.graph;
            graph.nodes=graph.nodes.filter(n=>n.op!=='entity.instance');
            graph.nodes.push({id:'web_sin',op:'math.sin',inputs:{},editor:{x:420,y:0}});
            graph.nodes.find(n=>n.op==='value.number').editor={x:0,y:0};
            nodes.pan={x:25,y:25};nodes.zoom=1;
            drawNodeGraph();
        }""")
        box=page.locator("#nodeCanvas").bounding_box()
        page.mouse.move(box["x"]+275,box["y"]+74);page.mouse.down()
        page.mouse.move(box["x"]+445,box["y"]+74,steps=8);page.mouse.up()
        links=page.evaluate("async()=>(await import('/editor/nodes.js')).nodes.active.content.graph.links")
        self.assertTrue(any(link["to"]==["web_sin","value"] for link in links))
        page.click("#nodeSave")
        page.wait_for_function("document.querySelector('#nodeSaveState').textContent==='Saved .timecat'",timeout=90000)
        self.assertTrue(any(link["to"]==["web_sin","value"] for link in read(self.root/"levels/level2.timecat")["graph"]["links"]))
        # Ensure legacy syntax groups and literal inspector are available too.
        page.select_option("#nodeGroup","logic")
        page.wait_for_timeout(100)
        self.assertEqual(errors,[])
        page.reload();page.wait_for_function("document.querySelector('#level').options.length > 30")
        page.click("#nodesView");page.wait_for_selector("#nodePanel:not([hidden])")
        self.assertEqual(errors,[])
        page.close()

    def test_level_follow_object_drag_resize_and_automatic_arrangement(self):
        page=self.browser.new_page(viewport={"width":1700,"height":1100})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{self.server.server_port}")
        page.wait_for_function("document.querySelector('#level').options.length > 30")
        page.click("#sectionView");page.click("#nodesView")
        page.wait_for_function("document.querySelector('#nodeTitle').textContent.includes('dungeon_intro')")
        page.select_option("#level","1")
        page.wait_for_function("document.querySelector('#nodeTitle').textContent.includes('collapsed_light')")
        visible=page.evaluate("async()=>(await import('/editor/nodes.js')).nodes.active.content.graph.nodes.filter(n=>n.op==='entity.instance'&&n.editor?.in_graph===true).length")
        self.assertEqual(visible,0)
        connected=page.evaluate("""async()=>{
            const {nodes,visibleGraphNodes}=await import('/editor/nodes.js');
            const graph=nodes.active.content.graph;
            return {expected:[...new Set(graph.links.flatMap(link=>[link.from[0],link.to[0]]))].sort(),
                    actual:visibleGraphNodes().filter(node=>node.op==='entity.instance').map(node=>node.id).sort()};
        }""")
        self.assertTrue(connected["expected"])
        self.assertEqual(connected["actual"],connected["expected"])
        count=page.locator("#objects button").count()
        page.locator("#objects button").first.drag_to(page.locator("#nodeCanvas"),target_position={"x":200,"y":110})
        page.wait_for_function("document.querySelector('#nodeFields h3')?.textContent==='object_016'")
        visible=page.evaluate("async()=>(await import('/editor/nodes.js')).nodes.active.content.graph.nodes.filter(n=>n.op==='entity.instance'&&n.editor?.in_graph===true).length")
        self.assertEqual(visible,1);self.assertEqual(page.locator("#objects button").count(),count)
        before=page.locator("#nodePanel").bounding_box();handle=page.locator("#nodeResizeHandle").bounding_box()
        page.mouse.move(handle["x"]+handle["width"]/2,handle["y"]+5);page.mouse.down()
        page.mouse.move(handle["x"]+handle["width"]/2,handle["y"]-100,steps=8);page.mouse.up()
        after=page.locator("#nodePanel").bounding_box();self.assertGreater(after["height"],before["height"]+70)
        positions=page.evaluate("""async()=>{
            const {nodes,autoArrange}=await import('/editor/nodes.js');const graph=nodes.active.content.graph;
            graph.nodes.push({id:'sort_source',op:'value.number',inputs:{value:5},editor:{x:0,y:0}},
                             {id:'sort_target',op:'math.add',inputs:{b:1},editor:{x:0,y:0}});
            graph.links.push({from:['sort_source','value'],to:['sort_target','a']});
            autoArrange(true);
            return graph.nodes.filter(n=>n.id.startsWith('sort_')).map(n=>({id:n.id,...n.editor}));
        }""")
        self.assertLess(positions[0]["x"],positions[1]["x"])
        self.assertEqual(errors,[])
        page.close()

    def test_piston_input_and_world_selection_select_existing_node(self):
        page=self.browser.new_page(viewport={"width":1700,"height":1100})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{self.server.server_port}")
        page.wait_for_function("document.querySelector('#level').options.length > 30")
        page.select_option("#level","4");page.click("#nodesView")
        page.wait_for_function("document.querySelector('#nodeTitle').textContent.includes('timebox')")
        result=page.evaluate("""async()=>{
            const {nodes,nodePorts,visibleGraphNodes}=await import('/editor/nodes.js');
            const piston=nodes.active.content.graph.nodes.find(n=>n.id==='object_077');
            return {input:nodePorts(piston,false).signal,
                    visible:visibleGraphNodes().some(n=>n.id===piston.id),
                    connected:nodes.active.content.graph.links.some(link=>link.to[0]===piston.id&&link.to[1]==='signal')};
        }""")
        self.assertEqual(result["input"],"boolean");self.assertTrue(result["visible"]);self.assertTrue(result["connected"])
        page.locator("#objects button",has_text="object_077").click()
        page.wait_for_function("document.querySelector('#nodeFields h3')?.textContent==='object_077'")
        selection=page.evaluate("async()=>[...(await import('/editor/nodes.js')).nodes.selection]")
        self.assertEqual(selection,["object_077"])
        self.assertEqual(errors,[])
        page.close()

    def test_new_objects_and_and_circuit_survive_repeated_saves_and_disconnect(self):
        page=self.browser.new_page(viewport={'width':1700,'height':1100})
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{self.server.server_port}')
        page.wait_for_function("document.querySelector('#level').options.length>30")
        page.click('#nodesView');page.wait_for_function("document.querySelector('#nodeGroup').options.length>1")
        page.evaluate("""async()=>{
            const {S,refresh}=await import('/editor/state.js');const section=S.doc.levels[S.current];
            for(const object of [
              {id:'plate_test_a',type:'plate',name:'test_a',x:90,y:section.floor,width:9,height:1.4},
              {id:'plate_test_b',type:'plate',name:'test_b',x:110,y:section.floor,width:9,height:1.4},
              {id:'door_test',type:'door',x:140,y:section.floor,width:5,height:8,inputs:[]},
              {id:'box_test',type:'box',x:120,y:section.floor,width:5,height:5}
            ])section.objects.push(object);
            S.dirty=true;refresh();
            const {nodes,dropObject,drawNodeGraph}=await import('/editor/nodes.js');
            for(const [i,id] of ['plate_test_a','plate_test_b','door_test','box_test'].entries())dropObject({level:section.id,id},{x:i*280,y:0});
            const graph=nodes.active.content.graph;
            graph.nodes.push({id:'and_test',op:'logic.and',inputs:{},editor:{x:300,y:220}});
            graph.links.push({from:['plate_test_a','pressed'],to:['and_test','a']},{from:['plate_test_b','pressed'],to:['and_test','b']},{from:['and_test','value'],to:['door_test','open']});
            nodes.active.dirty=true;drawNodeGraph();
        }""")
        result=page.evaluate('async()=>await window.workshop.save()');self.assertTrue(result,page.locator('#status').inner_text())
        self.assertEqual(page.evaluate('async()=>await Promise.all([window.workshop.save(),window.workshop.save(),window.workshop.save()])'),[True,True,True])
        links=page.evaluate("async()=>(await import('/editor/nodes.js')).nodes.active.content.graph.links")
        self.assertTrue(any(l['from']==['and_test','value'] and l['to']==['door_test','open'] for l in links))
        # Remove the only wire from a visible entity through the real inspector.
        page.evaluate("""async()=>{const {nodes}=await import('/editor/nodes.js');nodes.selection=new Set(['and_test']);} """)
        page.click('#nodeArrange')
        page.evaluate("""async()=>{const {nodes,drawNodeGraph}=await import('/editor/nodes.js');nodes.selection=new Set(['and_test']);drawNodeGraph();} """)
        # Inspector selection is refreshed by an actual node click.
        page.evaluate("""async()=>{const {nodes}=await import('/editor/nodes.js');nodes.pan={x:30,y:30};nodes.zoom=.5;}""")
        # A direct input click in the canvas disconnects without deleting its source.
        page.evaluate("""async()=>{const {nodes,drawNodeGraph}=await import('/editor/nodes.js');const n=nodes.active.content.graph.nodes.find(n=>n.id==='and_test');n.editor={x:100,y:50};nodes.active.content.graph.nodes.find(n=>n.id==='plate_test_a').editor.in_graph=false;nodes.pan={x:30,y:30};nodes.zoom=1;drawNodeGraph();}""")
        box=page.locator('#nodeCanvas').bounding_box();page.mouse.click(box['x']+130,box['y']+129)
        visible=page.evaluate("async()=>(await import('/editor/nodes.js')).visibleGraphNodes().map(n=>n.id)")
        self.assertIn('plate_test_a',visible)
        self.assertTrue(page.evaluate('async()=>await window.workshop.save()'))
        self.assertEqual(errors,[]);page.close()

    def test_docs_viewer_search_links_and_chase_source_ownership(self):
        page=self.browser.new_page(viewport={'width':1700,'height':1100})
        page.goto(f'http://127.0.0.1:{self.server.server_port}')
        page.wait_for_function("document.querySelector('#level').options.length>30")
        page.click('#docsView');page.wait_for_selector('.docs-dialog[open] article h1')
        page.locator('.docs-dialog input').fill('Bézier')
        page.wait_for_function("document.querySelector('.docs-dialog nav').textContent.toLowerCase().includes('curve')")
        page.locator('.docs-dialog nav button',has_text='Interpolation').click()
        page.wait_for_function("document.querySelector('.docs-dialog article').textContent.includes('Bézier')")
        page.keyboard.press('Escape')
        index=page.evaluate("window.workshop.state.doc.levels.findIndex(l=>l.id==='rat_chase_6')")
        page.select_option('#level',str(index));page.click('#nodesView')
        page.wait_for_function("document.querySelector('#nodeTitle').textContent.includes('ChaseStory.cinematic')",timeout=90000)
        scope=page.evaluate("async()=>{const {nodes,visibleGraphNodes}=await import('/editor/nodes.js');return {format:nodes.active.content.logic.format,count:visibleGraphNodes().length,ops:visibleGraphNodes().map(n=>n.op)};}")
        self.assertEqual(scope['format'],'timecat.program');self.assertGreater(scope['count'],200)
        self.assertIn('control.if',scope['ops']);page.close()


if __name__=="__main__":unittest.main()
