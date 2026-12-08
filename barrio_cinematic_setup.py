"""Run INSIDE Blender 5.2, with base_ground(5).blend open.
Adds a 58-second camera sequence based on the actual uploaded village geometry.
Original models, lights, materials and animation actions are retained.
A separate .blend copy is saved beside the current project.
"""
import bpy
import math
import os
import shutil
from mathutils import Vector, Matrix

# Change to False if you want only cameras, with no extra backdrop panels.
ADD_BACKDROP_EXTENSIONS = True
# Change to False to leave the new scene unsaved until you inspect it.
SAVE_NEW_COPY = True
# PNG is recommended: interrupted rendering can be resumed.
# Set to True if you prefer a direct MP4 render instead.
DIRECT_MP4 = False

PREFIX = 'BARRIO_CINE | '
COL_NAME = '99 CINEMATIC CAMERAS'
BACKDROP_NAME = '99 CINEMATIC BACKDROP EXTENSIONS'
scene = bpy.context.scene
source_path = bpy.data.filepath

# Guard against running on the wrong project.
required = ['ROAD_MAIN | flat winding dirt road', 'NIPA2.002', 'church',
            'Object.025', 'Object.027', 'Plane', 'CENTRAL_PLAZA ', 'flame']
missing = [name for name in required if bpy.data.objects.get(name) is None]
if missing:
    raise RuntimeError('Open the uploaded barrio project first. Missing: ' + ', '.join(missing))

# Only remove objects and markers created by an earlier run of THIS script.
for marker in list(scene.timeline_markers):
    if marker.name.startswith(PREFIX):
        scene.timeline_markers.remove(marker)
# Existing camera markers would interrupt the new sequence. Keep their names
# and timing, but unbind them, so the previous camera objects are not deleted.
for marker in scene.timeline_markers:
    if marker.camera is not None:
        marker.camera = None
for name in (COL_NAME, BACKDROP_NAME):
    col = bpy.data.collections.get(name)
    if col:
        for obj in list(col.objects):
            if obj.get('barrio_cinematic_generated'):
                bpy.data.objects.remove(obj, do_unlink=True)
        if not col.objects and not col.children:
            bpy.data.collections.remove(col)

def collection(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    return c

cam_col = collection(COL_NAME)
# Each pose: fraction of shot, camera XYZ, look-at XYZ, focal length in mm.
# Locations are calibrated to the uploaded file's 60 x 60 m mesh bounds.
# The first two flag views are static, allowing the flag itself to move.
shots = [
    ('01 Establishing aerial', 1, 150, [
        (0.0, (57,-60,52), (0,0,2.0), 29),
        (1.0, (52,-55,47), (0,0,2.0), 29),
    ]),
    ('02 Entrance to gazebo', 151, 360, [
        (0.0, (25.0,-25.2,2.45), (0,0,3.1), 27),
        (0.48,(19.0,-18.2,2.45), (0,0,3.1), 27),
        (1.0, (12.2,-8.2,2.6), (0,0,3.2), 27),
    ]),
    ('03 Philippine flag STATIC', 361, 480, [
        (0.0, (19.4,-23.2,8.9), (15.2,-11.8,8.9), 42),
    ]),
    ('04 Bell tower overlooks flag STATIC', 481, 600, [
        (0.0, (18.15,14.65,11.0), (9.1,-9.8,6.2), 36),
    ]),
    ('05 Church bell reveal', 601, 750, [
        (0.0, (16.6,7.0,4.4), (15.3,18.45,6.6), 37),
        (1.0, (16.1,10.2,7.7), (15.3,18.45,8.55), 58),
    ]),
    ('06 River tracking', 751, 930, [
        (0.0, (-5.7,-15.7,2.7), (-20.4,-17.6,0.65), 27),
        (0.5, (-8.1,-13.2,2.7), (-22.0,-16.3,0.65), 27),
        (1.0, (-11.0,-10.7,2.75), (-24.0,-14.8,0.65), 27),
    ]),
    ('07 Bonfire push in', 931, 1080, [
        (0.0, (-15.9,17.9,2.75), (-22.2,22.1,1.05), 33),
        (1.0, (-18.1,19.0,2.3), (-22.2,22.1,0.95), 33),
    ]),
    ('08 Market tracking', 1081, 1230, [
        (0.0, (10.1,-13.6,3.45), (5.8,-23.4,1.4), 27),
        (1.0, (3.8,-14.0,3.15), (5.8,-23.4,1.4), 27),
    ]),
    ('09 Nipa hut right to left', 1231, 1380, [
        (0.0, (13.1,-6.8,2.75), (18.35,1.3,2.3), 35),
        (1.0, (10.3,-3.6,2.85), (18.35,1.3,2.3), 35),
    ]),
    ('10 Gazebo and plaza orbit', 1381, 1530, [
        (0.0, (10.9,-5.0,4.2), (0,0,3.35), 32),
        (0.5, (12.0,0.0,4.2), (0,0,3.35), 32),
        (1.0, (10.9,5.0,4.5), (0,0,3.35), 32),
    ]),
    ('11 Final aerial pullback', 1531, 1740, [
        (0.0, (39,-45,35), (0,0,2.5), 25),
        (1.0, (54,-60,49), (0,0,2.5), 28),
    ]),
]

# Blender's default keyframe interpolation is Bezier. For gentle, continuous
# camera speed, set AUTO_CLAMPED handles explicitly on both legacy and modern
# layered actions. No asset's action is accessed or modified.
def smooth_keys(owner):
    ad = getattr(owner, 'animation_data', None)
    act = getattr(ad, 'action', None)
    if not act:
        return
    curves = []
    try:
        curves.extend(act.fcurves)
    except (AttributeError, RuntimeError):
        pass
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    curves.extend(bag.fcurves)
    except (AttributeError, RuntimeError):
        pass
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = 'BEZIER'
            k.handle_left_type = 'AUTO_CLAMPED'
            k.handle_right_type = 'AUTO_CLAMPED'

cameras = []
for name, first, last, poses in shots:
    data = bpy.data.cameras.new(PREFIX + name)
    data.type = 'PERSP'
    data.sensor_width = 36
    data.sensor_fit = 'HORIZONTAL'
    data.clip_start = 0.05
    data.clip_end = 500.0
    data.dof.use_dof = False  # keep the school project's objects readable
    data.passepartout_alpha = 1.0
    cam = bpy.data.objects.new(PREFIX + name, data)
    cam_col.objects.link(cam)
    cam['barrio_cinematic_generated'] = True
    cam['shot_start'] = first
    cam['shot_end'] = last
    cam.rotation_mode = 'XYZ'
    previous = None
    for fraction, xyz, target, lens in poses:
        frame = round(first + fraction * (last - first))
        cam.location = xyz
        orientation = (Vector(target) - Vector(xyz)).to_track_quat('-Z', 'Y')
        rot = orientation.to_euler('XYZ', previous) if previous is not None else orientation.to_euler('XYZ')
        cam.rotation_euler = rot
        previous = rot.copy()
        data.lens = lens
        if len(poses) > 1:
            cam.keyframe_insert(data_path='location', frame=frame, group='Camera movement')
            cam.keyframe_insert(data_path='rotation_euler', frame=frame, group='Camera movement')
            data.keyframe_insert(data_path='lens', frame=frame)
    smooth_keys(cam)
    smooth_keys(data)
    marker = scene.timeline_markers.new(PREFIX + name, frame=first)
    marker.camera = cam
    cameras.append(cam)

# The source file has mountain image planes only at Y+ and X-.
# Add two removable copies for the reverse angles, using a transparent shader
# for shadow rays. Only the south/east-facing interior shots need them.
# They remain out of the aerial shots so they do not obscure the whole village.
if ADD_BACKDROP_EXTENSIONS:
    back_col = collection(BACKDROP_NAME)
    def shadowless(mat):
        if mat is None or not mat.use_nodes:
            return mat
        new = mat.copy()
        new.name = PREFIX + 'No-shadow mountain | ' + mat.name
        nt = new.node_tree
        outputs = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output]
        if outputs and outputs[0].inputs['Surface'].is_linked:
            out = outputs[0]
            old = out.inputs['Surface'].links[0].from_socket
            light = nt.nodes.new('ShaderNodeLightPath')
            trans = nt.nodes.new('ShaderNodeBsdfTransparent')
            mix = nt.nodes.new('ShaderNodeMixShader')
            nt.links.new(light.outputs['Is Shadow Ray'], mix.inputs[0])
            nt.links.new(old, mix.inputs[1])
            nt.links.new(trans.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], out.inputs['Surface'])
            if hasattr(new, 'surface_render_method'):
                new.surface_render_method = 'DITHERED'
            if hasattr(new, 'use_transparent_shadow'):
                new.use_transparent_shadow = True
        return new

    for original_name, name, shot_numbers in [
        ('Plane.001', 'South mountain extension', {4,8}),
        ('Plane.002', 'East mountain extension', {4,8,9}),
    ]:
        original = bpy.data.objects.get(original_name)
        if original is None or original.type != 'MESH':
            print('WARNING: Missing backdrop', original_name)
            continue
        obj = bpy.data.objects.new(PREFIX + name, original.data.copy())
        back_col.objects.link(obj)
        obj['barrio_cinematic_generated'] = True
        # Rotate the existing plane about the world origin, retaining its UVs.
        obj.matrix_world = Matrix.Rotation(math.pi, 4, 'Z') @ original.matrix_world
        if original_name == 'Plane.001':
            obj.location.y = -30.4
            obj.location.x = 0.0
        else:
            obj.location.x = 30.4
            obj.location.y = 0.0
        obj.scale.x *= 1.055  # small overlap at the corners
        if hasattr(obj, 'visible_shadow'):
            obj.visible_shadow = False
        for slot in obj.material_slots:
            slot.material = shadowless(slot.material)
        for i, (_, first, last, _) in enumerate(shots, 1):
            hidden = i not in shot_numbers
            obj.hide_render = hidden
            obj.keyframe_insert(data_path='hide_render', frame=first)
            try:
                obj.hide_viewport = hidden
                obj.keyframe_insert(data_path='hide_viewport', frame=first)
            except (TypeError, RuntimeError):
                obj.hide_viewport = False
        # Boolean visibility keys are discrete in Blender.

# Output settings. Keep the existing renderer/lighting configuration intact.
scene.frame_start = 1
scene.frame_end = 1740
scene.frame_step = 1
scene.use_preview_range = False
scene.render.fps = 30
scene.render.fps_base = 1.0
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.pixel_aspect_x = 1
scene.render.pixel_aspect_y = 1
scene.render.use_file_extension = True
scene.render.film_transparent = False
# Avoid an unrelated existing VSE strip overriding the actual camera render.
scene.render.use_sequencer = False
image = scene.render.image_settings
if DIRECT_MP4:
    if hasattr(image, 'media_type'):
        image.media_type = 'VIDEO'
    else:
        image.file_format = 'FFMPEG'
    scene.render.ffmpeg.format = 'MPEG4'
    scene.render.ffmpeg.codec = 'H264'
    scene.render.ffmpeg.constant_rate_factor = 'HIGH'
    scene.render.filepath = '//Barrio_Cinematic.mp4'
else:
    if hasattr(image, 'media_type'):
        image.media_type = 'IMAGE'
    image.file_format = 'PNG'
    image.color_mode = 'RGB'
    scene.render.filepath = '//Barrio_Frames/frame_'
    scene.render.use_overwrite = False

# Open the project on the first camera. Do not modify or rebake original caches.
scene.camera = cameras[0]
scene.frame_set(1)
scene.camera = cameras[0]
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            space = area.spaces.active
            space.region_3d.view_perspective = 'CAMERA'
            space.overlay.show_overlays = False
            space.region_3d.view_camera_zoom = 0
            space.lock_camera = False

# Store a shot reference in the project itself.
text = bpy.data.texts.get('BARRIO - Shot List and Render Notes') or bpy.data.texts.new('BARRIO - Shot List and Render Notes')
text.clear()
text.write('BARRIO CINEMATIC | 58 seconds | 30 FPS | 1920 x 1080\n\n')
for name, start, end, _ in shots:
    text.write(f'{start:04d}-{end:04d} | {name}\n')
text.write('\nPreview each camera and test render before rendering all frames.\n'
           'Flag shots end at frame 600. Existing animation/cache data is not retimed.\n'
           'New backdrop extensions are separate and can be disabled.\n'
           'Render output defaults to PNG sequence for crash recovery.\n')
# Pack resources when possible; report unavailable images rather than inventing them.
try:
    bpy.ops.file.pack_all()
except RuntimeError as exc:
    print('WARNING: Pack Resources:', exc)
for im in bpy.data.images:
    if im.source == 'FILE' and not im.packed_file and not os.path.isfile(bpy.path.abspath(im.filepath)):
        print('WARNING: Missing external image:', im.name, im.filepath)

if SAVE_NEW_COPY and source_path:
    directory = os.path.dirname(source_path)
    stem = 'Barrio_Cinematic'
    output = os.path.join(directory, stem + '.blend')
    n = 2
    while os.path.exists(output):
        output = os.path.join(directory, f'{stem}_{n}.blend')
        n += 1
    # Preserve default disk-cache folders if they exist beside the original.
    original_cache = os.path.join(directory, 'blendcache_' + os.path.splitext(os.path.basename(source_path))[0])
    new_cache = os.path.join(directory, 'blendcache_' + os.path.splitext(os.path.basename(output))[0])
    if os.path.isdir(original_cache) and not os.path.exists(new_cache):
        try:
            shutil.copytree(original_cache, new_cache)
        except OSError as exc:
            print('WARNING: Could not copy disk cache:', exc)
    bpy.ops.wm.save_as_mainfile(filepath=output, relative_remap=True)
    print('SAVED:', output)

print('DONE: 11 cameras | 1740 frames | 58 seconds | 30 FPS')
print('Go to Layout, Numpad 0, and play or scrub the timeline. Test before Ctrl+F12.')
