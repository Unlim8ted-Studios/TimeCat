# Polygon solids and tunnel dirt

Select a solid block and enable **Polygon mode**. Drag its vertex handles in the viewport. Double-click an edge to insert a vertex; right-click a vertex to remove it (at least three must remain). The Edit polygon button selects the vertex-editing tool.

Closed polygon blocks use their actual outline for drawing, support surfaces, wall and ceiling collision, and timeline clearance. Concave outlines are supported. Avoid self-crossing edges. Rectangle mode remains available; switching it off preserves the polygon for later reuse.

For a rough tunnel, click **Edit dirt polygon**. This creates an outer envelope around the existing rough passage. Adjust it with the same vertex controls. Dirt and its collision are clipped to that envelope; the procedural opening retains its original position, size, roughness and seed. Editing the outer dirt outline does not move the opening.
