import unittest

from engine.content.ids import ensure_object_ids
from editor.inspector_fields import fields,assign


class StructuredInspectorTests(unittest.TestCase):
    def test_nested_booleans_and_numbers_are_individual_fields(self):
        data={'settings':{'opened':False,'speed':3},'position':[2,4]}
        result=dict(fields(data))
        self.assertIs(result[('settings','opened')],False)
        self.assertEqual(result[('settings','speed')],3)
        self.assertEqual(result[('position',0)],2)
        self.assertFalse(any(isinstance(value,dict) and value for value in result.values()))
        assign(data,('settings','opened'),True)
        self.assertEqual(data['settings'],{'opened':True,'speed':3})

    def test_nested_lists_and_tuples_keep_their_container_types(self):
        data={'properties':[{'color':(10,20,30)}]}
        assign(data,('properties',0,'color',1),99)
        self.assertEqual(data['properties'][0]['color'],(10,99,30))

    def test_missing_placement_ids_are_repaired_once_without_dropping_objects(self):
        level={'objects':[{'id':'existing','type':'vent'},{'type':'box','settings':{'opened':False}}]}
        ensure_object_ids(level);identifier=level['objects'][1]['id']
        ensure_object_ids(level)
        self.assertEqual(level['objects'][1]['id'],identifier)
        self.assertEqual(level['objects'][0]['id'],'existing')
        self.assertEqual(len(level['objects']),2)


if __name__=='__main__':unittest.main()
