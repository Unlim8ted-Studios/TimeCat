# Projects and publishing

## Content files

TimeCat uses editable JSON-based `.timecat` files for levels and custom entity definitions. A level contains terrain, placements, era-specific configuration, node graphs, timelines, dialogue, references and editor metadata. Entity definitions contain behavior, artwork, animation, properties and reusable graphs.

The editor handles the file format. You do not need to edit JSON manually. Keep referenced assets alongside the project using the project's asset organization, and use the editor's asset selectors to maintain valid references.

```text
Project/
├── levels/
│   ├── level1.timecat
│   └── level2.timecat
├── entities/
│   ├── custom_door.timecat
│   └── custom_enemy.timecat
└── audio/
```

## Identity and versioning

Stable IDs identify entities, node groups, timeline events, tracks and keyframes. Names can change without changing references. Duplicated items receive new IDs, and references within duplicated selections are remapped. Validation detects duplicates, missing targets, incompatible sockets and malformed content.

Keep backups before updating older projects or changing shared definitions. Reopen a saved project to verify that it contains the required levels and assets.

## Community projects

Community content runs through the restricted visual graph runtime. Use supported nodes, public entity sockets and validated assets. Arbitrary Python, native libraries, operating-system access and unrestricted file or network access are not supported. Runtime limits protect the game from unbounded loops, event chains, memory use and excessive entities or effects.

Official entities can be used through exposed properties and sockets, but their protected internal graphs are not available for editing in the distributed player editor. Use editable examples to learn or create independent custom definitions.

## Prepare a project for sharing

- Validate every level and entity graph.
- Check references and required assets.
- Test spawning, checkpoint recovery and transitions.
- Test both eras and every timeline, including dialogue waits and skip paths.
- Test without depending on unrelated private projects or official story-specific objects.
- Include a short description, controls and any content requirements.
- Share editable community content, not compiled official modules.

## Official release builds (developers)

Official content is authored with the same visual editor and generated into engine-compatible Python before obfuscation and Nuitka native compilation. Community content remains editable and executes through the restricted runtime. The compiled release uses `entities.tcat`, individual `levelN.tcat` modules and an encrypted `audio.tcat` archive; these are not substitutes for editable source projects.
