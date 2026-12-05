import moderngl
import numpy as np
import pygame

# 1. Initialize Pygame & OpenGL Context
pygame.init()
WINDOW_SIZE = (800, 800)
GRID_SIZE = (100, 100)  # Width, Height in cells

pygame.display.set_mode(WINDOW_SIZE, pygame.OPENGL | pygame.DOUBLEBUF)
ctx = moderngl.create_context()

# 2. Define Shaders
vertex_shader = """
#version 330
in vec2 in_vert;
out vec2 v_uv;
void main() {
    v_uv = in_vert * 0.5 + 0.5; // Convert [-1, 1] to [0, 1] UV coordinates
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""

fragment_shader = """
#version 330
uniform usampler2D grid_tex;  // Unsigned integer texture holding cell IDs
uniform ivec2 grid_size;      // Dimensions of the grid
in vec2 v_uv;
out vec4 f_color;

void main() {
    // Flip Y if you want (0,0) at the top-left like standard 2D arrays
    vec2 uv = vec2(v_uv.x, 1.0 - v_uv.y);
    
    // Find integer grid coordinates for this pixel
    ivec2 cell_coord = ivec2(uv * vec2(grid_size));
    
    // Fetch the cell ID directly from the texture (no filtering)
    uint cell_id = texelFetch(grid_tex, cell_coord, 0).r;
    
    // Optional: Calculate local UV inside the cell [0.0 to 1.0] for borders or sprites
    vec2 cell_uv = fract(uv * vec2(grid_size));
    
    // Map cell_id to colors
    if (cell_id == 0u) {
        f_color = vec4(0.1, 0.1, 0.12, 1.0); // Empty / Background
    } else if (cell_id == 1u) {
        f_color = vec4(0.2, 0.7, 0.3, 1.0);  // Wall / Grass
    } else {
        f_color = vec4(0.9, 0.3, 0.2, 1.0);  // Entity / Lava
    }
    
}
"""

prog = ctx.program(vertex_shader=vertex_shader, fragment_shader=fragment_shader)
prog["grid_size"].value = GRID_SIZE

# 3. Create Full-Screen Quad Geometry
vertices = np.array(
    [
        -1.0,
        -1.0,
        1.0,
        -1.0,
        -1.0,
        1.0,
        1.0,
        1.0,
    ],
    dtype="f4",
)
vbo = ctx.buffer(vertices.tobytes())
vao = ctx.simple_vertex_array(prog, vbo, "in_vert")

# 4. Create GPU Texture for Grid Data (1 byte per cell: 'u1' = uint8)
grid_data = np.zeros((GRID_SIZE[1], GRID_SIZE[0]), dtype=np.uint8)
grid_texture = ctx.texture(GRID_SIZE, components=1, dtype="u1")
grid_texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
grid_texture.use(location=0)
prog["grid_tex"].value = 0

# 5. Main Game Loop
clock = pygame.time.Clock()
running = True

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # Example Game Logic: Randomly update cells on CPU via NumPy
    rx = np.random.randint(0, GRID_SIZE[0], size=50)
    ry = np.random.randint(0, GRID_SIZE[1], size=50)
    grid_data[ry, rx] = np.random.choice([1], size=50)

    # Upload updated grid to GPU (extremely fast for 2D arrays)
    grid_texture.write(grid_data.tobytes())

    # Render
    ctx.clear()
    vao.render(moderngl.TRIANGLE_STRIP)
    pygame.display.flip()
    clock.tick(60)

pygame.quit()
