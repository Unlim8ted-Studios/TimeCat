"""Entity runtime generated from content/entities/*.timecat definitions."""
import sys

# Existing content modules share this exact module and its entity identities.
sys.modules.setdefault("entities", sys.modules[__name__])

from engine.content.modules import load_entities
load_entities(globals())
