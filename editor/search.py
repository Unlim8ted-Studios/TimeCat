"""Consistent word matching for object names, engine identifiers and node labels."""
import re


def normalized(value):
    text=re.sub(r'(?<=[a-z0-9])(?=[A-Z])',' ',str(value))
    return re.sub(r'[_./\\-]+',' ',text).casefold()


def matches(query,*values):
    text=' '.join(normalized(value) for value in values if value is not None)
    return all(word in text for word in normalized(query).split())


def object_matches(query,record):
    return matches(query,*(record.get(key) for key in ('id','name','type','entity_class','definition')))
