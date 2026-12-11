# Browser builds

In the desktop editor, choose **More tools → Export HTML**. Choose an output
`.html` filename, then select **Demo**, **Developer** or **Playtester**. Save any
pending changes before distributing the export. The build button saves open
projects and runs packaging in the background.

Developer builds include **Open level editor** and **Export level changes**.
The latter downloads a ZIP of normal `.timecat` files, including unsaved edits.
Browser saves are local to that browser; download changes regularly to keep a
backup and bring your work back into the desktop project.

Playtester builds are marked as browser demos and offer **Download playtest log**.
Logs describe progress, deaths, timeline/puzzle activity, performance and errors.
Uploads require opt-in and a configured Firebase project; by default logs stay
local. This mode does not expose the editor or community levels.

Each export is one HTML file containing its game assets. Its browser runtime
loads online at startup. Use an HTTP/HTTPS host and allow audio after pressing
Play. The menu explains the browser demo's differences from the full store game.

For command-line build options and Firebase setup, see `docs/compiler/html-export.md`
in the source project.
