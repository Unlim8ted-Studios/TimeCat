"""Entity runtime generated from assets/entities/*.timecat definitions."""
import sys

# Existing content modules share this exact module and its entity identities.
sys.modules.setdefault("entities", sys.modules[__name__])

from content.modules import load_entities
load_entities(globals())
