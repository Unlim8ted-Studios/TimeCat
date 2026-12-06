"""Record/compare deterministic engine frames before and after content migration."""
import argparse
import hashlib
import json
from pathlib import Path
import random


def snapshot():
    from engine.game import Game
    from tools.tests.test_story import Keyboard
    from editor.level_data import read_document
    result = {"levels": read_document(), "scenes": {}}
    for name in ("forest", "collapse", "dungeon", "restoration", "timebox", "archive", "boss", "final_boss",
                 "rat_chase_1", "warning", "interference", "temporal_core", "truth", "ending"):
        random.seed(1729)
        game = Game(Keyboard(), 80, 36)
        game.start_scene(name)
        for _ in range(4): game.update(1 / 120)
        canvas, hint = game.render_frame()
        pixels = bytes(channel for row in canvas.pixels for pixel in row for channel in pixel)
        result["scenes"][name] = {"frame": hashlib.sha256(pixels).hexdigest(), "hint": hint,
                                  "player": [game.player.x, game.player.y], "stage": game.stage,
                                  "entities": len(game.entities), "solids": len(game.solids)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--record", action="store_true")
    options = parser.parse_args()
    current = snapshot()
    if options.record:
        options.path.write_text(json.dumps(current, sort_keys=True), encoding="utf-8")
        print("Recorded 14 scenes and all level geometry")
    else:
        baseline = json.loads(options.path.read_text(encoding="utf-8"))
        differences = [name for name in current["scenes"] if current["scenes"][name] != baseline["scenes"].get(name)]
        if current["levels"] != baseline["levels"]: differences.append("level geometry")
        if differences: raise AssertionError("Migration parity failed: " + ", ".join(differences))
        print("Exact parity: 14 frames, hints, actor states, and all level geometry")


if __name__ == "__main__": main()
