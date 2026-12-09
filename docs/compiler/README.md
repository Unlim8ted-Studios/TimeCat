# Compiler

`compiler/` generates ordinary Python from the authored `.timecat` files under `content/`. `python -m compiler.release --generate-only` stages source without native compilation. Release builds use Nuitka and package authenticated content and audio.

Graph compilation emits shared If continuations once, keeping generated Python and C size proportional to the authored graph. Release entity modules define their own base classes without circular imports from the engine's entity loader.

Native compilation uses one C compiler job and Nuitka's low-memory mode. Modules with more than 200 KB of generated Python compile with `-O1`, and only one large module is compiled at a time. The incremental build fingerprint includes the release pipeline so compiler-setting changes invalidate older binaries. Compiler output is stored under `dist/TimeCat.build/logs/`; out-of-memory failures are identified in the reported error.
