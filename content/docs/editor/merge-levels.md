# Merge levels

In World map, select two or more levels using Shift-click or a selection box. Open **More tools ? Merge selected levels**.

Choose the level file/identity and checkpoint to keep, enter the combined name, and click **Merge levels**. Objects remain at their world positions. Wiring, ordinary node graphs, variables and graph functions are combined; an automatic outline is regenerated around the merged content. Removed checkpoint IDs redirect to the kept ID.

The operation saves the combined level and archives original files under `.timecat/merge_backups/`. **More tools ? Undo level merge** restores the originals if the combined file has not subsequently changed. Existing unsaved drafts are included in the merged result and also retained in the backup folder.

Levels with custom module/lifecycle story scripts cannot be automatically merged: the dialog reports this before changing any files. This prevents incompatible callbacks or cutscenes from being silently lost. Ordinary puzzle rooms and their graph wiring can be merged.
