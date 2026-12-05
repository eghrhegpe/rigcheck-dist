"""单态渲染：把某个形态键设成某个值渲一张，用来逐态核对观感。

跑法：
    blender -b --factory-startup --python face_one.py -- <split.blend> <out.png> <key> <value>
    （key 用 none 表示全部清零）

渲染口径在 `face_render.py`（单源，别在这里抄）；之前两个调用脚本各抄一份，
`view_transform` 就在两边都漏掉，导致配色标定整体偏了一个色阶。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_render  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
blend, out, key, val = argv[0], argv[1], argv[2], float(argv[3])

scene, parts = face_render.setup(blend)
face_render.set_keys(parts, **({} if key == "none" else {key: val}))
face_render.render(scene, out)
print("ONE_OK")
