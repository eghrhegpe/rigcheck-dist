"""面部形态键演示：渲染中性/半闭/闭眼/张嘴/微笑/圆口。

跑法：
    blender -b --factory-startup --python face_states.py -- <split.blend> <outdir>

渲染口径在 `face_render.py`（单源）。**每态必须先清零再设值**，否则上一态的键值会带过来，
渲出来的"圆口"其实是"圆口 + 上一步的 blink_half"，眼睛白一片，看着像卡片坏了。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_render  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
blend, outdir = argv[0], argv[1]
os.makedirs(outdir, exist_ok=True)

STATES = {
    "face_neutral": {},
    "face_half": {"blink_half": 1.0},
    "face_blink": {"blink": 1.0},
    "face_open": {"open": 1.0},
    "face_smile": {"smile": 1.0},
    "face_o": {"o": 1.0},
}

scene, parts = face_render.setup(blend)
for name, kw in STATES.items():
    face_render.set_keys(parts, **kw)
    face_render.render(scene, os.path.join(outdir, name + ".png"))
print("FACEDEMO_OK")
