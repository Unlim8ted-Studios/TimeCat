<p align="center">
  <img src="content/branding/images/timecat-banner.png" alt="TimeCat: one cat, two timelines" width="100%">
</p>

<p align="center">
  A Python puzzle-platform adventure about a cat moving between the past and present.
</p>

<p align="center">
  <strong><a href="https://unlim8ted.com/products/games/TimeCat/">Play the legacy Unity demo</a></strong><br>
  <sub>An archived prototype, not representative of the current version.</sub><br><br>
  <a href="#getting-started">Getting started</a>
  &nbsp; &middot; &nbsp;
  <a href="#editing-the-art">Editing the art</a>
</p>

---

## One cat. Two timelines.

Explore forests and laboratories, climb through the environment, and switch between past and present. Move boxes, manipulate machinery, and use changes across the two dates to find a way forward.

| Travel through time | Find a way forward | Face what follows |
| :--- | :--- | :--- |
| Switch between the past and present. | Solve puzzles with boxes, TimeBoxes, doors, and machinery. | Survive mechanical spiders, dangerous chambers, and desperate chases. |

The current version uses a custom Python engine, a pixel-grid Pygame renderer, a terminal fallback, and an integrated level editor. Development is ongoing: some rooms are placeholders, and the manual node migration is not yet complete.

## License

TimeCat is **source available** for learning, inspection, and portfolio evaluation. You may build, run, and modify it privately for noncommercial learning and experimentation. **Commercial use and redistribution of source, assets, or builds require prior written permission.** See [LICENSE](LICENSE) for the full terms and hosting-platform exceptions.

## Getting started

**Python + Pygame** &middot; Run `main.py`

1. Open a terminal in the project folder and create or activate a Python virtual environment. The current development environment uses Python 3.9.
2. Install the dependencies with `python -m pip install -e .`.
3. Start the game with `python main.py`.

Use `python main.py --terminal` for terminal rendering. Open **Level editor** from the title screen or run `python -m editor`. On Windows, the launchers in `tools/maintenance/` use `.venv-preview` when it is available.

Gameplay fills the window while retaining grid pixels. **Escape** opens the pause menu. **~** opens the searchable debug level selector, single-step control and editor shortcut.

### Build the game

The release compiler generates Python from official `.timecat` content, builds native modules with Nuitka, and packages the audio. Release builds additionally require Nuitka, cryptography, ffmpeg, and a native compiler toolchain.

```sh
python -m compiler --generate-only --output dist/TimeCat
python -m compiler --output dist/TimeCat
```

The first command generates release sources for inspection; the second builds the distribution. Build outputs are generated locally.

## Editing the art

Artwork, animation, entity properties, and level logic are edited through the native editor and saved in JSON-based `.timecat` files. Reusable definitions live under [`content/entities`](content/entities), with each entity's artwork and helper graphs stored in its own definition. Source music and sound effects live in [`content/audio`](content/audio).

```sh
python -m editor
```

Select an object to edit its properties, open its definition, or use the artwork tools. SVG artwork can be imported through the editor. Press **F1** for the built-in documentation, including the world, node, artwork, and timeline guides.

**Game View** toggles the engine preview. During play, press **~** and choose **Editor**. Editor previews start muted, and **Main menu** returns from editing with an unsaved-changes check.

The application icon's editable source is [`content/branding/icons/timecat.svg`](content/branding/icons/timecat.svg). Rebuild its PNG and Windows ICO exports with `python -m tools.artwork.build_icon`.

## Inside the project

<details>
<summary><strong>Browse the folder guide</strong></summary>

| Folder | Contents |
| :--- | :--- |
| [`engine`](engine) | World mechanics, physics, animation, effects, audio, and recovery |
| [`engine/render`](engine/render) | Shared grid drawing, Pygame presentation, and terminal output |
| [`engine/ui`](engine/ui) | Title screens, game interface, and keyboard input |
| [`content/levels`](content/levels) | Individual `.timecat` levels and shared story definitions |
| [`content/entities`](content/entities) | Actors, puzzle objects, geometry, scenery, effects, and their embedded artwork |
| [`engine/content`](engine/content) | Content loading, graph execution, project data, and asset lookup |
| [`editor`](editor) | Native world, node, artwork, and timeline editor |
| [`content/docs/editor`](content/docs/editor) | Editor guides available in the built-in documentation viewer |
| [`content/audio`](content/audio) | Music and sound effects |
| [`content/branding`](content/branding) | Application icons and presentation artwork |
| [`compiler`](compiler) | Content compilation, native release builds, and audio packaging |
| [`tools`](tools) | Launchers, artwork tools, content audits, formatting, and tests |

</details>

---

<p align="center">
  <a href="https://unlim8ted.com/products/games/TimeCat/">TimeCat &middot; Unlim8ted Studios</a><br>
  <sub>Developed by Unlim8ted Studios. Third-party dependencies retain their own licenses.</sub>
</p>
