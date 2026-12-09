# 绑定后回归：luhua_coat3.fix.blend

| 阶段 | 级别 | 判 | 秒 | 说明 |
| --- | --- | --- | --- | --- |
| splitgate | critical | **OK** | 9.6 | 拆件形态：件数/最大件占比/材质/UV |
| bindgate | critical | **OK** | 15.3 | G1–G8：覆盖/死骨/单骨吞权重/边长拉伸/穿透/真实动作参与 |
| weights | advisory | **OK** | 4.8 | 按链摆骨 45° 的权重精确率（只看不该动的没动） |
| audit | advisory | **OK** | 7.8 | 越区距离：顶点离自己主导骨多远（>tol 占比） |
| response | advisory | **OK** | 7.3 | 召回：该跟的骨跟没跟上（OWNER_OFF / RIGID / CLASS_HINT） |
| limits | advisory | **OK** | 7.7 | 动画 clip 关节角合规 |
| playback | advisory | **OK** | 5.8 | clip 是否能正常播放 |
| tpose_shot | advisory | **OK** | 6.5 | 真 T 姿出图 |
| shot_audit | advisory | **OK** | 0.0 | 出图清单：覆盖/指纹/血缘/机位 |
| silhouette | critical | **FAIL** | 18.3 | 源 OBJ 截图回归（rest↔源、T↔源、对称） |

总判：**FAIL silhouette**

### silhouette FAIL
```
SILHOUETTE rest_iou=0.7002  t_iou=0.7300  sym_t=0.7986  sym_src_t=0.9445
VERDICT FAIL REST_IOU T_IOU SYM_IOU
OUT /home/user/dev/AI-3d-model-library/rigcheck-dist/千恋万花-马庭芦花/私服/绑定工作区（tripo-p2.0）/.work/fixshots/suite7/silhouette/silhouette.json
MANIFEST /home/user/dev/AI-3d-model-library/rigcheck-dist/千恋万花-马庭芦花/私服/绑定工作区（tripo-p2.0）/.work/fixshots/suite7/silhouette/manifest.json
Failed to open dir (No such file or directory): 
Failed to open dir (No such file or directory):
```
