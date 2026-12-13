"""The situational idle scenes: props and loops for what the person is doing, merged from the scene modules."""
from . import scenes_apps, scenes_media, scenes_time, sprites

SCENES: dict[str, sprites.State] = {}
for _mod in (scenes_media, scenes_apps, scenes_time):
    sprites.PALETTE.update(_mod.PALETTE)
    sprites.ARMS.update(_mod.ARMS)
    SCENES.update(_mod.SCENES)
