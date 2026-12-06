"""Preserve inspector viewport position across widget reconstruction."""
def offset(container):
    return max(0,-container.scrollable_container.relative_rect.y)

def restore(container,pixels):
    content=container.scrollable_container
    height=content.rect.height
    maximum=max(0,height-container._view_container.rect.height)
    pixels=max(0,min(maximum,round(pixels)))
    bar=container.vert_scroll_bar
    if bar is not None:bar.set_scroll_from_start_percentage(pixels/max(1,height))
    content.set_relative_position((content.relative_rect.x,-pixels))
