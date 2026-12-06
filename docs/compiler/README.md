# Compiler

`compiler/` generates ordinary Python from the authored `.timecat` files under `content/`. `python -m compiler.release --generate-only` stages source without native compilation. Release builds use Nuitka and package authenticated content and audio.
