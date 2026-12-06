"""Stable authored IDs, separate from editable display names."""
import copy
import uuid


def new_id(prefix='node'):
    return prefix+'_'+uuid.uuid4().hex


def ensure_object_ids(level):
    """Give incomplete editor placements a stable identity without dropping them."""
    used={record.get('id') for record in level.get('objects',[]) if isinstance(record,dict) and record.get('id')}
    for record in level.get('objects',[]):
        if not isinstance(record,dict):continue
        if not record.get('id'):
            identifier=new_id(str(record.get('type','object')))
            while identifier in used:identifier=new_id('object')
            record['id']=identifier;used.add(identifier)


def duplicate_graph(graph):
    """Remap internal node/keyframe links, preserving external entity references."""
    result=copy.deepcopy(graph)
    def remap(group):
        mapping={node['id']:new_id('node') for node in group.get('nodes',[])}
        for node in group.get('nodes',[]):
            node['id']=mapping[node['id']]
            for key in node.get('keyframes',[]):key['id']=new_id('key')
            if 'graph' in node:remap(node['graph'])
        for link in group.get('links',[]):
            for endpoint in ('from','to'):
                if link[endpoint][0] in mapping:link[endpoint][0]=mapping[link[endpoint][0]]
        for function in group.get('functions',{}).values():remap(function.get('graph',function))
    remap(result)
    return result
