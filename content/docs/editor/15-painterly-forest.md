# Future artwork studies

The playable game uses its normal grid renderer and original house. The experimental full-resolution forest and house work is kept separately in `art_studies/` and is not placed in the official campaign or entity palette.

Run the study independently:

```text
python -m pip install -r art_studies/requirements.txt
python -m art_studies.forest --view
```

The study has its own shaders, procedural reference renderer and authored style files. It never changes game collision geometry. Its CPU reference is available with `--cpu`, but is considerably slower than the GPU version.

See `art_studies/README.md` for the layout and export commands. Fan and other gameplay entities remain in the normal editor.
