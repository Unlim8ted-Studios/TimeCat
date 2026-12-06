"""Screen-space forest camera effects, independent of perspective parallax."""
import math


def shake_offset(game, height):
    if getattr(game, 'preferences', {}).get('reduced_motion', False):
        return 0, 0
    storm = max(0., min(1., getattr(game, 'storm_intensity', 0.)))
    strength = max(0., getattr(game.camera, 'shake_time', 0.))
    if storm < .001 and strength == 0:
        return 0, 0
    t = getattr(game, 'elapsed_time', 0.)
    gust = .7 + .3 * math.sin(t * 1.7) ** 2
    amplitude = min(height * .045, height * (.006 * storm + .018 * storm ** 2) * gust + strength * 1.5)
    x = math.sin(t * 37.1) * .55 + math.sin(t * 71.3 + 1.2) * .3 + math.sin(t * 113.7) * .15
    y = math.sin(t * 43.7 + 2.1) * .55 + math.sin(t * 83.1) * .3 + math.sin(t * 127.3) * .15
    return round(x * amplitude), round(y * amplitude * .75)


def apply_shake(pygame, surface, game):
    """Move the entire composition together; overscan keeps edges covered."""
    dx, dy = shake_offset(game, surface.get_height())
    if not (dx or dy):
        return
    width, height = surface.get_size()
    # Fixed storm overscan prevents the image breathing as the gust varies.
    padding = max(2, math.ceil(height * .05))
    enlarged = pygame.transform.smoothscale(surface, (width + padding * 2, height + padding * 2))
    surface.blit(enlarged, (dx - padding, dy - padding))
