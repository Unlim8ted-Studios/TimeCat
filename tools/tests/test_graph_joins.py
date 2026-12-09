"""Reconverging execution graphs stay compact without changing execution order."""
import ast
import unittest
from types import SimpleNamespace
from engine.content.graph import compile_function
from tools.tests.test_fan_editor_pause import fan_world


def node(id,op,**inputs):return {'id':id,'op':op,'inputs':inputs}
def link(a,b,source='exec',target='exec'):return {'from':[a,source],'to':[b,target]}

class GraphJoinCompilerTests(unittest.TestCase):
 def base(self):
  return {'nodes':[node('entry','event.update'),node('self','entity.self'),node('flag','entity.get',property='flag'),node('log','entity.get',property='log')],
          'links':[link('self','flag','value','entity'),link('self','log','value','entity')]}
 def append(self,g,id,value):
  g['nodes'].append(node(id,'array.append',value=value));g['links'].append(link('log',id,'value','array'))
 def run_graph(self,g,flag=True,dt=.01):
  function=compile_function(g,'execute_graph',event='update');namespace={}
  exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),'<test graph>','exec'),namespace)
  game,scene,world=fan_world();owner=SimpleNamespace(flag=flag,log=[])
  namespace['execute_graph'](scene,game,dt,owner=owner)
  return owner,namespace['execute_graph'],game,scene,ast.unparse(function)
 def test_ten_diamonds_are_linear_and_execute_each_join_once(self):
  g=self.base();previous='entry'
  for i in range(10):
   branch='if_'+str(i);yes='yes_'+str(i);no='no_'+str(i)
   g['nodes'].append(node(branch,'control.if'));g['links'] += [link(previous,branch),link('flag',branch,'value','condition')]
   self.append(g,yes,'T'+str(i));self.append(g,no,'F'+str(i))
   g['links'] += [link(branch,yes,'then'),link(branch,no,'else')]
   join='join_'+str(i);g['nodes'].append(node(join,'control.sequence'));g['links'] += [link(yes,join),link(no,join)];previous=join
  self.append(g,'done','done');g['links'].append(link(previous,'done'))
  for flag,prefix in [(True,'T'),(False,'F')]:
   owner,callback,game,scene,source=self.run_graph(g,flag)
   self.assertEqual(owner.log,[prefix+str(i) for i in range(10)]+['done'])
   self.assertLess(len(source.splitlines()),500)
 def test_delayed_join_stays_delayed(self):
  g=self.base();g['nodes'] += [node('if','control.if'),node('delay','time.delay',seconds=.1)]
  self.append(g,'other','other');self.append(g,'joined','joined')
  g['links'] += [link('entry','if'),link('flag','if','value','condition'),link('if','delay','then'),link('if','other','else'),link('delay','joined'),link('other','joined')]
  owner,callback,game,scene,_=self.run_graph(g,True)
  self.assertEqual(owner.log,[]);callback(scene,game,.2,owner=owner)
  self.assertEqual(owner.log,['joined'])
  self.assertEqual(self.run_graph(g,False)[0].log,['other','joined'])
 def test_loop_body_and_continuation_preserve_explicit_fanout(self):
  g=self.base();g['nodes'] += [node('if','control.if'),node('loop','control.for',count=3),node('other','control.sequence')]
  self.append(g,'joined','joined')
  g['links'] += [link('entry','if'),link('flag','if','value','condition'),link('if','loop','then'),link('if','other','else'),link('loop','joined','body'),link('loop','joined'),link('other','joined')]
  self.assertEqual(self.run_graph(g,True)[0].log,['joined']*4)
  self.assertEqual(self.run_graph(g,False)[0].log,['joined'])
 def test_closed_gate_does_not_run_a_join(self):
  g=self.base();g['nodes'] += [node('if','control.if'),node('gate','control.gate'),node('other','control.sequence')]
  self.append(g,'joined','joined')
  g['links'] += [link('entry','if'),link('flag','if','value','condition'),link('if','gate','then'),link('if','other','else'),link('gate','joined'),link('other','joined')]
  self.assertEqual(self.run_graph(g,True)[0].log,[])
  self.assertEqual(self.run_graph(g,False)[0].log,['joined'])
 def test_early_return_stays_inside_its_branch(self):
  g=self.base();g['nodes'] += [node('if','control.if'),node('return','function.return',value=3)]
  self.append(g,'joined','joined')
  g['links'] += [link('entry','if'),link('flag','if','value','condition'),link('if','return','then'),link('if','joined','else')]
  self.assertEqual(self.run_graph(g,True)[0].log,[])
  self.assertEqual(self.run_graph(g,False)[0].log,['joined'])

if __name__=='__main__':unittest.main()
