# 绑定后回归：luhua_coat3.fix.blend

| 阶段 | 级别 | 判 | 秒 | 说明 |
| --- | --- | --- | --- | --- |
| splitgate | critical | **FAIL** | 10.1 | 拆件形态：件数/最大件占比/材质/UV |
| bindgate | critical | **OK** | 15.9 | G1–G8：覆盖/死骨/单骨吞权重/边长拉伸/穿透/真实动作参与 |
| weights | advisory | **OK** | 4.8 | 按链摆骨 45° 的权重精确率（只看不该动的没动） |
| audit | advisory | **OK** | 8.0 | 越区距离：顶点离自己主导骨多远（>tol 占比） |
| response | advisory | **OK** | 7.1 | 召回：该跟的骨跟没跟上（OWNER_OFF / RIGID / CLASS_HINT） |
| limits | advisory | **OK** | 7.7 | 动画 clip 关节角合规 |
| playback | advisory | **OK** | 5.9 | clip 是否能正常播放 |
| tpose_shot | advisory | **OK** | 6.5 | 真 T 姿出图 |
| silhouette | critical | **FAIL** | 21.9 | 源 OBJ 截图回归（rest↔源、T↔源、对称） |

总判：**FAIL splitgate silhouette**

### splitgate FAIL
```
[split_gate.py]   9.8s  exit=1
    == 拆分形态门禁 rigcheck-dist/千恋万花-马庭芦花/私服/绑定工作区（tripo-p2.0）/.work/split_parts/luhua_coat3.fix.blend (rev 2) ==
    件数=72 材质=1(记账) UV重叠=0 最大件顶点=22% 最大件面数=23% 无绑定=0
    [INFO] G3m 材质数 1（单图集只记账，不拦）：换皮靠 UV 岛分离
    [ERROR] G4 眼部件不齐（命中 []）：左/右各至少一件
    判词: SPLIT_FAIL
```

### silhouette FAIL
```
scripts disabled for "/home/user/dev/AI-3d-model-library/rigcheck-dist/千恋万花-马庭芦花/私服/绑定工作区（tripo-p2.0）/.work/split_parts/luhua_coat3.fix.blend", skipping 'RIG-Metarig_ui.py'
OBJ import of '马庭芦花-v3.obj' took 159.20 ms
OBJ import of '马庭芦花v3-v1.obj' took 142.22 ms
Blender quit
Failed to open dir (No such file or directory): 
Failed to open dir (No such file or directory):
```
