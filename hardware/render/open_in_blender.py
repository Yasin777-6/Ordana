"""Open a Sak render scene in the Blender window with a usable view.

The scenes are modelled in millimetres (the mannequin is ~1800 units tall), so Blender's
default viewport clips them away. This sets a long clip distance, frames the model and
turns on Material Preview shading.

    blender hardware/render/sak_v0_wearable.blend -P hardware/render/open_in_blender.py
"""

import bpy


def setup_views():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            space.clip_start = 1.0
            space.clip_end = 100000.0
            space.shading.type = "MATERIAL"
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=window, area=area, region=region):
                bpy.ops.view3d.view_all(center=False)
    return None  # run once


bpy.app.timers.register(setup_views, first_interval=1.0)
