## 5.0.5（2026-12-26 · 完全开源正式版）

- **完全开源（GPL-3.0-or-later）**：彻底移除防改损毁模块（`mmt_integrity.py` / `mmt_damage.py` / `integrity.json`）、本机 ID 隐形盲水印（`mmt_watermark.py`）与远程强制锁版模块（`mmt_update.py`）；`LICENSE` 转为纯标准 GNU GPL v3（移除附加条款）；同步更新全套三语手册、公开工具链与 Issue 模板；保留打开旧 `.blend` 工程自动清理遗留损毁节点与老版水印的温和兼容。
- **经典卡渲 v10 升级**：纯平无渐变阴影（默认柔化 `0.0`）+ 高清真实几何自投影 + 二阶硬切深褶皱；新增硬切赛璐珞逆光细边（`mmt_cel_rim=True`, `0.55`）、金属/金饰漫画硬切反光块（`mmt_metal_cel=True`, `0.80`）、宝石与神之眼真 HDR 发光（`mmt_gem_glow=True`, `0.90`）；新增头发天使环高度实时滑条（`mmt_hair_highlight_height`, `-0.30..+0.30`）与白发冰晶边；脸部描边倍率收细为 `FACE_EDGE_SCALE = 0.55`。
- **面部 SDF 制作器（Face SDF Studio）整合**：集成 `mmt_face_sdf_studio.py`，支持一键 9 角度高速烘焙、无损 16-bit PNG / EXR 贴图导出与外部 SDF 贴图导入。
- **终末地 1:1 独立渲染管线优化**：新增/完善独立 `EF_Shader_*` 工业 PBR+NPR 管线与一键风格热切，修复毛皮/蕾丝镂空（`DITHERED`）、发丝 AO 与高饱和布料金属着色。
- **Cycles 卡渲 1:1 对齐**：补齐全部 v10 特性与曝光对齐（零 `ShaderToRGB`），修复引擎切换 Face SDF 端口索引误绑、回切 EEVEE 误覆盖与共面 `*+` 叠层穿帮。

## 4.3.6（2026-12-20）

- **终末地 1:1（`ENDFIELD`）风格预设**：新增 `mmt_endfield.py` 零外部贴图软高调着色阶段（`MMT_Sub_Endfield` / `MMT_Endfield_Stage`），按材质名分类（face/skin/hair/cloth/tights/eye/other）走独立色调曲线：肤色暖阴影 + 菲涅耳假 SSS、蜂蜜金发顶光丝带、白/青/金/暗四路布料 HSV 分色、丝袜暖透光与中轴高光、眼部增彩、全局暖 Rim 与饱和度分级；材质树挂 `mmt_ef_kind` / `mmt_ef_kindb` 两路 RGB 分类标志。`ensure_stage(enabled)` 采用接线式开关（切换预设时 Main Shading 在终末地阶段与 Genshin 1:1 Studio 间重接），其余预设保持像素级 passthrough；`__init__.py` 预设列表新增「Endfield 1:1 (终末地)」，`mmt_shading.apply_style_preset` 与 `mmt_materials.apply_preset` 已接入；`tests/test_endfield_style.py` 覆盖注册/分类/挂线/切换。佩丽卡实机渲染与逆向说明见 `docs/endfield-style.md`。

- **ENDFIELD 逐版校准与 NXF Blender 5.3 验证**：以 3840×2560 三视图为目标逐版对照，三视图对齐 MAE front 13.40 / side 16.07 / back 14.20；`tests/test_endfield_style.py` 64 项在 Blender 4.5.13、5.3 与 NXF 5.3 全部通过；插件已安装到 NXF Blender 5.3（`Blender\5.3\scripts\addons\MikuMikuToon`）；`MikuMikuToonData/integrity.json` 按 4.3.6 重算（25 个文件）。

## 4.3.5（2026-12-18）

- **眼透（See Through）黑脸与泛白过曝修复**：`mmt_names.py` 新增腮红/红晕叠层提示 `BLUSH_HINTS`（照れ/てれ/赤面/脸红/腮红/blush/cheek 等），`照れ` 这类半透明叠层不再被误判为脸/眼材质——旧档重按眼透时自动恢复 `BLENDED`、清掉误写的 `MMT_FaceMask` AOV 与前后门控，面部不再被 AOV 染黑；`mmt_seethrough.py` 新增 `_unfeed_glow_emission()`，`rewire_plain()` 与 `tidy_output()` 收尾时断开接到 `MikuMikuToon_Glow` `Emission` 口的非法连线（渲染层整图或眼透组输出）并归黑，眼透开启后画面不再整幅冲白过曝，合法 Glow Source 不受影响。
- **眼球泛白（白内障）修复**：`mmt_util.py` 新增 `_sphere_node_usable()`，`sphere_stage()` 不再为被 `repair_textures` 静音或缺图的球面贴图节点建立 ADD 级（Blender 对静音 `TexImage` 的 `Color` 恒回白，会把虹膜冲成灰白）；`mmt_seethrough.py` 新增 `_usable_texture()` 并重写 `first_texture()`，眼透 `EyeColour` AOV 优先取可用的 `mmt_base_tex` 底色贴图。
- 完整性清单 `MikuMikuToonData/integrity.json` 按 4.3.5 重新生成。

## 4.3.4（更新至 2026-12-15）

- **零外部贴图 1:1 原神 Festivity 风格预设（`GENSHIN_1TO1`）与白棚舞台**：`mmt_shading.py` 新增 `SUB_STUDIO_PBR`（`MMT_Studio_PBR_Stage`）零外部贴图、零 AO 的 Linear-RGB Festivity 1:1 管线（4-Row Shadow Ramp、像素级金饰 HSV 检测与相机空间 3 段 MetalMap、双层金属高光、弧形头发天使环、清脆菲涅耳轮廓光与多灯染色），默认 `GENSHIN_CEL` 保持零开销直通；`mmt_cycles.py` 同步接入混合阶段；`mmt_edge.py` 新增零贴图 Festivity 彩色描边；`__init__.py` 与 `mmt_glow.py` 新增风格预设滑杆、一键白棚舞台（修复地板远景地平线缝）及 `Genshin 1:1 Glow` 预设。
- **角色皮肤/头发分类精度修复**：`mmt_names.py` 将 `HAIR_SKIP_HINTS` 裸词 `"fur"` 改为词边界正则 `r"(?<![a-z])fur(?![a-z])"`，修复 `Furina Hair` 被误判为皮肤/非头发；`mmt_shading.py` 新增 `_image_looks_like_skin` 守卫并改用 `Shadow Warmth` 区间精确识别头发。
- **1:1 原神级面部 SDF 重构**：替换为 1024×1024 Float32（Cubic 采样）四层 Catmull-Rom + PCHIP 解析样条场，结合颅心圆柱投影、含 `白目` 下眼睑的自适应标定与 `(1 - cos θ)/2` ↔ `acos(dot)/π` 精确双射；`FACE_SDF_HALF = 0.0012` 硬过渡边缘锐利干净。
- **极简模块化节点组与排版**：`MikuMikuToon_Shading` 顶层精简为 10 节点 / 8 个带标题色框的子节点组，支持旧 `.blend` 无损原地升级；同步整理 `MikuMikuToon_Glow`、`MMT_SeeThrough_Beauty`、`MikuMikuToon_Cycles_Toon` 与 5 列材质自动排版。
- **面部 SDF 零卡顿旋转/动作同步**：新增 `VIEW_LAYER` `world["mmt_live_head_fwd"]` 与 `OBJECT→WORLD` GPU 变换，物体旋转零写入，单角色骨骼/动作/MikuMikuRig/Rigify（含按脸部权重识别 `DEF-spine.006`）仅写 World uniform、绝不触发网格重评估。
- **光照强度控制阴影深浅与无光消假影（EEVEE Next & Cycles）**：新增 `mmt_live_shadow_p`，无光源/全隐藏/零能量时零假方向阴影；弱光保留饱满阴影、强光随照度平滑渐隐；新增「阴影随光照强弱与色相变化」（`mmt_shadow_follow_light`）开关。
- **光源颜色联动阴影与泛光染色**：`_shadow_tint_from_light` 在 HSV 空间按加权光源色相自然染色阴影与 SSS 过渡带（白光精确 `(1,1,1)` 恒等）；`sync_glow_light_color` 与 `apply_cycles_glow_tint` 驱动泛光色调（Blender 5.3 Cycles 直写 Glare `Tint`，Blender 4.5 回退 `MMT_GLOW_cycles_tint`）且不篡改用户调色盘，新增「泛光随光源颜色变化」（`mmt_glow_follow_light`）开关。
- **极速实例描边与热路径优化**：新增 `MMT_Fast_Outline`（`mmt_outline_fast`，Geometry Nodes 实例壳）；`_scene_lights` / `_subject_center` / `_face_sdf_meshes` / `_head_bone` / `_stored_head` 改用 0.5s TTL `_main_token` 直接对象缓存，1319 物体场景下 `watch_frame_post` 降至 `0.2987–0.4765 ms/帧`，GUI 拖灯快路径 `0.0666–0.1227 ms/次`。
- **材质/贴图自动识别与叠加层修复**：补全 `前鬓`/`鬓`/`后鬓`/`侧发`/`mmd_edge.*` 识别、多脸材质扫描与贴图名二级兜底，修复 `mmt_names.py` 正则 `SyntaxWarning`；`+`/`＋` 结尾叠加层（如 `颜+`）在眼透与还原时保持 `BLENDED` 防止黑膜。

## 4.3.3

- **实时多光源零重编译**：主/补光方向、颜色与权重改为 `ShaderNodeAttribute(VIEW_LAYER)` GPU Uniform 驱动，支持最多 3 路动态光源排序聚合，拖动光源不再触发 EEVEE Next 着色器重编译。
- **一键卡渲集成面部 SDF 与身体联动**：一键卡渲默认开启卡通阴影、脸部阴影并将柔化设为 `0`，自动烘焙 1024×1024 Float32 面部 SDF 并与身体共用 `L - Geometry.Position`。
- **原神分材质阴影色与描边/眼透全修复**：默认冷天蓝紫阴影色 + `Shadow Warmth` 肤色暖桃带；`drop_disabled_edges()` 禁用槽转 `mmd_edge.__hidden__`；`thin_sheet()` 结合 `has_closed_slot()` 保护全双面模型；眼透 `Face Hair Gate`、`1 - Backfacing` 与前发独立描边拆出；泛光软膝防泛白。

## 4.3.2

- **面部 SDF 改为 9 角度分段欧氏 EDT 阈值图**：纯 NumPy Felzenszwalb–Huttenlocher EDT 烘焙 R/G 双通道阈值图，支持 `acos(dot)/π` 阈值与头骨局部位移 `mmt_head_local_front`；用 `ShaderNodeCombineXYZ` 修复负分量被截断导致的反向问题。
- **描边恢复**：取消双面开口即清零的误伤规则，改为按材质槽权重最大合并并保护薄片壳厚（0.75 倍）。

## 4.3.1

- **描边与 EEVEE Next 属性修复**：跳过禁用/零权重/半透明贴花描边并共享 `mmd_edge.__hidden__`；可见描边开启背面剔除且不投射阴影；Geometry Nodes 剔除零权重重合面。
- **面部 SDF 方向与观感修正**：修复 `ShaderNodeRGB` 负分量截断根因与头骨静置前向校核，收敛 `FACE_SDF_HALF`。

## 4.3.0

- **免 UV 对称面部 SDF 烘焙与双引擎端口**：首次引入纯 NumPy 512×512 R/G 双通道面部 SDF 烘焙、`Face SDF` / `Use Face SDF` / `Head Forward` / `Head Right` 兼容端口及头骨方向实时同步。

## 3.3.0

- **Cycles 支持**：新增 `MikuMikuToon_Cycles_Toon` 着色组（不用 Shader to RGB / Diffuse，全部节点 Cycles 合法），
  引擎为 Cycles 时一键卡渲自动使用该组；打开文件时也会自动 retarget 已卡的材质。
- 面板 Shadow 区新增 **Cycles Toon** 开关（可在 EEVEE 下预先切到 Cycles 组；切回 EEVEE 时关掉即回原组）。

## 3.0.0

- 卡通阴影改为三段平涂：暗部 / 自动中间色 / 亮部，两处边界各自柔化，柔化 0 时为硬边
- 阴影由「灯位置 − 像素位置」的 N·L 驱动；太阳按方向 × 500 视作位置；World 不再影响阴影；方向缓存，不变不写节点
- Shadow Softness 改为 0..1 滑块，实际过渡半宽最大 0.05；两条边界间隔固定 0.16
- Shadow Color 与 Shadow Lit Color 并排，中间色自动取平均值（移除手动 Shadow Mid Color）
- 眼睛/白目/目光/口舌/齿等材质永不参与阴影；新增脸部阴影开关（默认关）
- 泛光：开 Shadow Toon 时颜色自动跟随阴影中间色，关时用手动 Glow Colour；默认泛光亮度 0.12 → 0.5
- 性能：不再强制开启 EEVEE 光追与降噪；灯方向不变时跳过写入
- 移除 Shadow Ramp 图像属性（未使用）与「阴影跟随光源颜色」开关

## 2.5.18

- 新增：Shadow Toon（EEVEE 的光照/阴影影响卡通色，默认关；仅 EEVEE，需开合成器；亮度阈值硬切，无渐变；阴影颜色可调）
- 移除：旧的「投影阴影」（mmt_shadow.py、合成器轮廓带、3 个场景属性、2 个操作符及其钩子）
- 基线回到 2.5.17；清单重新生成（18 文件）

## 2.5.17

- 维护版本：代码与 2.5.16 一致，仅递增版本号并重新打包（用于 5.2 / 4.5 / XF 4.5 重新安装验证）

## 2.5.16

- 眼透回退到 2.5.5 之前的实现（头发 BLENDED，眼睛能穿透刘海）；移除 2.5.15 的眼片通道

## 2.5.15

- 新增：可选「精确眼透过刘海」——眼睛单独渲一个视图层，头发保持实心也能透出眼睛（默认关，开启后多渲一遍）

## 2.5.14

- 中文补全：泛光阈值 / 泛光亮度 / 隐藏表情脸层
- 泛光阈值移到亮度旁边，共用一行说明

## 2.5.13

- 修复：Glow Brightness 改为直接驱动泛光节点，拉高不再变暗
- 调整：泛光默认强度 0.30 → 0.12

## 2.5.12

- 泛光改为取整张画面（不再只取 Emit 通道），所有贴图/材质都能参与；默认阈值 0.55、强度 0.30
- 新增实验性开关：隐藏表情脸层（颜2/颜3/颜4）

## 2.5.11

- 新增：面板「泛光设置」里可直接调 Glow Threshold（默认 0.95），降阈值可让身体/服饰参与泛光

## 2.5.10

- 撤销 2.5.9 的眼睛合图（方案 2），行为回到 2.5.8；瞳孔层序问题暂不处理

## 2.5.9

- 修复：瞳孔/虹膜消失——把眼部多层贴图按 UV 与材质槽位顺序合成一张 1024² 眼睛贴图（方案 2）

## 2.5.8

- 撤销 2.5.7 的眼睛叠加层深度偏移（虹膜会浮起/错位），相关代码与面板滑杆一并移除

## 2.5.7

- 修复：瞳孔/虹膜叠加层被眼白盖住（给眼睛叠加材质加几何节点深度偏移，默认按模型高度自动取值）

## 2.5.6

- 修复：单面材质（披肩裙内侧等）背面剔除被强制关闭导致里层翻到外层；现按 PMX 的双面标记处理

## 2.5.5

- 修复：头发不参与泛光（混合模式不写 Emission），亮起来会透出身体的光；贴图无真透明时改用不透明渲染，头发自身参与泛光并遮挡后方

## 2.5.4

- 修复：开启眼透后头发变黑（眼透模块回退到 2.4.29 原始实现）
- 移除试验项「阴影覆盖：仅脸部 / 全身」（依赖被回退的遮罩）

## 2.5.3

- 移除 Real Shadow Shading（EEVEE 真阴影 + 卡通量化）整块功能
- 修复：贴图只是带 alpha 通道（实际全不透明）就把材质变成半透明的问题（饰 / 发等）

## 2.5.2

- 新增 `Real Shadow Shading`：场景灯与真实阴影驱动卡渲分带（裙子遮住的腿会变暗，随姿势和光向变化）

## 2.4.29
- fixed the panel crash `NameError: PROP_BRIGHT` and the `draw_section(flat=...)` mismatch
- eye-through / glow / outline sections now contain all of their settings

## 2.4.28
- common area reduced to eye-through, glow and outline settings; everything else moved into the collapsible advanced area
- glow brightness/colour and eye-through apply while dragging; only outline thickness needs Apply

## 2.4.27
- panel rewritten into three steps: one-click, three common sliders (with Apply Look), and a collapsed Advanced area
- every new label translated (zh_HANS / zh_HANT); the forced signature stays invisible to the UI

## 2.4.22

## 2.4.26

- 删除面板中的签名区、「校验签名」与「清除旧署名」按钮及相关算子，界面不再暴露任何水印控件。
- 签名行为不变：渲染结束自动写入（PNG 三层 / 视频两层）。

## 2.4.25

- 视频输出（MP4/MKV/MOV/WebM/AVI）同样强制写入签名：容器元数据 + 自适应方格帧层，H.264 压缩后可解。
- 缺少 ffmpeg 时写 `*.mmt.sig` 旁车文件并提示，不会静默跳过。
- 「校验签名」同时支持静帧与视频。

## 2.4.24

- 内置不可关闭的隐形水印：PNG 元数据 + 亮度 DCT-QIM + DWT 结构层，渲染后自动写入。
- 面板新增只读的「校验签名」按钮与锁定说明；水印无任何开关或配置项。
- 实测合成 PSNR 约 39.9 dB，PNG 与 JPEG q85 下两层均可解码。

## 2.4.23

- 去掉源码里所有注释与 docstring（1286 行），逻辑与 2.4.22 一致。


- 面板新增「Clear Old Credit Stamp」按钮：清除 2.1.0 及更早版本烧进画面的署名水印（`render.use_stamp` + `stamp_note_text`），逐场景处理，只删插件自己写的那一句。
- `mmt_compat.repair_engine()`：老工程里失效的引擎名（`BLENDER_EEVEE` / `BLENDER_EEVEE_NEXT`）在一键卡渲时自动换成当前版本可用的 EEVEE。
- 旧着色节点组材质（只剩 `MikuMikuToon_Shading` 一层、无 `mmd_material`/Principled）识别仍关闭（`LEGACY_GROUP_SUPPORT = False`），避免升级后发黑。

## 2.4.21

- 眼透：材质名改成「精确名 + 关键词模糊匹配」，非原神 / 绝区零 / 魔改包（`Eyes`、`HairA`、`后发`、`睫眉` 这类命名）也能认出来。
- 眼透：新增 `Force opaque eyes`（强制不透明眼睛）选项——有些包的眼睛材质是混合模式，EEVEE 不给混合表面写遮罩，效果看起来像没反应；打开它并点 `Re-apply Eyes` 即可修复。面板里带说明。

## 2.4.20

- 面板改版：分成「一键卡渲」（一个按钮做卡渲 + 描边 + 眼透 + 泛光）与「微调」（卡通渲染 / 描边 / 投射阴影 / 眼透 / 泛光）。
- 原「进阶设置」的反差、加法球面、细节法线、目影移入「卡通渲染」子区，默认可见。
- 新增算子 `mikumikutoon.start_all`；新文案补进简繁中文翻译表。功能与 2.4.19 一致。

## 2.4.19 — 2026-10-29

* 修「界面全英文」：补上 `zh_HANT`（繁体中文）翻译表；注册时若语言是中文但界面翻译开关关着就自动打开；补全 2.4.15 之后新增文案（泛光/眼透/位移等）的中文。
* 把两处误写在源码里的中文字符串改回英文（属性描述、眼透标题），保持「英文原文 + 翻译表」的规则。

## 2.4.18 — 2026-10-29

* 泛光「颜色明度 ⇄ 亮度」从 Rec.709 感知亮度改为 HSV 的 V：换色相不再改亮度，改亮度不再偏色。

## 2.4.17 — 2026-10-29

* 泛光输出同时接到 `Composite` 与 `Viewer`（预览器不再看到泛光之前的画面），拆掉时光复原。
* 面板新增 `Live Preview`（与眼透同一套 `apply_live_preview`，只影响视图）。
* 泛光颜色明度与泛光亮度双向联动（改颜色⇒亮度变它的 Rec.709 亮度；改亮度⇒按比例缩放颜色）。

## 2.4.16 — 2026-10-29

* 泛光新增独立的 `Glow colour` / `Glow brightness`（`Brightness = 0` 时画面逐位不变）。
* 面板 `Glow` 板块下新增 `Glow colour / brightness` 两个控件。
* 自动清理 2.4.16 早期试验残留的 `MMT_GLOW_source` 节点 / `MMT_GlowSource` AOV，并还原材质混合模式。

# 更新记录

## 2.4.15 —— 性能续（再削一层等待）

> 作者要求「再依据 2.4.14 优化性能」。只动后台开销：功能、界面、默认值、渲染观感与 2.4.14 一致。
> 三语说明：`RELEASE-2.4.15.md` ｜ EN ｜
> 日本語

* `mmt_edge.py`：`_weight_group()` 改 numpy 批量展开 + 分桶（`np.repeat` / `np.unique(return_inverse=True)`），
  语义与 mmd_tools「倒序面序、先到先得」一致 —— **448 ms → 189 ms**；`edge_material()` 增加按颜色共享
  （33 材质只有 4 种描边色），`create()` **440 ms → 383 ms**，源材质记 `mmt_edge_mat`。
* `mmt_materials.py`：`drop_disabled_edges()` 同样 numpy 化 —— **112 ms → 35 ms**；`apply_edge_preview`
  先读 `mat["mmt_edge_mat"]` 再退回名字前缀。
* `mmt_materials.py::auto_exposure`：按超标比例一次跳到目标亮度、最多复测一次，并按
  「亮度 + 相机 + 灯光」把结论记进 `scene["mmt_exposure_stamp"]` 复用 —— 连点两次 `one_click`
  **2403 ms → 209 ms**。
* `mmt_glow.py`：曝光测量 `EXPOSURE_MEASURE_RES = 128` / `EXPOSURE_MEASURE_SAMPLES = 4`（原 192/8）。

## 2.4.14 —— 纯性能版（功能/界面/观感不变）

> 作者要求「优化插件代码，优化性能让性能更好」。这一版只动后台开销：完整性校验、看门狗、
> 链检查各自加了缓存或降频，出图前的 `before_render` 与空闲时的 0.25 s 一拍都明显变快。
> 三语说明：`RELEASE-2.4.14.md` ｜ EN ｜
> 日本語

* `mmt_integrity.py`：`tracked()` 按 (root, 目录 mtime) 记住顶层 `.py` 名单，`load_manifest()` 按
  (路径, mtime) 记住解析结果，`verify()` 再加一层「清单 + 文件指纹都没变就直接返回上次结论」——
  单次校验 **2.690 ms → 0.929 ms**。
* `mmt_shadow.py`：`key_light()` 与 `scene_centre()` 按场景缓存 1 秒（挑主光/算包围盒都要遍历全场
  对象）；`fingerprint()` 同一拍里只挑一次主光；`_links_match()` 从「每条线扫全表」改成一次遍历 +
  集合查找（node name + socket identifier）——`watchdog_tick()` **3.248 ms → 0.679 ms**，
  `sync()` **1.310 ms → 0.077 ms**。
* `__init__.py`：看门狗里链检查（relink）改成每两拍一次（指纹仍每拍对）；完整性校验最多每 2 秒一次
  （`WATCH_VERIFY_GAP`）——一整拍 **2.716 ms → 0.390 ms**，`before_render()` **2.855 ms → 1.536 ms**。
* 正确性：缓存都有有效期（1 s / 2 s），加删灯/挪模型最多 1 秒内跟上；`sync()` 与 `relink()` 在
  渲染前照旧执行。回归：`smoke_mmt3.py` 4.5 / 5.2 全过，`probe_fix243.py` / `probe_soft.py` /
  `probe_glow_eyes.py` 数字与 2.4.13 一致。
* 合规：新增代码无用户可见文案、无 `eval`/`exec`、无线程与动态导入；新增 `time` 仅用于单调计时。

## 2.4.13 —— 按扩展平台审核意见整理注册/注销

> 审核要求：`register()` 只做注册，不要在挂载前做去重/清理；定时器也只在 `register()` 里注册。
> 本轮把 `mount_render_handler()` / `mount_watchdog()` / `unmount_watchdog()` 三个辅助函数整个删掉。
> 三语说明：`RELEASE-2.4.13.md` ｜ EN ｜
> 日本語

* `register()`：`bpy.app.handlers.render_pre.append(before_render)` +
  `bpy.app.timers.register(_watchdog_timer, first_interval=WATCH_INTERVAL, persistent=True)`，
  没有前置检查、不先摘后挂。
* `unregister()`：按对象身份摘 `before_render`、注销定时器。
* 面板绘制里"顺手补挂处理器"的调用删除；模块末尾不再自动挂载。
* 审核另外三条核对结果（本轮一并复查）：①用户可见文案全部英文，中文只在 `mmt_i18n` 的翻译表里；
  ②全仓无 `eval` / `exec` / `compile`；③无 `threading` / `multiprocessing` / `subprocess`；
  ④不 import 也不调用任何第三方插件（含 mmd_tools）——只读材质上的 MMD 自定义属性与节点名。
* `probe_register.py`：启用后 `render_pre = ['before_render']`、定时器已注册、看门狗可跑；
  停用后两者清空。

## 2.4.12 —— 治「老 .blend 打开还是黑」：僵尸损毁节点 + 重复插座都会自动修

> 2.4.11 修的是「重搭泛光组时插座被重复追加」，但已经存过盘的 .blend 里还留着两样东西：
> ①那份**插座重名**的泛光组（组输出恒 0）；②`mmt_integrity_damage` **僵尸节点**——插件文件在
> Blender 运行期间被替换过一次，校验失败时它被接进合成器并随文件存下来，之后哪怕装了干净版本，
> 视口里仍是它压平过的画面（只有渲染前的 `enforce()` 会摘掉）。
> 三语说明：`RELEASE-2.4.12.md` ｜ EN ｜
> 日本語

* `__init__._heal_stale_damage(scene)`：面板每次绘制时**每个会话只跑一次** —— 若存在损毁节点且
  `mmt_integrity.verify()` 通过，就调 `mmt_damage.enforce()` 把节点摘掉、连线复原；同一趟里若树里有
  泛光节点，再调 `mmt_glow.glow_group()`（见到重名插座会原地重搭）并 `mmt_shadow.relink(tree, force=True)`
  重新接线。
* `mmt_glow._duplicate_sockets(group)` + `glow_group()`：接口里出现同名插座即判定为 2.4.10 的残迹，
  整组重搭（先 `clear_group_sockets` 再建）。
* 实测（用户文件 `O1018S2.blend`，返回 200² ）：修前合成器入口是 `mmt_integrity_damage`、泛光组 13 个
  插座（`Glow, Glow, Image, …, Image, …`）、出图平均 **0.5529 / 峰值 0.5725**（被压平）；修后入口是
  `MMT_GLOW_group`、插座 `Glow, Image, Emission, Strength, Threshold, Size, Aura, Gain`、出图平均
  **0.7308 / 峰值 1.0**。

## 2.4.11 —— 修 2.4.10 的全黑：重搭泛光组时接口插座被重复添加

> 2.4.10 为了替换旧观感，给老 .blend 里的泛光组加了「自动重搭」：删节点、重建。但它**没有清接口插座**，
> 而 `add_group_socket()` 是无条件追加的 ⇒ 组里出现两套同名插座（`Image … Gain` 与
> `Image.001 … Gain.001`、`Glow` 与 `Glow.001`）。合成器里那个组节点还连着旧那套、新节点全接在
> `.001` 上，组输出恒 0 ⇒ **画面全黑**，重启也一样。
> 三语说明：`RELEASE-2.4.11.md` ｜ EN ｜
> 日本語

* `mmt_glow.glow_group()`：重搭前对 `INPUT` / `OUTPUT` 两侧都调 `mmt_compat.clear_group_sockets()`。
* 实测（`_scratch/probe_glow_rebuild.py`）：正常建组 = 7 输入 / 1 输出；删掉软膝节点后重搭
  = 仍是 7 / 1、**无重复**；重搭后渲染平均亮度 0.6184（不是黑图）。
* 已经黑掉的场景：装 2.4.11 重启后，`③ 泛光` →「移除泛光」再「添加泛光」即可恢复
  （或删掉合成器里的 `MMT_GLOW_group` 再点添加）。

## 2.4.10 —— 泛光变柔：加光前乘剩余空间（软膝），不再把画面裁成纯白

> 作者反馈「泛光不柔（不朦胧）反而亮得眼睛疼」。量下来确实：收尾是直接
> `输出 = 画面 + 泛光 × 强度`，本来就接近 1.0 的眼睛高光与皮肤被继续加亮、裁成死白
> （实测 400² 里 24% 的像素 ≥0.99），自动强度最高还能到 2.5。这一版在加光前先乘上
> `1 − 画面`，亮处自动收手、暗处照常发光，整幅图不再超过 1.0。
> 三语说明：`RELEASE-2.4.10.md` ｜ EN ｜
> 日本語

* `mmt_glow.glow_group()`：新增 `MMT_GLOW_room`（`1 − 画面`）与 `MMT_GLOW_soft`
  （`泛光 × 剩余空间`），`MMT_GLOW_add` 吃软膝之后的结果；`glow_group()` 见到没有 `MMT_GLOW_soft`
  的旧组会整组重搭（否则旧 .blend 会把裁白的观感带回来）。
* `GLOW_WIDE_SIZE` 8 → **9**（Glare 最大档，光晕铺得更开）；`GLOW_HALO_TARGET` 0.16 → **0.10**；
  `GLOW_STRENGTH_MAX` 2.5 → **1.2**。
* 实测（DAN `奥黛塔`，低头 32°，400²，`_scratch/probe_glow_soft.py`）：裁白像素
  **38506 → 24**，全幅平均亮度 0.756 → 0.727；强度砍半或关掉 core glare 后画面几乎不变
  （说明现在由大半径柔光主导）。回归：`smoke_mmt3.py` 全过；泛光/眼透联动的
  「先开谁 / 关掉谁」仍是 **0 像素**。

## 2.4.9 —— 泛光与眼透真正联动：链固定成「渲染层 → 投影阴影 → 眼透 → 泛光 → 出口」

> 先开泛光再开眼透（或反过来）时，眼透接合成器会把泛光节点绕过，随后每次出图前的 `relink()`
> 又按三段链重串一遍，泛光被静默摘掉：面板上还亮着，画面里却没有泛光。这一版让 `relink()`
> 认泛光节点，并固定四段顺序（各自可选、缺哪段跳哪段），顺带修掉两个连带问题：
> 关掉眼透后泛光黑屏、5.x 上泛光的高光输入（`Emission`）每次重串都掉。
> 三语说明：`RELEASE-2.4.9.md` ｜ EN ｜
> 日本語

* `clean-room/MikuMikuToon/mmt_shadow.py`：新增 `_glow_holder(tree)`（找 `CompositorNodeGroup`
  且名字以 `mmt_glow.GLOW_PREFIX` 开头，回退 `"MMT_GLOW"`）；`relink()` 的链改成
  **渲染层 → 投影阴影 → 眼透 → 泛光 → 出口**，泛光的 `Image` 吃上一段的输出、`Emission` 接渲染层的
  自发光通道（4.x `Emit` / 5.x `Emission` 两个名字都试）。
* `upstream` 初值从 `None` 改成渲染层的 `Image`：只有泛光、没有投影阴影/眼透时，泛光也有图像输入，
  不再黑屏（这是「关掉眼透后整幅变黑」的病根）。
* 实测（DAN `奥黛塔`，低头 32°，400²，`_scratch/probe_glow_eyes.py`）：
  4.5 —— 先泛光再眼透 vs 先眼透再泛光 = **0 像素 / 0.0039**、关掉眼透 vs 只泛光 = **0 / 0.0039**、
  全关 vs 只卡渲 = **0 / 0.0000**；5.2 —— 29 / 0.0118、17 / 0.0118、0 / 0.0000（抖动噪声级）。
  投影阴影 + 泛光 + 眼透 三段同开正常出图。
* 打包：`dist-clean/MikuMikuToon-2.4.9.zip`，16 个 `.py` + 清单，sha256
  `a5f50a0e870250137e25ccb7246d59e337026c81889463d95c0393ca4b96b08f`。

## 2.4.8 —— 柔化只糊眼睛本体：去掉 2.4.7 那圈外晕

> 2.4.7 为了「朦胧」在眼睛外面加了一圈淡紫的晕，作者看图后否掉了（「这个柔化处理根本不对」，
> 并选了「眼睛轮廓发虚就行，不要外圈雾」）。这一版把 `Soft Halo` / `Halo Amount` 两个节点删掉，
> 只保留「眼睛颜色按遮罩加权模糊、再与清晰版插值」这条支路，模糊半径从画面宽度 2.5% 提到 4%。
> 三语说明：`RELEASE-2.4.8.md` ｜ EN ｜
> 日本語

* `mmt_seethrough.build_group()`：soft 链现在到 `Soft Mix` 就交回 `eye_out`（AD D 混合那一步删了）；
  `stale_reason()` 见到组里还有 `Soft Halo` 会判旧、自动重搭（2.4.7 的老组不会残留外晕）。
* `SOFT_RADIUS` 2.5 → **4.0**（画面宽度百分比，分辨率无关）。
* 实测（DAN `奥黛塔`，低头 32°，400²）：4.5 Softness 0→0.35 = **4488 像素 / 0.0392**、
  0.35→1 = **5847 / 0.0745**、0→1 = **6524 / 0.1137**；5.2 = 2203 / 0.0392、2601 / 0.0784、
  2980 / 0.1137。`Softness = 0` 与 2.4.6 逐像素一致。
* 眼部放大对照：`_scratch\exp_soft\cmp_soft.png`。

## 2.4.7 —— 眼透加「柔化」：透过头发看见的眼睛/眉毛带一圈可调柔光

> 作者要「朦胧高级感」。新增 `Softness` 滑杆（0 = 清晰，1 = 最柔）：把眼睛颜色按遮罩做
> 加权模糊（`blur(c·m) / blur(m)`）再与清晰版插值，系数用**模糊过的遮罩**，所以眼睛外面
> 还会带一圈淡晕，而不是只在眼珠轮廓里糊一下。
> 三语说明：`RELEASE-2.4.7.md` ｜ EN ｜
> 日本語

* 组里新增 9 个节点：`Soft Premultiply` / `Soft Colour Blur` / `Soft Mask Blur` /
  `Soft Safe Mask` / `Soft Normalise` / `Soft Factor` / `Soft Eye Mix` / `Soft Mix` /
  `Soft Halo`（+ `Halo Amount`），接在「眼睛 MIX」与「刘海阴影」之间；
  `Softness = 0` 时输出与 2.4.6 逐像素一致。
* 场景属性 `mmt_see_soft`（Float 0~1，默认 0.35）；面板「4. 眼透」里多一行滑杆；
  `stale_reason()` 见到没有 `Soft Mix` 的老组会重搭。
* Blur 节点尺寸在 4.5（`size_x/size_y` 属性）与 5.x（`Size` 插座）写法不同，`_blur_size()`
  两个都写；半径按画面宽度 2.5% 给（分辨率无关）。
* 实测（DAN `奥黛塔`，低头 32°，400²）：4.5 Softness 0→0.35 = 5654 像素 / 0.1373、
  0.35→1 = 6316 / 0.1490、0→1 = 6599 / 0.2824；5.2 = 4128 / 0.1373、4431 / 0.1490、
  4606 / 0.2824。眼部放大对照 `_scratch\exp_soft\cmp_soft.png`。

## 2.4.6 —— 刘海阴影上限改回 1（作者要求）

> 2.4.5 为了“能拖过 1”把组接口范围放开到 0~4；作者要的是**上限就是 1**。这一版把场景属性与
> 组接口插座都改回 0~1，并在写插座前 clamp，老 .blend 里存的 2/3 会按 1 处理。
> 三语说明：`RELEASE-2.4.6.md` ｜ EN ｜
> 日本語

* `__init__.py` 的 `_SCENE_PROPS`：`mmt_see_fringe` 的 `max` 4.0 → **1.0**。
* `mmt_seethrough.SOCKET_RANGES[SOCKET_FRINGE]` → **(0.0, 1.0)**（`apply_socket_ranges()` 每次
  接管都会重写接口范围，老场景打开即生效）。
* 新增 `clamp(value, socket_name)`，`apply_settings()` 写 `Fringe Shadow` 前先夹到范围内。
* 实测：属性范围 = `(0.0, 1.0)`；把场景属性设成 4 再接管，插座读数 **1.000**；`Turn Off` 后与
  只卡渲仍是 0 像素。

## 2.4.5 —— 刘海阴影（Fringe Shadow）不再被卡在 1

> 作者反馈：合成器里的「刘海阴影」最多只能拖到 1。查下来是**组接口插座的取值范围**没写：
> min/max 是「无穷」，Blender 的滑杆就按 0~1 显示（面板上的滑杆一直是 0~4，所以只有合成器里
> 看着像坏掉）。这一版给接口插座写明范围。三语说明：`RELEASE-2.4.5.md` ｜
> EN ｜ 日本語

* `mmt_seethrough.SOCKET_RANGES` + `apply_socket_ranges(group)`：`Fringe Shadow` 0~4、
  `X Offset` / `Y Offset` −60~60、`See Through` 0~1；`build_group()` 结尾调用，
  `ensure_group()` 每次也补一遍（只改接口、不动节点，老 .blend 打开即生效）。
* 实测（DAN `奥黛塔`，低头 32°，400×400）：刘海阴影 1→2 = 3684 像素 / 0.6314、2→4 = 2971 / 0.6392、
  1→4 = 3961 / 0.7686（4.5.13）。5.2 上这三档都是 0 像素 —— 5.x 的 `Transp` 取值让 `delta` 恒为 0，
  那条带子本来就是空的，属既有差异。

## 2.4.4 —— 眼透：点一下自动开实时显示；预览器不再断链

> 作者反馈两点：①点「眼透」后应该默认把实时视图打开；②合成里**预览器和眼透节点组还是断链**。
> 两条都改掉了，其余与 2.4.3 相同。三语说明：`RELEASE-2.4.4.md` ｜
> EN ｜ 日本語

* **实时显示默认开**：`mmt_seethrough.connect()` 末尾把场景属性 `mmt_see_preview` 置 True（用
  `setattr` 写 RNA 属性，`scene[...]` 只会落成 ID 属性、5.2 上不生效），再 `apply_live_preview()`
  把每个 3D 视图的 `shading.use_compositor` 设成 `ALWAYS`。面板上仍可手动取消。
* **预览器断链**：`tidy_output()` 原来只在插座**没连线**时才接，而预览器早被投影阴影/渲染层的
  `Reroute` 接走了 ⇒ 预览器一直显示没经过眼透的画面。现在改成「先拔掉旧线、再接眼透输出」，
  并且**先接线后清悬空节点**（原来先清后接，`Reroute` 会剩在树里）。实测：合成出口与预览器
  都 ← `MikuMikuToon See Through`，`dangling nodes = []`，`Turn Off` 后与卡渲 **0 像素**。
* 实测（`_scratch/probe_fix243.py`，DAN `奥黛塔` 低头 32°，400²）：4.5 —— `preview after connect = True`、
  `viewer links = [('MikuMikuToon See Through','Image')]`、卡渲→眼透 8497 像素 / 0.2314；
  5.2 —— `preview after connect = True`（5.2 没有预览器节点）、5050 / 0.1804。
* 打包 `dist-clean\MikuMikuToon-2.4.4.zip`（sha256 `6026574b0253581d59865fa7c6f0fd3edc24a79d391fd04bf654d5a909b7eda1`），
  已装进 `Blender\4.5` 与 `XF Blender\4.5` 两个配置（旧 2.4.3 备份在 `_backup\`）。

## 2.4.3 —— 眼透：去掉泛光、补上实时显示、修断链与投影阴影里的误放控件

> 作者对 2.4.2 提了四条：①合成器里节点断链；②没有快捷的实时显示开关；③面板上写的还是
> “Eyes”，要改成“眼透”；④投射阴影里出现了“选择贴图”这种不该有的控件；另外泛光（Glow）
> 不要了。这一版逐条改掉，眼透本体（与参考插件逐像素一致的那套）不动。

* **去掉泛光**：`mmt_seethrough` 不再建 `CompositorNodeGlare`（FOG_GLOW），组的输出直接接
  刘海阴影那一步；`Glow Size` 插座、`mmt_see_glow` 场景属性、面板那一行 Glow 全部删除；
  `stale_reason()` 见到组里还有 Glare 节点就重搭（旧 .blend 会自动升级）。
* **实时显示**：新增场景属性 `mmt_see_preview`（面板上 `Live Preview (show it in the 3D view)`，
  默认关），勾上后把每个 3D 视图的 `space.shading.use_compositor` 设成 `ALWAYS`，取消则设回
  `DISABLED` —— 边调滑杆边看效果，不影响出图。
* **断链**：`connect()` 末尾新增 `tidy_output()`：把树里悬空的节点删掉，并把 Composite / Viewer
  的 Image 输入明确接回 holder 输出；同时补了「渲染层节点缺 AOV 插座就删掉重建一次」的兜底
  （`CompositorNodeRLayers` 只在创建时枚举已有 AOV，AOV 后加就永远接不上）。
* **面板改名**：分区标题与按钮都叫「眼透」（字面中文），不再出现下划线的 “Eyes/See Through”。
* **投射阴影里误放的控件**：`mmt_shadow.draw_section()` 末尾不再画那份「材质名清单」
  （8 个名字段 + 重新认材质按钮本来就是眼透那一段的东西）；另在 `stale_reason()` 里加了
  「组里出现 `CompositorNodeImage` 就重搭」，杜绝投影阴影组里再挂图像节点。
* 实测（`_scratch/probe_fix243.py`，DAN `奥黛塔` 低头 32°）：4.5 —— 组节点 12 个且
  `group has glare = False`、树里 `dangling nodes = []`、`sink links = [('MikuMikuToon See Through','Image')]`、
  卡渲→眼透 **8497 像素 / 0.2314**、`Turn Off` 后 **0 像素 / 0.0000**；5.2 同样全过
  （5050 像素、关掉 0 像素）。已打包 `dist-clean\MikuMikuToon-2.4.3.zip`
  （sha256 `31ca4b0daa5d032c41febcb95067a7bb3d803ab65035b66589d14ddfb6d1cb69`，15 个 .py + 清单），
  并装进 `Blender\4.5` 与 `XF Blender\4.5` 两个配置（旧 2.4.2 已备份到 `_backup\`）。

## 2.4.2（按作者要求改号重发）—— 内容 = 2.5.1

> 代码与 2.5.1 相同，只是版本号改成作者要的 **2.4.2**（写进 `bl_info` 与清单）。
> 眼透与参考插件 `MBTs-EyesAlpha` 在 Blender 4.5 上**逐像素一致（0 像素 / 0.0000）**，
> 详细改动见下面 2.5.1 与 2.5.0 两段。三语说明：`RELEASE-2.4.2.md` ｜
> EN ｜ 日本語

## 2.5.1 —— 眼透：把「头发让路」的材质集合补全，与参考插件**整条流程**逐像素对齐

> 2.5.0 只验证了「合成器组 + 连线」等价（同一批 AOV 下两组出图 0 像素），没有验证
> **AOV / 材质准备**这一段，所以作者用起来仍然只看到刘海边上一条粉带。这一版把那段补齐：
> 头发按词干前缀整族收进来（`髮+` / `髮饰` / `髮饰_s` / `mmd_edge.髮+` …，参考实现里叫
> hair_add / hairadd_edge / geom_stroke），这些材质不透明，眼睛就永远出不来。
> 验收方式也改成**同一进程里两段完整流程 A/B**：A 段（一键卡渲 + `Eyes`）与 B 段
> （重新导入 + 参考插件三个按钮）出图逐像素比。

* **修**：`mmt_seethrough.hair_materials()` 改成「槽位点名的 + 按 `mmt_names.BASE_NAMES`
  里 hair/fohair 词干做前缀匹配（含 `mmd_edge.` 前缀）」，DAN `奥黛塔` 上被设成透明混合的
  头发从 5 个变成 9 个（新增 `mmd_edge.髮+`、`mmd_edge.髮饰`、`mmd_edge.髮饰_s`）。
* **实测（同一进程内 A/B，600²，4.5.13）**：DAN `奥黛塔`（低头 32°）**0 像素 / 峰值 0.0000**；
  806 `安柏.pmx` **0 像素 / 0.0000**。A/B 脚本：`_scratch/probe_ab_final.py`
  （A 段跑 `one_click` + `see_through`，B 段重新导入后跑参考插件 `smart_match` /
  `generate_aov` / `eye_compositor`，两次渲染都先摘掉插件的 `render_pre`）。
* **已知**：5.2.0 上同一 A/B 仍有 **6534 像素 / 0.2314** 的差 —— 5.x 把 Glare 从
  「节点属性」改成「输入插座」，参考插件 `.blend` 里那颗 4.x 的 Glare 在 5.2 里按新默认值
  解释（`Jitter` / `Kernel` 等新插座），两边对不齐；4.5（作者的 XF 4.5 与官方 4.5）是 0 像素。
* **验收脚本**：`python -X utf8 _scratch\run_iso.py _scratch\probe_ab_final.py "<插件目录>" "<模型>" --blender 4.5`

## 2.5.0 —— 眼透回来了：这次是照着参考插件 `MBTs-EyesAlpha` 重新实现的（逐像素对齐）

> 2.4.3 把眼透删干净之后，作者给了参考插件并要求「效果一致、不许偏差，但不要出现原插件的代码/做法」。
> 这一版是**照观感重写**的一份实现：同样是「三个 AOV + 一个合成器组」，但 AOV 名字、节点组名、
> 场景属性、算子、面板分区、代码全部是 MikuMikuToon 自己的；组内每一颗节点的参数都单独核对过，
> 在 Blender 4.5.13 上与参考插件出图**逐像素相同（0 像素差）**。
> 版本说明：`RELEASE-2.5.0.md` ｜ EN ｜ 日本語

* **新模块** `clean-room/MikuMikuToon/mmt_seethrough.py`：自己的 AOV `MMT_FaceMask` /
  `MMT_EyeColour` / `MMT_EyeMask`、自己的节点组 `MMT_SeeThrough_Beauty`（组节点名
  `MikuMikuToon See Through`）、算子 `mikumikutoon.see_through` / `see_through_off`。
  算式（自建、与观感一致）：`系数 = 眼睛遮罩 × 透出强度`；眼睛用 MULTIPLY 混合进画面；
  刘海那条阴影带用「置换后的透明通道 − 透明通道」× 脸遮罩 × 刘海阴影，再乘头发阴影色，最后过一层
  Fog Glow（High、Threshold 1.0）。
* **面板**：新的第 ④ 段 `Eyes (see through the fringe, optional)`，滑杆 `See Through`（0~1）、
  `Fringe Shadow`、`Eye Glow Size`、`Fringe Offset X/Y`、`Hair Shadow` 颜色，按钮 `Eyes` / `Turn Off`，
  以及可展开的材质名清单。`进阶设置` 回到第 ⑤ 段。
* **与投影阴影共存**：`mmt_shadow.relink()` 的链改成「渲染层 → 投影阴影 → 眼透 → 出口」，
  两个模块谁后接都能串对。
* **实测**（DAN `奥黛塔`，低头 32° 让刘海压住右眼，600²，4.5.13）：
  与参考插件同一场景出图 **0 像素差 / 峰值 0.0000**；`只卡渲 → 眼透` = 6688 像素 / 0.2314；
  `透出 1.0 → 0.0` = 3147 像素 / 0.7098；`Turn Off` 之后与只卡渲**逐像素一致（0 像素）**。
  5.2.0 上 `只卡渲 → 眼透` = 3036 / 0.1765、`1.0 → 0.0` = 3152 / 0.7098、`Turn Off` 0 像素；
  与参考插件组的差为 485 像素 / 0.0627（参考组的 .blend 是 4.x 里建的，5.x 的 Fog Glow 参数不同）。
* **i18n**：新增 19 条中英对照（面板、算子、报告文案），`pairs = 480 / unsorted = 0 / duplicates = 0`。

## 2.4.3 —— 移除眼透

> 作者报「毁坏完了」，并明确要求把眼透整套删掉、一处不留。这一版删除 `mmt_eyes.py`、
> 面板上的眼透区块、五个眼透算子、`Show Through Hair` 等场景属性、相关译文，以及文档与
> 发布说明里的眼透内容；材质认名表与写 AOV 的小工具搬进新的 `mmt_names.py`（投影阴影还要用）。
> 版本说明：`RELEASE-2.4.3.md` ｜ EN ｜ 日本語

* **删除**：`mmt_eyes.py` 整份文件（`eye_alpha` / `eye_remove` / `eye_match` / `eye_aov` /
  `eye_bake` 五个算子、`MMTEyesProperties`、眼透节点组、外壳对象与第二视图层那一套）。
* **搬迁**：材质认名表（`BASE_NAMES` / `TABLES` / `BLEND_GROUPS` / 8 个槽位的属性组）、
  `ensure_aov` / `write_aov` / `transparency_socket` 进了 `clean-room/MikuMikuToon/mmt_names.py`；
  `mmt_shadow.py` 改用这个模块，并在自己的区块末尾加了一行可展开的
  `材质名（认错了改这里）` + `[重新认材质]` 按钮（以前这两样在眼透区块里）。
* **面板**：`④ 眼透` 整段删除，`进阶设置` 从第 5 段回到第 4 段；面板回到 4 段。
* **`__init__.py`**：注册/注销、自检、序列编辑器警告、`before_render` 日志里提到眼透的地方全部改掉。
* **i18n**：眼透的译文全删，新增 4 条（材质名区块与认材质）。
* **文档**：README / MANUAL / PUBLISH 三语里的眼透章节与按钮说明删除；
  `RELEASE-2.4.1.*`、`RELEASE-2.4.2.*` 删除；`MBTs-NG/眼透研究笔记.md`、`眼透改动笔记.md` 删除。
* **实测**：`_scratch\smoke_mmt3.py` → Blender 4.5.13 与 5.2.0 均 `FAILS = 无（全过）`；
  卡渲 → 投影阴影 = 486 像素 / 峰值 0.2706，关掉后逐像素还原；清单 `manifest verified (14 files)`。

## 2.4.0 —— 对比度大修：底色新增「反差」层（副纹理改接高光；带上 2.3.7 的描边修复）

> 2.3.0 拆掉材质侧「明暗分界」后，材质侧只剩「底色 × 色调 × 亮度」，深色浅色一齐被抬 ⇒
> 画面发白、发淡（作者报「对比度是整个插件的问题」）。这一版加回一层**不看光**的反差：
> 底色往「底色²」混，深色更沉、亮色几乎不动，也不会跟合成器那条投影阴影打架。
> 三档预设默认 `Contrast = 0.35`；进阶面板新增滑杆 + `mikumikutoon.set_contrast`。
> 另外：副纹理（球面模式 3）从底色改接高光通道；2.3.7（**没发出去**）的描边粗细修复一并带上。
> 版本说明：`RELEASE-2.4.0.md` ｜ EN ｜ 日本語

* **反差**（`mmt_shading.py`）：组 `MikuMikuToon_Shading` 新增插座 `Contrast`，接在「× 色调」之后
  （A = B = 底色 的 MULTIPLY，Factor 接插座 ⇒ 系数 0 时输出严格等于原来的 A，旧行为一个字节不变）；
  预设三档 `Contrast = 0.35`，亮度不动（试过补亮度 1.15，只会把刚压下去的暗部又抬回来）。
* **实测**（`_scratch\probe_contrast_global.py`，720×900 + 标准色彩管理 + 正交相机，整幅按角色像素统计）：
  荧 sd 0.153 → **0.172**、sat 0.165 → **0.195**、爆白 50.9% → **47.2%**、mean 0.846 → 0.816；
  安柏 sd 0.289 → **0.298**、sat 0.278 → **0.303**、爆白 22.9% → **16.5%**、mean 0.514 → 0.471。
  0.25 / 0.45 两档读数在 `_scratch\out_contrast2.log`。
* **副纹理**（球面模式 3）：`mmt_util.SPEC_STAGE = "mmt_subtex_spec"` / `subtex_specular()` 把副纹理色
  乘进高光色；`_sphere_strength` 的 mode 3 从 0.3 → **0.0**（不再混底色，同一张图不算两遍）。
  高光强度默认 0（预设关着 Fresnel 柔光），调高才可见。
* **描边预览粗细**（2.3.7 未发布的修复）：权重改成 MMD Tools 算式
  （`edge_weight × mmd_edge_scale × 0.02` + `thickness_vertex_group = 1e-3`），面板 0.05 = 0.05。
* **头发高光保持 MMD 原样**：两种压法（球面强度减半、平方整形）都被安柏实测否掉，
  旋钮留在 `mmt_materials.HAIR_SPHERE_STRENGTH / HAIR_SHEEN_SHAPED`（1.0 / False）。
* `_scratch\smoke_mmt.py` → `FAILS = 无（全过）`；`tools\check_github_docs.py` → `problems=0`。


## 2.3.7 —— 修 2.3.6 的描边预览粗细（同一数值下比 2.3.5 粗 50 倍）

> 2.3.6 为了不再依赖 MMD Tools，自己实现了描边预览（`mmt_edge.py`），但建 `mmd_edge_preview`
> 顶点组时把权重写成了全 1。Solidify 的壳厚 = 修改器粗细 × 顶点权重，所以面板上相同的数字算出来的
> 壳厚比 2.3.5 及以前粗 50 倍（模型自带 `mmd_edge_scale` 顶点组时更多，作者实测约 100 倍）。
> 这一版把权重改回 MMD Tools 的算式：`材质的 edge_weight × mmd_edge_scale 顶点组权重 × 0.02`，
> 并补上 `thickness_vertex_group = 1e-3`。出图算式与默认值一个都没改。
> 版本说明：`RELEASE-2.3.7.md` ｜ EN ｜ 日本語

* **描边预览**：`mmt_edge._weight_group()` 按「倒序面序取顶点材质 → 材质 `edge_weight` →
  `mmd_edge_scale` 顶点组 → ×0.02」写权重（与 `mmd_tools\operators\material.py` 的
  `__create_edge_preview_group` 同规则），修改器再加 `thickness_vertex_group = 1e-3`。
* **实测**（`_scratch\probe_edge_scale.py`，Blender 5.2 + 安柏.pmx）：53 个网格全部
  `thickness 0.050000 ｜ thickness_vertex_group 0.0010 ｜ 权重 min/max/均值 0.02000`
  ⇒ 面板 0.05 的实际壳厚 = 0.001。
* **给作者的话**：如果你在 2.3.6 上为了好看把数值调小过（比如 0.0005），换到 2.3.7 后调回 0.05 附近。

## 2.3.6 —— 按 Blender 插件审核意见整改：默认全英文、不再依赖 MMD Tools

> 这一版只动「对外表现」与依赖：界面与日志文案默认英文，中文改走 Blender 自带的翻译系统；
> 描边预览不再调 MMD Tools 扩展，改由插件自己算（`mmt_edge.py`）。**没有** `eval` / `exec`、
> **没有**线程与子进程，也已逐项复验。出图算式与默认值一个都没改。
> 版本说明：`RELEASE-2.3.6.md` ｜ EN ｜ 日本語

* **界面与日志**：源码里所有用户可见文案改成英文原文；中文对照表放在新模块 `mmt_i18n.py`，
  `register()` 时用 `bpy.app.translations.register()` 挂上（语言码 `zh_HANS`，558 条）。
  界面语言是中文时照旧显示中文，其它语言看到英文；日志（console 输出）按审核要求保持英文。
* **解耦**：删掉全部 `bpy.ops.mmd_tools.*` 调用；描边预览改用自带的 `mmt_edge.py`
  （Solidify 修改器 + 顶点组）；toon 贴图只在模型自己的目录与 `MikuMikuToonData` 里找。
* **复验读数**（本机无头 Blender）：`_scratch\smoke_mmt.py` → `FAILS = 无（全过）`；
  `_scratch\audit_three_env.py` → 隔离 5.2 / 真实 XF4.5 / 真实 5.2 各 `ok=114 ｜ FAIL=0`（`AUDIT3_PASS`）；
  翻译探针在 `zh_HANS` 下 `'Toon Mode' -> '卡渲模式'`、`'Add Glow' -> '添加泛光'`、`'Toon Shading' -> '卡渲'`。
* **包**：`dist-clean\MikuMikuToon-2.3.6.zip`（141,317 字节，sha256 `e201ce0e3a5af40e0f6cded39703e47bbc530079d3bfb1995e6f0202e6080e04`，两次打包字节一致）；
  `dist-ext\miku_miku_toon-2.3.6.zip`（154,949 字节，Blender 4.5 / 5.2 校验通过）。
* 残留中文 72 处，全部是识别模型数据用的关键词表（发 / 毛 / 髪 / 剣 / 宝石 / 金属、透明 / 透過……），
  不显示给用户；节点组插座名与组名保持原样（改名会断老场景的接线）。

## 2.3.4 —— 面板改成分步（对新手友好）：进阶设置默认收起

> 这一版只动面板排版：① 一键卡渲 → ② 投影阴影 → ③ 泛光 → ④ 眼透 → ⑤ 进阶设置（默认收起）。
> **出图与 2.3.3 逐像素一致**。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git log --all -- '*RELEASE-2.3.4.md'` 找提交，再 `git show <提交>:github/MikuMikuToon/RELEASE-2.3.4.md`（`.en` / `.ja` 同理）。

* 每个区块带上编号与「这一步干什么」：①的标题直接写出「先选中模型，再点这个按钮」，
  一直没标签的模式下拉补上「卡渲模式」，提示改成「会自动认材质、贴卡渲、开描边（边缘预览）」；
* ②「投影阴影（人物落在自己身上的影子）」/ ③「泛光（亮部辉光，可选）」/
  ④「眼透（眼睛透过刘海，可选）」—— 标题写成人话，编号连成一条流程；
* **⑤ 进阶设置（描边 / 目影 / 球面 / 细节法线）默认收起**（新场景属性 `mmt_advanced_open`，默认关，
  已进 `CHECK_PROPS`），收起时只画一行「出图没问题就别动这里」——
  面板画出来的控件从 76 次 UI 调用降到 **43 次**；
* 实测（Blender 5.2 + 安柏）：`_scratch\smoke_mmt.py` `FAILS = 无（全过）`；一键卡渲
  **15004 像素 / 最大差 0.8510**、眼透 **989 像素 / 0.2196**、关掉眼透 `0 像素 / 0.0000` ——
  与 2.3.3 逐位相同。

## 2.3.3 —— 眼透：修两个真 bug（旧材质上的 AOV 节点没人摘、渲染层指错视图层）+ 节点摆法理干净

> 这一版只动「眼透」：节点按信号流重排、两个真 bug、两处优化。**出图与 2.3.2 逐像素一致**
> （摆位与清理都不碰算式）。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git log --all -- '*RELEASE-2.3.3.md'` 找提交，再 `git show <提交>:github/MikuMikuToon/RELEASE-2.3.3.md`（`.en` / `.ja` 同理）。

### ① 节点组摆法重排（16 节点 / 28 连线不变）

* 组 `MMT眼透_Beauty`（16 节点 / 28 连线 / 12 输入插座）的坐标按信号流分列重排；数据目录里那份
  组资产与 Python 现场搭的组**共用同一张坐标表**。
* `stale_reason()` 多一条判据：`Group Input` 的 X 不像新摆法就判旧 —— 存在用户 `.blend` 里的旧组
  下一次同步自动重搭（否则只有新装的用户能看到新摆法）。
* 顺手也理了**卡渲节点组** `MikuMikuToon_Shading`（29 节点 / 46 连线 / 15 输入插座）：底色 / 高光 /
  合成 / 细节法线 / 轮廓 各占一行，坐标统一进 `mmt_shading.py` 的 `LAYOUT` 表；
  `stale_group()` 连**摆法**一起判 —— 老场景里挤成一坨的旧组下次同步自动让位重建。

### ② 修 bug：换了材质之后，旧材质上的 AOV 节点没人摘

* 旧材质上的 `ShaderNodeOutputAOV` 还继续往同一张遮罩里写值 ⇒ 一份遮罩被两份数据叠着写。
* `write_masks()` 拿本次写过的材质名与场景属性 `mmt_eyes_written_mats` 比对，把不再使用的材质上的
  AOV 节点（`aov_name` 属于眼透那三张遮罩的）摘掉，再写回新名单；`restore_scene()` 删掉这份名单。

### ③ 修 bug：合成器的渲染层节点可能指着别的视图层

* 遮罩写在**活动视图层**上，而渲染层节点原来固定找名叫 `ViewLayer` 的层 ⇒ 指错层时遮罩全空，
  眼透看着像"没效果"。现在接链的时候对齐到活动视图层（try/except + 日志）。

### ④ 优化

* 面板那 8 条材质名连着改时，不再**每写一条就重接一遍**（模块级重入保护 `_WRITING`，写完只收尾一次）。
* AOV 节点不再固定写在 `(300, 500)`：摆到已有节点包围盒**右边一列**（一行一张遮罩）；合成器那条链
  （渲染层 → 遮罩持有者 → 输出 → 观察器）先避让树里已有的节点，没有才用默认位置。
* `output_socket()` 不再偷用 `bpy.context.scene`，改成显式传场景。

### ⑤ 实测

* Blender 5.2 + 安柏（`_scratch\smoke_mmt.py`）：`FAILS = 无（全过）`；眼透接上后 **989 像素 / 最大差
  0.2196**，接进 5 路遮罩；关掉眼透**还原 9 项**。
* 组结构不变（16 节点 / 28 连线 / 12 输入插座）；`stale_reason()` 干净；出图与 2.3.2 逐像素一致。
* 本轮**没跑**体检三件套（`audit_three_env` / `compat_validate` / `multirun`），跑的是模块验收。
## 2.3.2 —— 投影阴影整段换成「与眼透的刘海阴影一字不差」的算式

> 作者原话：「头发阴影（全身阴影有问题）」，随后拍板：**全身都换成"与脸部阴影一模一样的算法"
> （按轮廓边缘的一条带子，干净不发花）**。
> 2.3.1 那版是「按主光方向平移深度、比深度差」的屏幕空间投影，在头发这种薄壳自遮挡几何上
> 「挪过去那一格」经常落在另一撮更靠近镜头的头发上，深度差逐像素随机成立 ⇒ 头发上撒出一层
> 细碎斑点（作者反馈「头发上出现大问题」）。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show ff7ee04:github/MikuMikuToon/RELEASE-2.3.2.md`（`.en` / `.ja` 同理）。

### ① 算式换成眼透那条（平移透明通道、比差值）

* 节点组 18 节点 / 29 连线 / 9 输入插座：`分离颜色(Transparent).Alpha` → `置换`（位移 =
  `(采样X × 采样距离, 采样Y × 采样距离) ÷ 深度`，近处宽远处窄）→ `SUBTRACT(置换 − Alpha)`
  ⇒ `被挡`；再 `× (1 − 不受影遮罩) × (深度 < FAR) × 阴影强度` 进 `Mix(MULTIPLY)` 的 Factor。
  与参考实现（`mmt_eyes.py` 的刘海阴影）逐节点同构，差别只有两处：位移量由 `采样距离`
  折算、乘的是全身不受影遮罩。
* 得到的是**贴着轮廓的一条带子**（下巴打到脖子、领口、肩褶、裙摆打到腿），干净、不发花。
  代价（已向作者说明并获同意）：不再有"成片的投影"，只有贴着轮廓的一圈。
* 删掉 2.3.0/2.3.1 的 `深度容差` 整套（常量、场景属性、面板旋钮、探针扫描口径）——
  新算式不需要容差；默认值随之改成 **阴影强度 1.0、采样距离 30（1080p 像素）、
  阴影色 (0.45,0.48,0.66,1)**。
* `connect()` 现在还会打开视图层的透明通道（`use_pass_transparent`）并把头发/前发/描边壳
  材质设成 `BLENDED`（否则透明通道上是 0，带子根本画不出来）；`disconnect()` 全部还原。

### ② 不受影遮罩从「脸」扩到「脸 + 眼 + 头发」

* AOV 改名 `MBTs_Face` → **`MBTs_NoShadow`**（组输入插座同名）：写白在脸、眼（含
  `白目 / 星目 / 目光 / 目光2 / 目2` 这类零件）、眉睫、头发（含前发与两者的描边壳）上。
* 认材质除了眼透那张名表，**再按名字关键字兜一遍**（`颜/顔/脸/臉/面/face/目/eye/瞳/睫/眉/brow/lash/发/髮/髪/毛/hair`，
  `mmd_edge.` 前缀先剥掉）—— 作者那次眼睛上的带子就是名表没认出的 `白目/星目/目光/目2` 漏出来的，
  实测写白的材质从 7 个涨到 20 个、遮罩内漏影从 8 像素降到 **0**。
* 组里遮罩走**一刀切** `GREATER_THAN(遮罩, 0.2)` 再取反：眼睛/睫毛是半透明混合，AOV 是预乘过的，
  实心处只有 0.5–0.95，直接取反会在眼睛上留一条 5%–15% 的带子。

### ③ 实测与判据

* 全身扫描（512×512，奥黛塔 黑天鹅，一盏太阳，阈值 0.02）：采样距离 10 / 20 / 30 / 45 / 60
  → 1427 / 1983 / **2275（默认）** / 2528 / 2637 像素，最大差 0.2314–0.2902。
* 头部特写（1920×1080）：带子 4358 像素，**脸、眼睛、头发上 0 像素**。
* 确定性核对：位移归零时画面**逐像素不动**（最大差 0.0000）；同一设置连渲两张只差 1 个最低位。
* `stale_reason()` 多认两种旧组：`Transp` 插座没接线（带子恒 0）、4.5 上 `Displace` 的
  `X/Y Scale` 还是 0.0。
* `tools\audit_mmt_toon.py`：插座清单加 `Transp`、去掉 `深度容差`，新增「组里没有 2.3.1 那套
  深度容差」「用的是与眼透同一套算式（Transp 在 + 有 `SeparateColor` + 恰好 1 个 `Displace`）」。
* 三语 `MANUAL`、`RELEASE-2.3.2`、`HANDOFF`、`README`、`PUBLISH` 与版本号（2.3.1 → 2.3.2）同步。

## 2.3.1 —— 投影阴影：去掉「÷深度」、容差按深度成比例、脸上不落影子

> 作者原话：「效果太差了（要的是与脸阴影一模一样，且投射效果一定要好），且阴影不能在脸上参与」。
> 2.3.0 那版影子是「位移 = 采样距离 ÷ 深度」，面板 20 像素实际只剩 5 像素左右 ⇒ 细得像贴边描边。
> 这一版把三件事一起改了：**位移直接就是屏幕像素**（成片投影）、**深度容差按深度成比例**
> （换模型大小不用重调）、**脸上不落影子**（吃眼透那张脸部 AOV）。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show 69d9f5a:github/MikuMikuToon/RELEASE-2.3.1.md`（`.en` / `.ja` 同理）。

### ① 位移不再打折扣：`采样距离` 直接就是屏幕像素

* 删掉 `÷ 深度` 那一步（`Displace` 的位移向量 = `采样X/Y × 采样距离`）—— 2.3.0 里
  「近处影子大、远处小」看着讲究，实际把 20 像素压成约 5 像素，影子退化成轮廓描边。
* `采样距离` 改为**按 1080p 高度算的像素**，换分辨率自动折算（`reference_scale()`：
  `max(1, 渲染高度 × 百分比/100) / 1080`）。512×512 预览里面板 60 → 节点 28.444。
* 默认值随实测重定：**阴影强度 1.0、采样距离 60、深度容差 0.03、阴影色 (0.45,0.48,0.66,1)**。

### ② 深度容差按深度成比例

* `occluded = clamp(深度 − 位移后深度) > 深度容差 × 当前深度`（新增 `运算.012`）。
  MMD 模型大小差得远，绝对阈值换个模型要么把曲面自身起伏当遮挡（整个人压暗）、
  要么什么都挡不住；成比例之后同一套参数在 512 预览与 1080p 正片里手感一致。

### ③ 脸上不落影子（吃眼透的脸部 AOV）

* 节点组新增第 9 个输入插座 `MBTs_Face`（与眼透那张脸部 AOV 同名，`relink()` 按同名自动接上）；
  组里 `有效 = gate × (1 − MBTs_Face)`。**没有这张 AOV 时插座是黑的** ⇒ 遮罩原样通过，
  不会误伤整张画面。
* `connect()` 之前会先 `ensure_face_mask()`：视图层没有 `MBTs_Face` 就借眼透那套认材质 + 写 AOV
  补一张（并记住是自己建的）；`disconnect()` 时若眼透没在用，就把它删掉。
* 实测（奥黛塔 黑天鹅，512×512）：影子总共动了 1827 像素，**落在脸上 7 像素 = 脸/头发交界的
  抗锯齿描边**（AOV ≈ 0.5，取反后还剩半个影子），不是真的落影。

### ④ 判据、工具与文档跟着改

* `stale_reason()` 多认两种旧组：`MBTs_Face` 插座**没接线**（脸上会落影子）、
  `深度容差` 直接进 `GREATER_THAN`（2.3.0 的绝对阈值算式）—— 撞上就删掉重搭。
* `tools\audit_mmt_toon.py`：插座清单加 `MBTs_Face`，多一条「有脸部 AOV 时它接进了投影阴影节点」。
* 三语 `MANUAL` 的投影阴影一节按新算式与新默认值重写（参数手感表换成 30/60/90 × 0.03/0.08 实测）。
* 节点组规模：**18 个节点 / 30 条连线 / 9 个输入插座**。

## 2.3.0 —— 拆掉材质侧「阴影（明暗分界）」，换成合成器里的屏幕空间「投影阴影」

> 作者原话：「去除原本的阴影系统，换装与脸部阴影相同的处理方法投射阴影」。
> 这一版把**材质侧那套明暗分界整个拆掉**（卡渲组里 11 个插座、整条"水平条带 + N·L + 渐变查表"
> 支路、材质树里的查表链、MMD 环境色染暗部、`mmt_light.py` 全部删掉），改由**合成器**里一颗
> 屏幕空间节点组负责自遮挡阴影 —— 跟眼透的「刘海阴影」是**同一套做法**（渲染层 `Image` + `Depth`、
> 按主光在屏幕上的方向平移、比深度）。**默认关**，不点它出图与 2.2.2 **逐字节一致**。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show e63ca94:github/MikuMikuToon/RELEASE-2.3.0.md`（`.en` / `.ja` 同理）。

### ① 材质侧「阴影（明暗分界）」整段拆除

* `mmt_shading.py`：`INPUTS` 删掉 11 个插座（`反差 / 暗部色 / 暗部深浅 / 受光方向 / 分界宽度 /
  分界暖边 / 暖边色 / 渐变遮罩 / 渐变强度 / 光照方向 / 跟随光源`）；三套预设（一键卡渲 / 冷调 /
  夜色暖）里的阴影键一并删；`SHADOW_OFF` / `SHADOW_ON` / `shadow_values()` 整段删。
  建组函数里那条 134 行的遮罩支路（相机空间条带 → N·L → 渐变查表 → 暖边 → 上阴影）删掉，
  **只留 `geometry` 节点**（细节法线要借它的 `Incoming`）；底色链只剩「亮度 → 色调」两层，
  高光与细节法线改用它的输出接回去。
* `mmt_materials.py`：`_toon_mask_chain()`（94 行、10 个 `mmt_toon_*` 节点）与
  `_ambient_dark_tint()`（把 MMD 环境色染进暗部）删掉；`apply_preset()` 去掉 `shadow=` 形参；
  `set_shadow()` 删除。**`mmt_toon_tex` 是另一件事**（`mmt_util.TOON_TEX`，MMD 渐变贴图那张图节点），
  不在这条链里、继续保留。
* `__init__.py`：面板上 `[✓] 阴影（明暗分界）[应用]` 与「阴影跟随光源」两个控件、
  场景属性 `mmt_shadow_on` / `mmt_shadow_follow_light`、算子 `mikumikutoon.set_shadow`、
  `before_render` 里那句 `mmt_light.sync()`、看门狗里的同步段、`_world_fingerprint()` 全部删。
* **`mmt_light.py` 整份删除**（挑主光 / 算方向 / 渲染前按 N·L 同步），6 个调用点一并清掉。

### ② 新模块 `mmt_shadow.py`：合成器里的屏幕空间「投影阴影」

* 面板一整块 `▼ 投影阴影（屏幕空间）`：`[投影阴影]` / `[关掉]` 两态 + 四个旋钮
  （**阴影强度 0.7 / 采样距离 20 像素 / 深度容差 0.03 / 阴影色 (0.55,0.60,0.78,1)**）。
  "开没开着"看合成器里那颗节点在不在 —— **没有总开关属性**；四个旋钮只在开着时才画出来。
* 算式（与眼透同一套）：渲染层 `Image` + `Depth` → 深度按**主光屏幕方向的单位向量 × 采样距离
  ÷ 深度**平移（`Displace`）→ `clamp(当前深度 − 平移后深度) > 深度容差` 即被遮挡 →
  `有效 × 阴影强度` 用 `Mix(MULTIPLY)` 染上阴影色。**天空（深度 = 无穷远）不参与**，
  所以迎光轮廓不会糊出一圈假影子；`深度容差` 滤掉斜面自比。
* 每帧（渲染前处理器 + 每 0.25 秒的看门狗）只**读**，写全在主线程 —— 2.2.2 那条纪律不变。
* **与眼透共存**：两条链自动串成 `渲染层 → 投影阴影 → 眼透 → 输出`；眼透会删掉并重建
  渲染层节点，`relink()` 按同名插座把 `Image` / `Depth` 一起接回去。

### ③ 判据与体检跟着改

* `mmt_shading.stale_group()` 从"只判缺插座"改成**对称差**（`wanted ^ _input_names(group)`）：
  否则拆掉插座之后，旧组因为"不缺"而永远不被重搭，明暗分界会留在老场景里、面板却控制不了它。
* `tools\audit_mmt_toon.py`：第 ⑩ 段换成「投影阴影 / 细节法线」检查（插座拆净、没有总开关属性、
  两个算子注册、默认不挂合成器、接上后 `Image`/`Depth` 都有线、关掉后摘净且 `use_pass_z` 复原）。
  `tools\check_ambient.py` / `diag_shadow_chain.py` / `probe_mask.py` 三份作废删除。

### ④ 默认出图逐字节不变（硬证据）

* `_scratch\prove_noop.py` 把 HEAD 与工作区各装一份、同参数实渲 `奥黛塔 黑天鹅.pmx`，
  出图 sha256 都是 `618a4c587761f7fa897ecaf818b9c59b9d3a81930e9b9e4bb9b7f40f2436698f` ⇒ **NOOP_PASS**。
  原因很直接：拆掉的 `SHADOW_OFF`（`暗部色 (0.42,0.50,0.86,1.0)` / `亮度 1.05` / `反差 0.00` /
  `暗部深浅 0.00` / `渐变强度 0.00`）与 `PRESETS[0]`「一键卡渲」里那五项**逐字相同**。

## 2.2.2 —— 修 GUI 下按渲染会崩（渲染作业线程上写 RNA）+ 撤掉「刘海阴影」的模糊

> 崩溃现场：动画 / 批量渲染时 Blender **整个进程消失**，`%TEMP%\Oxxxx.crash.txt` 里是
> `EXCEPTION_ACCESS_VIOLATION`，栈顶 `note_cmp_for_queue_fn` ← `BLI_gset_ensure_p_ex`
> ← `wm_event_add_notifier_intern` ← … ← `RE_RenderAnim` ← `render_startjob` ← `do_job_thread`。
> 原因：**`render_pre` 在 GUI 里跑在渲染作业线程上**（只有 `-b` 在主线程），插件在那条路上
> 直接写节点插座 ⇒ 每次写 RNA 都往 `wm->runtime` 那个**没有加锁**的通知队列里插节点，
> 与主线程删节点撞车、GSet 结构被写坏。**面板、出图、`blender -b` 的行为一个都没变。**
> 另一件事是作者实拍反馈「与原眼透插件的阴影不一样了」：2.2.1 给「刘海阴影」加的模糊把
> 5 像素宽的硬边摊薄了（实拍就是"太淡 + 太糊"），这一版**照原眼透插件的接线整段撤掉**，
> 节点组回到 **16 节点 / 28 连线**。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show d500e7c:github/MikuMikuToon/RELEASE-2.2.2.md`（`.en` / `.ja` 同理）。

### ① 渲染前处理器改成「非主线程只读」

* `mmt_compat.py` 新增 `on_main_thread()`；`__init__.py` 的 `before_render` 在新线程上判断出
  自己不在主线程时，**只做只读核对**（`mmt_integrity.verify()`）+ 打一句提示（同一状态只报一次）
  就 `return`，一个字节都不写。
* 判断依据：`blender -b` 下 `render_pre` 在主线程、GUI 下在渲染作业线程 —— 崩溃栈里的
  `do_job_thread` 与 Python 侧 `mmt_light.py` 的同步函数 / `__init__.py` 的 `before_render`
  两帧就是这么对上的。

### ② 新增主线程看门狗（`bpy.app.timers`）

* `_watchdog_timer` 每 `WATCH_INTERVAL = 0.25` 秒一拍：`_world_fingerprint()` 没变就**什么都不做**
  （不写、不发通知）；每 `WATCH_DEEP_EVERY = 8` 拍（约 2 秒）做一次全量核对，把被手动改坏的
  插座值纠回来；`bpy.app.is_job_running("RENDER")` 为真时整拍跳过；`-b` 下不挂。
* 跟随光源、损毁（防盗）节点、旧版署名擦除照旧 —— 只是改由主线程在渲染前后保持最新。
* 顺带把两处"白写"去掉：`mmt_light.sync()` 与 `mmt_damage.set_factor()` 都是「值没变就不写」
  （方向容差 `1e-4`），`mmt_light.target_point()` 从"按材质各扫一遍物体"改成只遍历一遍。

### ③ 「刘海阴影」撤掉 2.2.1 加的模糊

* 对着三份参考产物逐节点量过 —— 装机版 `MMT_EyesAlpha` 插件自带的 `MMT_EyesAlpha.blend`、
  `MBTsData\MBTsEyes.blend`、备份里的 `MBTs-EyesAlpha.blend` —— 那颗组都是 **16 节点 / 28 连线**，
  `|置换(Transp) − Transp|` 后面**直接**乘脸遮罩，**那条路上没有模糊节点**。2.2.1 插的
  「阴影模糊」（半径 = 画面长边的 2%）是唯一偏离：5 像素宽的硬边被摊薄，实拍就是
  「太淡 / 几乎看不见」加「太糊 / 比原来软」。
* `build_group()` 的接线照 2.2.0 复原（`运算.003 → 运算.004` 直连），节点组回到
  **16 节点 / 28 连线 / 12 个输入插座**；`SHADOW_BLUR`、`set_blur_radius()` 整个删掉，
  `BLUR_NAME` 改名 `LEGACY_BLUR_NAME`（只剩给重搭判定认旧组用）。
* 2.2.1 / 2.2.2 存下来的场景（组里带着那颗模糊）再点一次「眼透」会被认出来、删掉重搭；
  `stale_reason()` 现在管两种旧算式：**带模糊的**、以及 **4.5 上 `X/Y Scale` 还停在 0.0 的**。

### ④ 实测

* 无头逻辑探针 `probe_logic.py` **29 项**：XF Blender 4.5.12 与 Blender 5.2.0 各 `fail=0`。
* **GUI 端到端 21 项**：`render_pre` 确实跑在 `Dummy-1` 线程上；两次动画渲染期间哨兵值
  `(0.25, 0.25, 0.25)` 原样未动（渲染线程上一个字节都没写）；看门狗全程在主线程；**Blender 没崩**。
* 装机后 `audit_mmt_toon.py`：2593 行日志 **0 个 FAIL**。
* `check_shadow_light.py` 里那条唯一的 FAIL，用**改前的源码**跑出逐位相同的数字（xf4.5 与 5.2
  都一样）⇒ 既有现象、与本次无关（有效的那条「转灯 180° 明暗跟着变」三种组合都过）。
* 眼透对着参考实现比了两遍（`_scratch\probe_eyes_match.py`）：**Blender 5.2 / 4.5.13 / XF 4.5.12
  三个版本都是结构差异 0 处、出图逐像素一致**（最大差 `0.0039` = 1/255，就是抖动噪声）。
* 旧组自动重搭（`_scratch\probe_eye_upgrade.py`）：把 2.2.1 / 2.2.2 那种旧组（17 节点 / 29 连线，
  带模糊）+ 一个坏组节点塞回场景，再点一次「眼透」⇒ 重搭成 **16 / 28**、阴影路上没有中间节点、
  坏节点被清掉，三个版本都 `FAILS = 无`。
* 「刘海阴影」这一路是通的（`_scratch\probe_eye_shadow.py`）：开关它出图**差 4096 像素**
  （最大差 5.2 上 `0.0196` / 4.5 上 `0.0275`），不是恒为 0 的死路。

### 验证

* `_scratch\prove_noop.py`：默认行为与 2.2.1 **逐字节一致**（`NOOP_PASS`）。
* 三环境审计 **各 92 项 / FAIL=0**、`compat_validate.py` 8 个 `CM_PASS`、`multirun.py --rounds 2`
  `MULTIRUN_PASS`、打包器 `--verify` 三处 `failures=0`、`check_github_docs.py` `problems=0`。

## 2.2.1 —— 眼透实拍修正：强度改 0.4、「刘海阴影」加模糊、修 4.5 上阴影恒为 0

> 作者实拍反馈：**「眼透强度默认应该是 0.4，且脸部阴影消失了」**。
> 这一版只动「眼透」的算式与数值，**面板一个按钮都没变**；用 2.2.0 存下来的场景
> 不用手动清 —— 再点一次「眼透」时插件会认出旧组、自动重搭。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show 34303a1:github/MikuMikuToon/RELEASE-2.2.1.md`（`.en` / `.ja` 同理）。

### ① 强度固定 1.0 → 固定 0.4

* 参考实现里那个插座带的旧值就是 **0.4**；2.2.0 为了"看得见"写死 1.0，实拍偏浓 ——
  已经看得见的眼睛会被自己的贴图再乘一次、明显压暗。现在每次接上都按 **0.4** 写一遍
  （`STRENGTH_VALUE = 0.4`）。

### ② 「刘海阴影」后面加一颗模糊，硬边变柔和的带

* 那一路的差值本身只有 **5 像素宽的一条硬边**（位移几个像素再减回去），逻辑对、实拍几乎看不出来，
  作者反馈就是"脸部阴影消失了"。现在在差值后面加一颗 `CompositorNodeBlur`
  （节点名 **「阴影模糊」**，`set_blur_radius()` 按画面长边的 **2%** 折成像素写进 `Size` 插座，
  同时写 4.5 那代才有的 `use_relative` / `factor_x,y` 相对属性）。
* **糊在乘脸遮罩之前**，阴影不会溢到头发上。
* 实测（`奥黛塔 原模型.pmx` / Blender 5.2 / 对准脸部，`_scratch\probe_eye_shadow.py`）：
  「刘海阴影」这一路 **2165 → 5390 像素**（强度 0.4、近景）、**494 → 1156**（远景）；
  最大差 0.2392 → **0.1569**（近景）、0.2275 → **0.0588**（远景）—— 变宽、变柔。
* 节点组因此变成 **17 节点 / 29 连线**；模糊半径没留面板开关，想改就在合成器里改那颗节点的 `Size`。

### ③ 修 4.5 上「刘海阴影」恒为 0（置换节点的 X/Y Scale 默认 0.0）

* 4.5 的置换（位移）节点比 5.x 多 `X Scale` / `Y Scale` 两个乘数插座，**默认 0.0** ⇒ 位移等于没做 ⇒
  `|置换(Transp) − Transp|` 恒为 0 ⇒ 那一路上 4.5 **永远 0 像素**（5.x 没这两个插座，所以一直正常）。
  建组时显式写 1.0（`for axis in ("X Scale", "Y Scale")`，插座不存在就跳过）。
* 实测（Blender 4.5.13 LTS，同一探针）：那一路 **0 → 5006 像素**（近景、最大差 0.1569）、
  **0 → 1084**（远景、0.0627），与 5.2 上的读数对齐。

### ④ 旧场景里的旧节点组会自动重搭

* 组是按名字取的，而 2.2.0 存下来的 .blend 里那颗 `MMT眼透_Beauty` **名字一样、内容却是旧算式** ——
  光看名字会一直用旧的，实拍就是"改了也没效果"。现在 `eye_group()` 名字对上之后还会看
  「阴影模糊」在不在：不在就把树里的旧组节点摘干净（`drop_eye_nodes()`，2.2.1 起连
  `node_tree` 已被删的坏节点一起认）、删掉旧数据块、重搭一个**同名**新组
  （名字要先腾出来，否则新组会变成 `MMT眼透_Beauty.001`）。
* 验收：`_scratch\probe_eye_upgrade.py`（删掉组里的模糊节点模拟 2.2.0 的 .blend、再塞一个坏组节点，
  然后重跑一次「眼透」）⇒ 重搭后 17 节点、同名、树里只剩 1 个组节点、坏节点被清掉，**FAILS = 无**。

### 验证

* `_scratch\prove_noop.py`：不点眼透时的默认行为与 2.2.0 **逐字节一致**。
* 三环境审计 **92 项 / FAIL=0**、`compat_validate.py` 8 项 `CM_PASS`、`multirun.py --rounds 2`
  `MULTIRUN_PASS`、打包器 `--verify` 三处 `failures=0`、`check_github_docs.py` `problems=0`。

## 2.2.0 —— 眼透（眼睛透过刘海）+ 去掉强制署名水印 + 修「选中父空物体点了没反应」

> **「眼透」要点一次按钮才生效**，不点不动画面；**强度固定 1.0**，菜单里没有滑块
> （旧的「眼透强度」滑块与场景属性 `mmt_eye_strength` 都取消了）。
> **强制署名水印整个功能已删掉**：渲染出的画面里不再有插件加的字。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show 137cebc:github/MikuMikuToon/RELEASE-2.2.0.md`（`.en` / `.ja` 同理 —— 2.2.0 当时没打标签，用提交号）。

作者要求：**做眼透**（MBTs-EyesAlpha 那份只读研究在 `HANDOFF.md` 附录 B）。

### 新增「眼透」（眼睛透过刘海）

* 面板新增一整块**「眼透」**：一个主按钮一次做完三步 —— **认材质 → 写 AOV → 接合成器**；
  开着的时候多一个**「关掉眼透」**，另有**「重新认材质」**「只写 AOV」两个小按钮。
* 折叠区**「材质名（认错了改这里）」有 8 个可手填槽位**：脸 / 头发 / 前发 / 眼 / 眉 / 睫 /
  头发描边 / 前发描边。
* 原理：三个 Shader AOV 当**遮罩**（`MBTs_Face` / `MBTs_Eyes` / `MBTs_EyesAlpha`），
  合成器里一个节点组 **`MMT眼透_Beauty`** 把画面乘上眼睛贴图（权重 = 眼睛遮罩 × 强度），
  另一路用**位移求梯度**算「刘海阴影」，最后过泛光。
* **节点组从这一版起由 Python 现场生成**（16 节点 / 28 连线 / 12 输入插座），插件不再带
  `.blend` 资产 —— 因为 zip 里只许放代码（`clean-room\MikuMikuToon` 目录里根本没有
  `MikuMikuToonData\`，打包器发出去的就是它）。
* 材质名清单从 11 项收到 **8 项**（去掉「几何描边」「发+」「发+ 描边」——
  这三组在 8 个真模型上**从没认出来过**，留着只是白占面板位置）。

### 眼透的性能：贵在哪儿、改了三处

* 实测（1280×720 / 16 采样 / 安柏，`_scratch\bench_eyes.py`）：不开眼透 **0.241 s**，
  开着眼透 **0.493 s（×2.08）**。钱花在三处 —— 末尾那颗 **Fog Glow / High 辉光 0.138 s**、
  三个 **AOV 0.053 s**、**深度 + 透明两个渲染通道 0.023 s**；
  置换与「发材质改透明混合」**不要钱**（0.492 / 0.509 s，与 0.493 s 无差别）。
* **① 辉光质量 High → Low**：同一套 Fog Glow 算法，同轮实测 0.458 → 0.393 s
  （省 0.068 s，完整体 ×1.90 → ×1.63）。画面差 ≤1/255：`Threshold = 1.0` 之下
  画面最亮只有 119/255、**0 个像素过阈值**，0.02 阈值下两张图 **0 像素不同**。
  ⇒ 完整眼透 **×2.08 → ×1.62**（机器负载有 ±8% 抖动，报告里按 ×1.6~1.7 说）。
* **② 不再自动打开 3D 视图实时预览**：以前接上眼透就把视图的合成器设成 `ALWAYS`，
  于是每次视图重画都要跑整条链（720p 一次 **0.169 s**，鼠标一转就掉帧；辉光降到 Low 后 0.066 s）。
  现在改成面板上的 **`[ ] 视图实时预览`**（默认关，想边调边看再勾上）；**渲染出图与它无关**。
* **③ 「关掉眼透」现在把改过的设置还回去**：三个 AOV、`use_pass_z` / `use_pass_transparent`
  两个通道、发材质的混合模式与透明重叠、材质上那三组 `ShaderOutputAOV` 节点 —— 全部还原。
  以前关掉之后仍要多付 **×1.34** 的渲染钱（0.324 s vs 0.241 s，因为 AOV 和两个通道留在视图层上）。
  实测（芙宁娜泳装改，720p / 16 采样）：基准 **0.501 s** → 接上眼透 **0.678 s** → 关掉 **0.505 s**。

### 去掉「强制署名水印」（2.2.0 起整个功能不再存在）

作者要求：**把强制署名水印这个功能去掉**。于是这一版把这条链上的东西全部拆掉：

* **渲染不再烧字**：渲染前处理器（原 `force_watermark`，现名 **`before_render`**）不再碰
  `render.use_stamp` / `stamp_note_text` / 那十几个 `use_stamp_*` 开关。它现在只做两件事：
  **同步光照**（`mmt_light.sync`）与**完整性不过时损毁画面**。
* **旧场景里的署名会被擦掉**：≤2.1.0 把 `渲染 MikuMikuToon - BVan` 写进了场景的
  `stamp_note_text`（存在 .blend 里）。升级后按下渲染前、以及点一次「一键卡渲」时，
  插件会把这一行清掉。那行字串只以常量 **`LEGACY_CREDIT`** 的形式留着 —— 唯一用途是"认得它、好擦掉"。
* **面板上的完整性告警块没了**：以前校验不过会在面板顶部弹红框、写着水印被改成了什么；
  现在不再弹（画面上已经没有可改的水印）。`integrity_warning()` / `apply_watermark_style()` /
  `mmt_integrity.credit_text()` / 两个 `CREDIT_*` 常量一并删除。
* **四个老场景属性不再注册**：`mmt_stamp_on` / `mmt_credit_text` / `mmt_credit_alpha` /
  `mmt_credit_notice_shown`（面板上从 1.8.1 起就没有它们了，这次连属性一起删）。
* **插件不再动你渲染的署名/元数据开关**：老版每次渲染前会把十几个 `use_stamp_*` 全关掉，
  其中几个决定 PNG 里写不写元数据（渲染时间、帧号…）。现在完全按你自己的 Blender 设置走
  —— 默认设置下 PNG 会带渲染时间等元数据，这是 Blender 原生行为，不是插件加的。
* **完整性校验本身还在，而且还在管事**：清单三态（正常 / 被改过 / 没有清单）照旧，
  只不过校验不过时**只有损毁画面这一档**（像素化 + 压色）—— 以前"水印变红字"那半条提示没了。
  自己改了代码想恢复正常出图：重跑 `tools\install_mmt_toon.py`（或重新装 Release 里的 zip）重算清单。
* **许可没有改**：`LICENSE` 仍是 **GPL-3.0 + §7 署名附加条款**，署名要求本身还在
  （发布作品时照旧注明 `渲染 MikuMikuToon - BVan`），只是插件**不再用技术手段强制**。
* 相关工具一起改了：`tools\package_mmt_toon.py`（出包前查"源码里不许再出现那一套"+ `--verify`
  改成检查"一个署名都不烧、旧署名会被擦掉、损毁照旧生效"）、`tools\audit_mmt_toon.py`
  （署名断言换成"没有水印 + 损毁"）、`tools\check_glow_uniform.py`（量泛光时挂回的是 `before_render`）、
  `_scratch\render_real.py`（prove_noop 两边都把处理器摘掉，比的才是真正的卡渲输出）。

### 修：选中父空物体时「点了没反应」

* MMD 模型导入后点选它，选中的是**父空物体**（`obj.data is None`），旧代码把它过滤掉
  ⇒ 目标列表为空 ⇒ 一键卡渲 / 眼透都像没反应。
* 现在 `mmt_util.mesh_targets()` 把选中项**摊平成网格**（并退回"子物体是这个空物体的网格"），
  再按名字去重。
* ⚠️ **这是行为变更**：`target_objects()` 是卡渲、阴影、细节法线、眼透**共用**的入口，
  所有走它的功能，目标集合都变成"摊平后 + 去重"。

### 版本号抬到 2.2.0（正式版，不再带 alpha）

`bl_info` 从 `(2, 1, 0)` 抬到 `(2, 2, 0)`；打包器的 `RELEASE_LABEL` 由 `"alpha"` 改成 `""`
⇒ 包名 **`MikuMikuToon-2.2.0.zip`**、标签 `v2.2.0`、版本说明文件名 `RELEASE-2.2.0.md`。
（`2.2.0-alpha` 那份包与说明是这一版的前身，从未发布过，已被这次的 `2.2.0` 取代。）

### 验证情况（如实写）

`_scratch\smoke_mmt.py` 对着 `C:\Users\zhouh\Desktop\806\安柏\安柏.pmx` **两个版本全过**
（`FAILS = 无`）：眼透后画面确实变了 = Blender 5.2 **995 像素 / 最大差 0.2667**、
Blender 4.5 **950 像素 / 最大差 0.2667**（改前 5.2 是 1088 —— 辉光降到 Low 后阈值边缘
约 90 个像素的差 ≤1/255，最大差没变）；关掉之后**回到原样 0 像素**。

性能读数（`_scratch\bench_eyes.py`，安柏，1280×720 / 16 采样，同一轮内可比）：

* 不开眼透 **0.241 s** → 开着眼透 **0.493 s（×2.08）** → 改完 **0.390 s（×1.62）**。
* 关掉眼透之后**仍多付 ×1.34**（0.324 s，AOV 与两个渲染通道留在视图层上）—— 现在
  「关掉眼透」把它们还回去。`_scratch\probe_eye_restore.py`（芙宁娜泳装改，720p / 16 采样）：
  基准 **0.501 s** → 接上 **0.678 s** → 关掉 **0.505 s**，动过的 **9 处设置全部还原**。

去掉水印**没有动画面的算法**：`_scratch\prove_noop.py` 把两边的渲染前处理器与署名/元数据开关
都归零后对比，出图 **逐字节一致**（`NOOP_PASS`，sha256
`618a4c587761f7fa897ecaf818b9c59b9d3a81930e9b9e4bb9b7f40f2436698f`）。第一次比出来 `NOOP_FAIL`
是**元数据**而不是画面：老版一键卡渲会把 15 个 `use_stamp_*` 开关全关掉（其中几个决定 PNG
写不写 `tEXt` 块），新版本不再碰它们 ⇒ 两张图解压后的扫描线字节完全相同、只多了 7 个 `tEXt` 块。

整版认证这一轮跑齐了（都在 `C:\Users\zhouh\Desktop\BGI4.5` 下、对着打好的
`dist-clean\MikuMikuToon-2.2.0.zip`）：
`audit_three_env` → 隔离 5.2 / 真实 5.2 / 真实 XF4.5 各 **ok=92 ｜ FAIL=0**；
`compat_validate` → 8 个环境 × 6 项 **CM_PASS**；`multirun --rounds 2` → **MULTIRUN_PASS**；
`package_mmt_toon.py --verify` → 三个 Blender **failures=0**；`check_github_docs` → **problems=0**。

## 2.1.0-alpha —— 两个开关：阴影系统 / 细节法线系统（默认都关）

> **不改默认出图**：两个开关**默认都是关**的，出厂画面与 2.0.1-alpha **逐字节一致**
> （`_scratch/prove_noop.py` 实测：两张图 sha256 相同）。开不开由用户决定。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show v2.1.0-alpha:github/BV-Toon/RELEASE-2.1.0-alpha.md`（`.en` / `.ja` 同理——那时仓库还叫 `github/BV-Toon`）。

作者要求：**加回阴影**，并且**给阴影系统、法线系统各做一个单独的开关**。

### 阴影（`卡渲` 区块：`[✓] 阴影（明暗分界）` + `[应用]`，默认关）

* 开档 = 2.0.0-alpha 那套（暗部色 (0.14,0.17,0.34)、亮度 0.75、反差 0.30、暗部深浅 0.75、
  渐变强度 1.00）；关档 = 2.0.1-alpha 的涂抹平涂。**两个来源一起切**：只关组里的分界，
  MMD 模型（几乎都带 toon01~10）的暗部会改由渐变贴图决定。
* 实测（奥黛塔 黑天鹅，420×560 同机位）：暗部(<0.35) 44.4% → 49.1%，36718 个像素变化（最大差 0.242）；
  **开→关之后与默认逐像素一致（0 个像素不同）**。
* 切换时会跟着重跑一次「按模型自适应曝光」：开档亮度 0.75，不重量的话关回来差 0.04。

### 细节法线（`其它设置`：`[✓] 细节法线（头发/金属）` + `[强度]` + `[应用]`，默认关）

* 新模块 `mmt_detail.py`：从**底色贴图**现算细节法线图（内存里算，不落盘），只喂**一层加法反光**。
* 判据只看**材质名**（`髪/发/毛/hair`、`金属/金/銀/宝石/metal/gem…`）—— 实测球面模式 2 的材质里
  有皮肤（`肌1_s`）、眼睛（`目`/`目光`）、指甲，按元数据判会把它们也糊上。
* 算法：掩码归一化模糊 `blur(f·m)/blur(m)` + σ 跟边长走（/512 与 /32）+ 离 alpha 边界 8px 内羽化到 0
  + **绝对增益**（平的贴图算出平的法线图）。依据见 HANDOFF 第二节那一轮实验。
* 实测：奥黛塔 黑天鹅接上 8 个材质（前髪/髮/髮饰/髮饰_s/髮+/金属/金属2/宝石），6511 个像素变化
  （最大差 0.61）；关掉后逐像素一致、连线与现算的图都清掉。
* **如实说**：这类"平涂 + 软渐变"的头发贴图内部几乎没有发丝级结构（σ1–4 的能量只有值域的 0.26%），
  头发上得到的是柔和细节反光，不是发丝浮雕 —— 默认关的原因。

### 顺带修掉

* **旧 .blend 里的旧接口卡渲组会让新插座静默失效**：现在 `shading_group()` 会认出来、改名让位、
  现场重建当前版，`apply_preset` 把材质上的组节点指过去（老场景重跑一次一键卡渲即可）。
* 面板 8 个按钮；`audit_mmt_toon.py` 新增第 ⑩ 段（开关默认值 / 两档值 / 组插座 / 平涂→平法线 /
  分类判据 / 真材质上接得上摘得掉）。

### 许可与署名对齐（作者指示：改许可，代码不动）

`LICENSE` §7 三语 + `MANUAL`/`README` 三语 + `HANDOFF.md`（原 `LOG.md`）共 25 处，把"发布作品时须注明"的串
改成插件实际烧的 **`渲染 MikuMikuToon - BVan`**；两份 `LICENSE`（根 + github）保持逐字节一致。
`CHANGELOG` / `HANDOFF` / 旧 `RELEASE-*.md` 里的旧串是历史，保持原样。

### 清掉从来没被用过的节点组资产

`MikuMikuToonData/MikuMikuToonShading.blend`（661 KB，组名还叫 `BVToon_Shading`）**从来没被加载过**
（代码找的是 `MikuMikuToon_Shading`），着色组一直是现场生成的；说明书那句"打开就能手改着色"是假的。
现已删除：代码去掉资产加载路径、`mmt_integrity` 只清单顶层 `.py`、删掉早已停摆的
`tools/build_assets*.py`（含镜像）。**包 0.19 MB → 0.08 MB，出图逐字节不变**（`prove_noop`）。

### 兼容性实测：24 个 MMD 模型（这一轮**没改渲染行为**）

* 无导入失败 / 无丢几何 / 无发黑；亮度 +12~+24%（+20% 上下属正常），近黑普遍 1% → 0%。
* "变黑像素"只有兔子流 73、阿芙2.0 13（其余 0）；"丢贴图"全是模型包自己缺文件。
* 探针：**副纹理（球面模式 3）库里 0 个材质**（插件里那条 0.3 分支是死代码）、球面乘算仅 2 个模型用、
  名字命中 `肌` 25 / `眉` 21 / `目光` 11 / `髮+` 6 / `目影` 5。
* 唯一还有覆盖面又语义明确的保真项是 `髪+ / 发+`（7 材质 / 5 模型，MMD 里是加算层），
  但 EEVEE Next 没有材质级加算混合，先定近似方案再量 —— 数据留在 `HANDOFF.md` 附录 A，下一轮做。

### 阴影受光源影响（作者要求）

明暗分界从"跟灯光无关的相机空间条带"改成真 **N·L**（世界空间法线 × 指向光源的单位向量），
顶光/侧光/背光不一样。面板新增「阴影跟随光源（N·L）」开关（**默认开**）；主光 SUN 优先、
其次能量最大的灯，没灯就如实退回条带。点「应用」/一键卡渲/**每次渲染前**同步
（借已有的 `render_pre`，不新挂 depsgraph 处理器）。

⚠️ 关键坑：MMD 带渐变贴图时"阴影开档"会把渐变强度设成 1.0，明暗整条走贴图查表
（那条链自己也是相机空间条带）→ N·L 被完全旁路（转灯 180° **0 像素变化**）。
跟随光源打开时让查表让位（写 0），关掉再交回。

实测（奥黛塔 黑天鹅 360×480，SUN 90°→270°）：明暗换边（左右差 −0.0012 → **+0.0008**）、
**14255 像素变化**；关跟随转灯 **0 像素**；阴影关掉与默认**逐像素一致**；没灯时写 0。
验收：`_scratch\check_shadow_light.py`。

### 版本认证（发版当天实测，全部在隔离配置里跑）

`compat_validate.py` **8/8 CM_PASS**（3.6.23 / 4.1.1 / 4.2.23 / 4.5.13 / XF4.5.12 / 5.0.0 / 5.1.0 / 5.2.0）｜
`audit_iso.py --versions 5.2,xf4.5,4.5` **3/3 ok=95 FAIL=0** ｜
`audit_old_versions.py --versions 3.6,4.1,4.2` **3/3 ok=95 FAIL=0** ｜
`package_mmt_toon.py --verify` **failures=0** ｜ `smoke_all_versions.py` **8/8 PASS** ｜
`fbx_all_versions.py` **8/8 PASS** ｜ `multirun.py --rounds 2` **两轮全过、报错 0** ｜
`prove_noop` **逐字节一致** ｜ `check_github_docs.py` **problems=0** ｜
`check_compat_batch.py` 24 个 MMD 模型无系统性兼容问题。

## 2.0.1-alpha —— 去掉阴影，退回 1.10.1 的"涂抹"观感

> **会改变出图**（这是本次目的），与 2.0.0-alpha 不再是同一张画面。代码逻辑一行没改，
> 只动了「一键卡渲」预设的五个值。
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show v2.0.1-alpha:github/BV-Toon/RELEASE-2.0.1-alpha.md`（`.en` / `.ja` 同理——那时仓库还叫 `github/BV-Toon`）。

| 旋钮 | 2.0.0-alpha | 2.0.1-alpha |
|---|---|---|
| 暗部色 | (0.14, 0.17, 0.34) | (0.42, 0.50, 0.86) |
| 亮度 | 0.75 | 1.05 |
| 反差 | 0.30 | 0.00 |
| 暗部深浅 | 0.75 | 0.00 |
| 渐变强度 | 运行时默认 1.0 | 0.00 |

**「渐变强度」是关键那一项。** 阴影有两个来源：组里的暗部分界（反差 + 暗部深浅）与
渐变贴图查表（渐变强度）。MMD 模型几乎都带渐变贴图（含 mmd_tools 自带的共享渐变），
运行时会把渐变强度设成 1.0 —— **只把反差与暗部深浅归零，阴影不会消失，只是换了来源**。
现在两层一起关。

实测（沃雅妮莎）：亮度 0.452 → **0.592**（比原生 +59.6%），对比度 0.263，爆白 21.2%。
"比原生亮 59%" 正是 1.10.2 说明里写的那个数 —— 旧观感如实还原。

副作用（已知未处理）：爆白 21.2%（自适应曝光 25% 才触发，不会自动压暗）；
受光方向 / 分界宽度 / 分界暖边 / 暗部色 四个旋钮随之失效。

## 2.0.0-alpha —— 当前这条线定为 2.0（内容 = 1.10.7，出图不变）

> **先说清楚：这一版代码就是 1.10.7，渲染逐像素不变，变的只有版本号与包名。**
> 进位到 2.0 是因为这条线已经不止是"1.10 的小修补"：MMD 与 FBX 都能卡渲、
> Blender 3.6～5.2 八个版本实测通过、着色层重做过、修掉了会让整个模型变白的 bug、
> 一键卡渲快了三成。
>
> **alpha** = 功能与门槛都齐了，但还没经过长期实际使用；面板按钮与预设名、默认观感
> 在正式 2.0 之前还可能调整。
>
> 版本说明（已按「只留当前版 + 上一版」清掉）：要看用 `git show v2.0.0-alpha:github/BV-Toon/RELEASE-2.0.0-alpha.md`（`.en` / `.ja` 同理）。

### 2.0 这条线有什么（相对早期 1.0 系）

| | 内容 |
|---|---|
| MMD 与 FBX 都能卡渲 | 通用材质层：非 MMD 模型从 Blender 原生节点树推导底色贴图/底色/透明度，并自建描边（反向壳）。MMD 仍走 mmd_tools 的边缘预览 |
| Blender 3.6 ～ 5.2 | 最低版本从 4.3 下探到 3.6。节点组接口新旧两套 API、合成器混合节点、Glare 输出插座、老版 mmd_tools 无 `texture_rel_path` —— 四处差异都收进 `mmt_compat` |
| 着色层重做 | MBTs-NG 两层边缘光移植；修掉「受光方向转不动」「分界暖边恒等于 0」「渐变贴图绕反 180°」 |
| 不再变白模 | 贴图打包进 `.blend` 或模型目录被挪走时不再整模型掉成纯白 |
| 快三成 | 一键卡渲 6.16 秒 → 4.22 秒 |
| 代码减重 | 最大圈复杂度 41 → 19，清掉死代码 |

### 版本号与包名怎么写（维护者看）

`bl_info["version"]` 只接受数字三元组，写不进 `alpha`，所以：

* **编号**只写在 `bl_info` 一处（现在 `(2, 0, 0)`）；
* **预发布标签**只写在打包器的 `RELEASE_LABEL` 一处（现在 `"alpha"`）；
* 包名与发布说明文件名由两者拼出：`MikuMikuToon-2.0.0-alpha.zip` / `RELEASE-2.0.0-alpha.md`；
* 审计 / 兼容矩阵 / 安装 / 清理旧说明这些脚本都从打包器**现读**标签，不再各写一份。

发正式版把 `RELEASE_LABEL` 改成 `""` 即可。

### 顺带修的一个门禁 bug

`prune_old_releases.py` 认预发布标签的正则里写了 `[0-9A-Za-z.]+`，那个 `.` 会把语言后缀
`.en` 一起吞进版本号（解析成 `2.0.0-alpha.en`），于是**三语版本说明被判成"旧版"删掉**。
改成标签段只允许字母数字。这次真的踩了：英文/日文两份被删掉，已补回。

## 1.10.7 —— 支持 FBX（以及任何普通 Blender 材质模型）的卡渲

> 以前插件只认 MMD 材质（`mmd_material`），FBX 导进来点一键卡渲没反应。
> 现在从 Blender 原生节点树推导底色贴图 / 底色 / 透明度，并自建描边。
> **MMD 模型完全不受影响**（出图与 1.10.6 一致）。
> 1.10.7 那份发布说明已按「只留当前版 + 上一版」清掉，要看用 \git show v1.10.7:github/BV-Toon/RELEASE-1.10.7.md\。

### 怎么抽象掉"必须有 mmd_material"

不是把那几十处 `data.xxx` 读取点全改一遍（漏一处就是一个白模级 bug），而是加一层
**同形状的替身**：`mmt_util.info(mat)` 对 MMD 返回真的 `mmd_material`，对别的材质返回
`GenericMaterial`（属性名一模一样）。于是 `mmt_materials` 的逻辑一行没改。

| | MMD | FBX / 普通 |
|---|---|---|
| 底色贴图 | pmx 相对路径 → 磁盘（找不到就复用已加载的） | 顺着 Principled 的 Base Color 往上找图片节点 |
| 底色 | `diffuse_color` | Base Color 默认值（有贴图时算"颜色在贴图里"） |
| 透明度 | `alpha` | Principled 的 Alpha |
| 球面 / 渐变 / 环境色 | 照读 | 一律"没有"，走已有的跳过分支 |
| 描边 | mmd_tools 边缘预览 | 自建反向壳 |

判据从 `is_mmd()` 扩成 `is_toonable()`（MMD 或带 Principled 的普通材质）。

### 自建描边 `mmt_outline.py`（新文件）

每个网格末尾追加一个纯色自发光材质（开背面剔除）+ 一个 SOLIDIFY（`offset=1`、翻转法线、
`material_offset` 指向它）。只有壳的背面可见 —— 那圈线就是描边。不动几何不动 UV，
随时能摘干净。一键卡渲按模型类型分派，一个场景里两种模型混着也各走各的；
「删除边缘预览」两种一起摘。

### 实测（Pilot Furina.fbx，9 网格 / 4 材质 / 18966 顶点）

材质 4/4 被认成可卡渲（`is_mmd` 是 0）；一键卡渲 FINISHED；卡渲组 4/4；
**「底色」的来源与卡渲前一一对得上 4/4**；自建描边 9/9 网格且能摘干净；
出图亮度 0.374 → 0.217，有内容、没变白。**八个 Blender 版本全过**（3.6 → 5.2）。

### 没回归

兼容矩阵 8 版本全 `CM_PASS`；功能烟测 8 版本全 PASS；完整审计 3.6/4.1/4.2/4.5/XF4.5/5.2
全 **FAIL=0**；MMD 出图 A/B 与 1.10.6 一致（0.371 → 0.452）。

### 顺带修的三个 bug（都是这次新代码带出来的）

`mmt_outline.remove(everywhere=True)` 绕过网格过滤、对相机取 `.data.materials` 崩掉；
`IDMaterials.pop()` 必须关键字传 `index`；Base Color 接了线但上溯不到图片节点时
不该退回纯白（会把这类材质变成白模），改成用插座上的值。

## 1.10.6 —— 最低支持版本下探到 Blender 3.6（并明确兼容 4.1 / 4.2）

> 在 **3.6.23 / 4.1.1 / 4.2.23 / 4.5.13 / XF4.5.12 / 5.0.0 / 5.1.0 / 5.2.0** 八个版本上
> 逐一实测通过（兼容矩阵 6 项 + 功能烟测 14 项 + 完整审计 94 项，全 FAIL=0）。
> **4.3 及以上出图不变。**

### 四个真的会挡住老版本的问题（都是拿真机问出来的）

| | 症状 | 真因 |
|---|---|---|
| 节点组接口 | 3.6 上插件一加载就崩 | `tree.interface` 是 4.0 才有的，3.6 只有 `tree.inputs`/`tree.outputs`。两套都支持，差异收进 `mmt_compat.group_sockets`/`add_group_socket`/`clear_group_sockets` |
| 合成器混合节点 | 4.1/4.2 上泛光与损毁抛 `Cannot add node of type ShaderNodeMix` | 5.0 前**不允许跨树用节点类型**，`ShaderNodeMix` 进不了合成器树，只能用 `CompositorNodeMixRGB`。原来按导入时算好的标志选，那个标志会因加载顺序算错 → 改成**运行时先试 MixRGB、不行再退 ShaderNodeMix** |
| Glare 输出插座 | 3.6 上泛光组建不出来 | 输出插座 4.x 叫 `Glare`、3.6 叫 `Image` |
| 老版 mmd_tools | 4.1（mmd_tools 4.1.0）上**所有材质都拿不到底色贴图，模型整体发白** | 那版属性组**没有 `texture_rel_path` 字段**，按路径找图整条路失效 → 改为直接复用 mmd_tools 建的那张（`mmd_base_tex`） |

### 顺带修的（审计脚本自己的坑）

`addon_utils.enable()` 对**不存在的模块名不抛异常**，所以 `try: enable; break except: pass`
在老版本上会"假装启用成功"，直到导模型才炸 `could not be found`。现在启用后要**验证操作符真的在**。

### 新增门槛

* `_scratch/smoke_versions.py` + `smoke_all_versions.py`：**不依赖 mmd_tools** 的功能烟测
  （四个节点组能不能建、20 个输入插座、预设套用、渲图、量爆白、量泛光、插/摘泛光），
  八个版本一起跑。
* `_scratch/probe_versions.py` + `probe_all_versions.py`：把版本差异一屏问清楚，不靠猜。
* `_scratch/compat_validate.py` 的矩阵从 5 个版本扩到 **8 个**。
* 审计第 ⑨ 项认环境：材质上没有 `texture_rel_path` 时（老版 mmd_tools），
  改成断言"底色仍然接得上"，不再拿一个结构上不成立的场景判失败。

## 1.10.5 —— 减重 + 修 11 个 bug（三处会改出图）

> **一键卡渲快三成**；最大圈复杂度 41 → 19；死代码清掉约 110 行。
> **三处视觉修复会改出图**（受光方向 / 分界暖边 / 渐变贴图绕反），其余不变。
> 1.10.5 那份发布说明已按「只留当前版 + 上一版」清掉，要看用 `git show v1.10.5:github/BV-Toon/RELEASE-1.10.5.md`。

### 性能（同机位，42 个材质）

| | 1.10.3 | 1.10.5 |
|---|---|---|
| 一键卡渲（关自适应曝光） | 6.16 秒 | 4.22 秒 |
| 一键卡渲（开自适应曝光） | 8.86 秒 | 5.96 秒 |
| 应用描边设置 | 1.60 秒 | 0.76 秒 |

`drop_disabled_edges` 是最大的一笔：原来在 Python 里逐个摸 `poly.vertices`，
改成 `foreach_get` 取成 C 数组 + `bytearray` 记状态。量图那套渲染环境也压低了
EEVEE 采样数（64 → 8，只看亮暗不需要干净画面）。
剩下的最大头是 **mmd_tools 自己**建描边预览（每顶点一次 `vertex_group.add()`），不在本插件里。

### 三个会改出图的修复

| | 症状 | 真因 |
|---|---|---|
| 受光方向 | 0.0/0.5/1.0 出图完全一样，0.25/0.75 也一样且暗部消失；分界被相机空间深度扭歪 | 角度接进 Mapping 的 Rotation **向量**插座 → 广播成 (θ,θ,θ)。改成只接竖轴 Y |
| 分界暖边 | 功能完全没生效（0~1 扫一遍逐像素相同） | 宽分界与硬分界共用中心、只是宽 9 倍 ⇒ 相减恒为 0。改成宽分界起点提前 |
| 渐变贴图 | 暗部整个绕反 180°（MMD 模型几乎都带渐变贴图） | 材质树用「受光方向 × 2π」，组里用「(受光方向−0.5) × 2π」，差整整 π |

### 另外八个

自适应曝光下限 0.75 == 预设亮度 0.75（一步都动不了，下限定到 0.35）；量泛光用亮度认剪影，
背景只要不是纯黑就永远量不到（改成按 alpha）；临时曝光相机数据块泄漏（`cam.data` 取晚了）；
`Saturation` 被"旧属性名"那圈覆盖回去（改成只写真属性）；`CombineXYZ` 的 `node.type`
是 `'COMBXYZ'` 不是 `'COMBINE_XYZ'`（判断恒真，每点一次多一个孤儿节点）；
贴图彻底没了时底色还挂着旧线（渲染发黑，面板却说会发白）；重建 UV 组重复长输出插座；
以及 `load_image` 返回无数据的空壳、认错的贴图永远修不回来、目影匹配区分大小写、
描边色写到别的材质上、`timers.register()` 返回 None、"面板 draw 直接读属性"、
`__main__` 死代码。

**还有一处是 1.10.3 自己引入的**：`apply_preset` 的 `issues` 忘了往下传，
1.10.3 加的「会发白」面板警告根本触发不了。

### 减重

| | 1.10.3 | 1.10.5 |
|---|---|---|
| 最大圈复杂度 | 41 | 19 |
| `texture_nodes` | 90 行 / 41 | 拆成底色/球面/渐变 + 一条统一挑图规则 |
| `apply_preset` | 161 行 / 38 | 72 行 / 22（环境色那段原来一模一样写了两遍） |
| 死代码 | `mmt_compat` 4 个符号、`mmt_materials` 6 张腮红关键词表 + 3 个无调用者函数 | 全删 |

### 没改的（留给作者定）

`渐变强度` 默认 1.0（有渐变贴图时暗部完全走查表，分界那几个旋钮描述不了实际画面，
是取舍不是 bug）；随包 `.blend` 资产的组名是 `BVToon_Shading`、代码找
`MikuMikuToon_Shading`（所以那份资产从来没被用上）；`受光方向` 改完要重跑一键卡渲；
移除泛光不会关掉 Emit 通道；损毁节点与泛光的还原顺序。

## 1.10.3 —— 修「点一键卡渲后角色变白模」（贴图不在磁盘上时）

> **健康场景出图不变**（逐像素验证过）：贴图文件在磁盘上、也没打包的老用户，
> 这一版与 1.10.2 出图逐像素相同。修的是"贴图找不到"那条路。
>

### 症状与真因

作者报「**点卡渲后角色直接发白变成白模**」。复现出来了，条件很具体：
**贴图打包进 `.blend`**（`文件 > 外部数据 > 打包资源`），或者**模型文件夹被挪走 / 改名**。
这时 `.blend` 里的图片数据是好的、**原生渲染完全正常**，但 pmx 里记的相对路径
在磁盘上已经不存在。

`mmt_util.texture_nodes()` 拿底色贴图只有一条路：`resolve()` → 磁盘 `os.path.isfile()`
→ `load_image()`。文件不在就放弃 —— 哪怕同一张图**已经加载在材质树里**
（mmd_tools 的贴图节点，原生渲染用的就是它）。底色一空就退回 `diffuse_color`，
而 MMD 材质的底色几乎全是 `(1,1,1)`（颜色都在贴图里），于是整个模型变白。

紧接着的 `drop_other_nodes()` 还会把 mmd_tools 的贴图节点全删掉 —— 那张图在场景里
**最后的引用**也没了，之后把文件放回去也找不回来。

同机位同灯光实测（角色像素）：

| | 平均亮度 | 对比度 | 饱和度 |
|---|---|---|---|
| 原生（贴图都在） | 0.371 | 0.276 | 0.071 |
| 原生（打包后、磁盘上文件没了） | 0.371 | 0.276 | 0.071 |
| **卡渲后（1.10.2）** | **0.757** | 0.200 | **0.029** |

36 / 42 个材质的「底色」掉回默认纯白。

### 改了什么

| 文件 | 改动 |
|---|---|
| `mmt_util.py` | 新增 `image_key` / `image_matches` / `loaded_image`：磁盘找不到时按文件名复用**已经加载好的那张图**（材质树 → 图片库 → mmd_tools 底色节点）。底色 / 球面 / 渐变三条路都接上 |
| `mmt_materials.py` | `drop_other_nodes()` 加闸：底色还没接上贴图时**拒绝清理**，不删最后的引用 |
| `__init__.py` | 真的一张贴图都找不回来时，面板弹 WARNING 报出是哪几个材质、为什么（以前只 print 到控制台） |
| `tools/audit_mmt_toon.py` | 新增第 ⑨ 项回归检查（见下） |

### 复现与验证

* **反证**：审计 ⑨ 拿**未修的包**跑 → **FAIL**（39 个材质挂 24 个）
* **正证**：修好的包 → 94 项 `FAIL=0`
* **健康路径零变化**：只换插件源码的 A/B 实渲**逐像素完全一致**；
  打包场景修好后与健康场景也**逐像素完全一致**
* 三环境审计 94 项 `FAIL=0`；五版本兼容矩阵 6×5 全过；打包两次 sha256 一致

### 排查手法（可复用）

* `_scratch/repro_packed.py` —— 打包贴图 + 弄坏磁盘路径，一比一复现白模
* `_scratch/repro_white.py` —— 健康对照；带 `--plugin` 可以 A/B 两个版本的源码
* `_scratch/diag_white.py` —— 逐材质看 rel / resolve / 已有图片节点，定位贴图为啥没接上
* `_scratch/img_diff.py` —— 两张 PNG 逐像素比对（这次靠它确认"sha 不同但画面一样"）

**关键教训**：

1. **"磁盘上没有"不等于"图不在"** —— 打包过的 `.blend`、挪过窝的模型目录都是这种情形。
   只要场景里已经加载了这张图，就该用它，而不是退回颜色。
2. **失败路径不许做破坏性清理** —— 清理（删别家节点）必须在"我已经拿到替代品"之后。
3. **PNG 的 sha 不同不代表画面不同** —— 这次两个 sha 让我追了一轮，逐像素一比是 0 差异；
   以后比画面先比像素，别比文件哈希。
4. **写回归检查要写"忠实"的** —— 第一版只弄坏底色那一张，别的贴图节点还在，
   `resolve()` 靠它们的目录又把真文件捞回来了，未修版只挂 4 个材质，掩盖了问题；
   把所有图片路径一起弄坏才复现出 24 个。

## 1.10.2 —— 修「卡渲后画面发白、眼睛/衣服像丢了贴图」（预设明暗层次重调）

> **会改变出图观感**（这是本次目的）：暗部占比 3.7% → 14.4%，
> 饱和度 0.229 → 0.263，平均亮度 0.629 → 0.477（MMD 原生 0.396）。
> 与 1.10.1 不再是逐字节相同。详见 。

### 症状与真因

作者报「眼睛贴图丢失、衣服贴图丢失、对比度低」。查证：**贴图一张没丢** ——
`tex/目.png` / `瞳.png` / `裙.png` 等全部存在并加载，眼睛 87.8% 的透明度接线也正确。

真因是**整体太亮、暗部被冲没**：旧预设 `亮度 1.05 + 反差 0 + 暗部深浅 0` 等于把画面
平铺成底色，实测比 MMD 原生亮 59%、暗部只剩 3.7%。细部的明暗结构被一起提亮冲淡，
看着就像贴图没了（眼睛最明显）。

### 改了什么

`mmt_shading.py` 的 `PRESETS` 里「一键卡渲」四个值（它们是一组）：

| 旋钮 | 1.10.1 | 1.10.2 |
|---|---|---|
| 暗部色 | (0.42, 0.50, 0.86) | (0.14, 0.17, 0.34) |
| 亮度 | 1.05 | 0.75 |
| 反差 | 0.00 | 0.30 |
| 暗部深浅 | 0.00 | 0.75 |

新值是按「同机位同灯光 vs MMD 原生」逐项量出来再挑的（亮度 / 饱和 / 脸部 std /
暗亮比 四项归一化评分）。「冷调」「夜色暖」没动。

### 还剩的差距（如实记）

对比度 0.205 vs 原生 0.286，脸部 std 0.169 vs 0.177。原因是**着色模型本身**：
暗部只是**侧面一条分界**（覆盖约 42% 面积、可见约 30%），不是场光照，
所以处处朝向相机的脸部几乎落不到暗部。要追平得改着色模型，不在本版。

### 排查手法（可复用）

* `_scratch/dump_wiring.py` —— 逐材质打印节点接线，看卡渲组的输入接没接上
* `_scratch/probe_alpha.py` —— 量贴图的 alpha 分布 + mmd_tools 原生怎么接 alpha
* `_scratch/ab_native_vs_toon.py` —— 同机位 A/B：原生 vs 卡渲，出图 + 量化
* `_scratch/sweep_*.py` —— 参数扫描 + 与原生逐项评分
* `_scratch/render_compare_folder.py` —— 生成「原生 / 旧 / 新」三图对比文件夹

**关键教训**：`平均亮度` 和 `对比度(标准差)` 这对指标会互相打架 —— 降亮度会让标准差
同步下降，「调暗一点就有对比度」是错的。真正该看的是**暗/亮比**（原生 0.43）和
**脸部 std**；而且必须先证伪"贴图丢失"这个假设（量 alpha、量像素），
否则会一路往错的方向调。

## 1.10.1 —— 修 6 个真 bug（含两个会改坏别人模型的）+ 面板删「介绍」+ 包里只剩代码

> **对使用者是"零像素变化"升级**：默认出图与 1.10.0 **逐字节相同**
> （sha256 `22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`）。
>
> 这一版把 1.10.0 之后攒下的两轮修订（多开实测修 bug、删介绍/只留代码/精简注释）
> 收口成一个正式版本。**唯一需要留意**：`描边粗细` 的行为变了（以前会误改全文件的
> SOLIDIFY，现在只改 MMD 描边壳）。

> 1.10.1 那份发布说明已按「仓库里只留当前版 + 上一版」的规矩清掉；
> 要看用 `git show v1.10.1:github/BV-Toon/RELEASE-1.10.1.md`（`.en` / `.ja` 同理）。

### 修掉的 6 个 bug

| # | 问题 | 后果 |
|---|---|---|
| 1 | 「描边粗细」改写**全文件**所有 SOLIDIFY 的粗细 | 别的模型/插件/雕刻备份被改 |
| 2 | 同一个清理函数把**别人模型**的顶点权重清零 | 那些顶点上的壳与几何消失 |
| 3 | 「移除泛光」清不掉自己建的合成器树 | 树留在场景里跟着 .blend 存下去 |
| 4 | 「加算球面强度」改的是孤儿节点 | 面板报成功、画面不动 |
| 5 | 「移除泛光」可能把自发光通道当画面接回去 | 渲染直接变成发光通道 |
| 6 | 「移除泛光」连点两次 `KeyError` | 崩 |

第 1、2 条同根：`for obj in bpy.data.objects` + **按类型筛选**。现在只认 mmd_tools 独有的
`mmd_edge_preview` 标记，且只动本次操作的对象。第 6 条是三环境审计抓到的（幂等性检查）。

顺带：UV 组版本守卫从来没生效；`bl_info` 最低版本从谎报的 `3.6` 改成实际的 `4.3`。

### 删掉「介绍」区块

面板只剩 **卡渲 / 泛光 / 其它设置** 三块。使用条款不再从面板弹出（条款仍在仓库
`LICENSE`）。**自检机制保留**（"菜单没生成就强制打印"），控制台可敲
`bpy.ops.mikumikutoon.selfcheck()`；完整性告警块也保留。

### 插件包与源码里只剩代码

源码目录 = 8 个 `.py` + 卡渲资产，零文档。打包器**主动拒绝**含文档的包；
`LICENSE` 与三语用法说明搬到仓库（`LICENSE` / `MANUAL.md` 三语），一份没少。

### 注释精简

注释+docstring **844 → 542 行（−36%）**，碎碎念 107 → 14 行。
**代码零改动**（AST 摘掉 docstring 后逐字符比对，8 个文件里 7 个完全一致）。

### 验证

默认出图 sha256 不变｜三环境审计 FAIL=0（各 92 项）｜五版本并发实测 2 轮全过｜
五版本兼容矩阵全绿（各 6 项）｜`package --verify` 三处 `failures=0`｜
`check_github_docs problems=0`。

### 踩坑记录（86–91）

**坑 86**：**审计的是"打好的包"，不是源码。** 删完「介绍」跑审计报"介绍@11"，
真因是审计装的是**上一次的 zip**。验收工具必须先重新生成被验的产物。

**坑 87**：**删功能要连"别人家的断言"一起改。** 面板少 4 个按钮后三处门槛变假失败
（审计 ≥8、兼容矩阵 `terms=hasattr`、打包器"面板写明损毁档位"）。

**坑 88**：**测试环境缺依赖会让整片飘红，看着像插件坏了。** 多开用的隔离 config 里
没有 mmd_tools（它装在真实配置里），5.0/5.1 直接"启用不起来"。现在起测试前把
mmd_tools **连 `.blender_ext` 索引一起**复制进每个实例。少索引，
`import bl_ext.blender_org.mmd_tools` 同样失败。

**坑 89**：**`hasattr(bpy.ops.xxx, ...)` 在插件没装时也是 True。**
`mmd_ready()` 靠它判断"装好了没"，于是"没装"被判成"装好了"。
先查 `sys.modules`，再真调一次。

**坑 90**：**加了检查反而让打包永远失败。** 给打包器加"拒绝 `__pycache__`"，
结果打包脚本自己 `import mmt_integrity` 时就会建一个，第二次（可复现性自检）必然撞上。
只挑**散落**的 `.pyc`；`__pycache__` 不进包、也被 gitignore 挡着，不算问题。

**坑 91**：**版本号写死在六个脚本里。** 抬版本要改六处，漏一处就变成"审计的还是上一个包"
（真踩过）。现在统一走 `_scratch/current_version.py`，从 `bl_info` 现读。

## 1.10.0 —— 插件改名为 **MikuMikuToon**（+ 面板自检机制）

> **这一版会换插件身份：装新之前请先卸掉旧的 `BV-Toon`。**
> `python tools/install_mmt_toon.py` 会**自动**把旧的 `BV-Toon` 副本删掉；
> 手工装的话记得自己去偏好设置里卸一次 —— 否则会出现两个插件、两个面板。

作者要求：把所有跟 `BV-Toon` 有关的东西都改成 `MikuMikuToon`、清掉老文件残留、
把代码整理得像人写的；另外**加一个机制：菜单没正常生成就强制打印出来**。
这一版都做完了，**功能与观感一个像素都没变**（改名前后实渲逐字节相同）。

### 面板自检：没生成出来就强制打印（新）

面板不见的时候 Blender 界面上**什么都不说**，用户只能看到"装了但没菜单"。
现在插件自己查、自己打：

* **启用时自动查一次**：一切正常只打一行
  `[MikuMikuToon] 自检：全部正常｜面板在 3D 视图 N → Toon`；只要有一项不对，
  就打一整块诊断 —— 逐项列出**面板类 / 侧栏页签 / 面板位置 / 操作符 / 场景属性 /
  强制署名处理器**的实际情况，指出缺了什么，并给出按顺序的自救步骤
  （关掉再打开 → 重启 Blender → 看上面的报错行 → 把这段复制给作者）。
* **启用后 1 秒再自动查一次**（`bpy.app.timers`，只排一次）：抓"当时注册上了、
  后来被别的插件挤掉"的情况。
* **面板上新增「打印自检报告」按钮**（`mikumikutoon.selfcheck`）：任何觉得不对劲的时候
  点一下，就把完整报告打到系统控制台 —— 不管正常与否，永远打全过程。
* 判定很具体，不是"能不能 import"：面板类在不在、`bl_category` 空不空、面板位置是不是
  `VIEW_3D / UI`、8 个操作符在不在、3 个场景属性在不在、`render_pre` 上有没有署名处理器。

审计里加了 **8 道回归检查**专门盯这个机制（含"故意摘掉面板类/场景属性后自检必须
报得出来，且打印本身不许抛"），三环境审计从 83 项涨到 **92 项**。

### 改了什么名字

| 层面 | 改前 | 改后 |
|---|---|---|
| 插件名（偏好设置里显示的） | `BV-Toon` | **`MikuMikuToon`** |
| 安装目录 / Python 模块名 | `BV-Toon/` | **`MikuMikuToon/`** |
| 子模块 | `bv_compat.py`、`bv_util.py`… | **`mmt_compat.py`**、**`mmt_util.py`**… |
| 面板类 / 操作符类 | `BVTOON_PT_panel`、`BVTOON_OT_*` | **`MIKUMIKUTOON_PT_panel`**、**`MIKUMIKUTOON_OT_*`** |
| 操作符 id | `bvtoon.one_click` | **`mikumikutoon.one_click`** |
| 场景属性 | `bv_mode`、`bv_edge_scale`… | **`mmt_mode`**、**`mmt_edge_scale`**… |
| 节点组 / 节点名 | `BVToon_Shading`、`BV_GLOW_*` | **`MikuMikuToon_Shading`**、**`MMT_GLOW_*`** |
| 资产目录 | `BVToonData/BVToonShading.blend` | **`MikuMikuToonData/MikuMikuToonShading.blend`** |
| 交付包 | `dist\BV-Toon-1.10.0.zip` | **`dist\MikuMikuToon-1.10.0.zip`** |
| 工具 | `package_bv_toon.py` 等 | **`package_mmt_toon.py`**、**`install_mmt_toon.py`**、**`audit_mmt_toon.py`** |
| 日志前缀 | `[BVToon]` | **`[MikuMikuToon]`** |

### 两个**故意没改**的地方（改了会出错）

1. **水印 `渲染 BVToon / @BVan`** —— 这是 `LICENSE` §7 的署名条款，属于**授权要求**，
   不是插件名；它同时是作者身份标识。**保持原样。**
2. **`LICENSE` 里的署名串 `BVToon / @BVan`** —— 同上，法律文本不做改名。

打包器有一条检查专门盯这个（`LICENSE` 里必须有 `BVToon / @BVan`），别"顺手统一"了。

### 升级（旧安装会残留，必须清）

改了安装目录名之后，旧副本**不会**被覆盖，只会和新副本并存 —— 用户会看到两个插件、
侧栏出现两个面板。所以：

* `tools/install_mmt_toon.py` 现在会**先扫出旧的 `BV-Toon` 副本并删掉**再装新的
  （`--check` 只看不删）。改名后第一次安装也能找到目标目录 ——
  机器上还没有新副本时，拿旧副本的同级路径当目标。
* 手工安装：先在偏好设置里把 `BV-Toon` 删掉（或直接删 `scripts/addons/BV-Toon`），
  再装 `MikuMikuToon-1.10.0.zip`。
* `dist\` 里旧的 `BV-Toon-*.zip` 已全部清掉，只留当前这版。

### 老场景 / 老设置

场景属性从 `bv_*` 换成了 `mmt_*`，所以**老 .blend 里的旧值读不出来**（都是场景级的
小设置：模式、描边粗细、泛光开关…）。重开一次「一键卡渲」、按喜好把面板选项设一遍即可；
模型与材质数据不受影响。

### 代码整理（"让代码像人写的"）

* 逐条过了 `except Exception`：**功能代码里 22 处静默吞异常清零**，
  确实"有意忽略"的写明理由，其余该报就报。
* 删掉重构遗留的重复实现、死代码与过期注释（例如 `mmt_damage` 文档里还写着
  早删掉的"三档损毁"、README 里"7 个顶层 .py"其实已经是 8 个）。
* 审计新增**四道卫生检查**并纳入回归：功能代码不许静默 `except`、
  不许跨模块摸别人私有（`xxx._yyy`）、版本兼容判断必须集中在 `mmt_compat.py`、
  `mmt_compat` 必须随插件加载。
* 版本兼容判断全部收敛到 `mmt_compat.py` —— 新增一处版本差异只写这一个文件。

### 验证

* **实渲逐字节不变**：改名前后各装一份、同参数渲同一个模型，PNG sha256 都是
  `22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`。
* 三环境审计 **FAIL=0（各 92 项 ok）**：隔离环境 + XF Blender 4.5 + Blender 5.2。
* 五版本兼容矩阵 **全绿**：5.0.0 / 5.1.0 / 5.2.0 / 4.5.13 / XF 4.5.12（各 6 项）。
* `package_mmt_toon.py --verify` 三处 `failures=0`；`check_github_docs problems=0`。

### 踩坑记录（78–80）

**坑 78**：**批量改名要按"最长优先"，并且盯住身份串。** 我第一轮把 `BVToon` 也一起
换掉了，于是 `LICENSE` 的署名串差点被改成 `MikuMikuToon / @BVan`（等于偷偷改了许可条款）。
产品名与作者名/法律文本混在一起的项目，改名必须先把法律串占位保护起来。

**坑 79**：**改名的误伤面比想象大。** 工作区里还有一套面向**私有旧插件**（目录就叫
`BV-Toon`）的旧工具，也被一起改了，于是指向了不存在的目录。改名要按目录圈范围，
改完把**每个工具的路径都跑一遍**，不能只看发布版那几个。

**坑 80**：**"改过名的脚本"最容易变成静默假通过。** `audit_isolated.py` 里审计脚本的
文件名改了之后，它跑了个空进程、0 项检查，却仍然报 `PASS`。凡是"跑外部脚本再看输出"
的验收工具，都要**断言输出非空**。

**坑 81**：**写"自检报告"的字典别用动态拼出来的键。** 我一开始用
`detail["场景属性 %d/%d" % (len, len)]` 当键；改成按固定名读之后，属性缺一个键就变了，
`report_registration()` 自己抛 `KeyError` —— **诊断工具自己崩了，比不诊断还糟**。
自检代码要按最坏情况写：键固定、缺什么都能打。

**坑 82**：**打包器别原地覆盖目标 zip。** 检查包内容时留下的句柄会把 zip 占住，
于是重打包直接 `PermissionError`。改成"写 `.part` 再 `os.replace`"，占不到就换备用名
放好并提示 —— 收尾步骤不该被一个预览句柄卡死。

## 1.10.0 修订（二）—— 删掉「介绍」区块；插件包与源码里只留代码

三条要求：**删掉面板上的「介绍」区块，代码一个不留**；**插件 zip 与源码目录里不许有
任何 `.md`，LICENSE 也删掉**；**注释再精简**。

### 面板上少了一块

「介绍」整块（署名说明 / 使用条款三语按钮 / 损毁说明 / 打印自检报告按钮 / 底栏署名行）
全部删除，**代码也一并清掉**：`TERMS` 词典、`_make_terms_operator()` 工厂、
`TERMS_CLASSES`、注册与注销里那两行，以及 `bl_info` 里那句已经没用的注释。

面板现在只有三块：**卡渲 / 泛光 / 其它设置**，6 个按钮。

自检**没删**（那是之前明确要的"菜单没生成就强制打印"）：启用时照打，只是不再有面板
按钮；需要时在 Python 控制台敲 `bpy.ops.mikumikutoon.selfcheck()`。
面板顶部的完整性告警块也保留 —— 它是报警不是介绍。

### 插件包与源码目录里只剩代码

* 源码目录现在只有 `8 个 .py` + `MikuMikuToonData/`，**没有任何文档**。
* `MikuMikuToonData/` 之外不再打包 `LICENSE` / `MMD-NOTICE.md` / 三语 `README.md`。
  打包器现在会**主动拒绝**：源码目录或 zip 里出现 `.md` / `.txt` / `.rst` / `.html` /
  `.pdf` / `LICENSE` 就直接不出包（`REFUSING:` 那句），不再靠"记得别放"。
* **`LICENSE` 搬到仓库根**（`LICENSE`）。它不再随插件分发，但**没有丢** ——
  GPL v3 全文与 §7 署名附加条款仍在仓库里可查，水印 `渲染 BVToon / @BVan` 的法律依据
  还是它。打包器加了一条检查：仓库根找不到 `LICENSE` 就拒绝出包，免得哪天被一起删掉。
* 用法说明（原来就是插件目录里的 `README.md` 三语）**搬到仓库根**
  `MANUAL.md` / `MANUAL.en.md` / `MANUAL.ja.md`，三份顶层 README 的链接已跟着改，
  语言切换链接也重新指对。仓库文档（README / CHANGELOG / RELEASE / MMD-NOTICE）
  一概不动。

### 注释又精简了一轮

按"备注可以有一点，不要特别多"的要求，把注释与 docstring 里的**设计论证、实测数字、
模型名当证据、日期、"当初先试了 X"、"以前是 Y"、加粗强调、⚠️ 这类碎碎念**清掉，
只留用途、接口、以及读代码必须知道的约束（版本差异、MMD 语义陷阱、
"只认 `mmd_edge_preview`"、"不碰 mmd_tools 的节点"…）。

* 注释 + docstring 合计 **844 行 → 542 行（−36%）**；
  其中被自动判定为"碎碎念"的 **107 → 14 行**。
* 逐文件（注释+docstring）：`mmt_glow.py` 93→58、`mmt_materials.py` 118→77、
  `mmt_compat.py` 99→66、`mmt_util.py` 96→67、`__init__.py` 146→146（含删掉的介绍代码）、
  `mmt_integrity.py` 64→43、`mmt_shading.py` 54→45、`mmt_damage.py` 47→40。
* **代码零改动**：拿 HEAD 与改后版各做一次 AST，把 docstring 节点整棵摘掉再逐字符比，
  8 个文件里 7 个**完全一致**；非 docstring 的字符串字面量也逐个比对，一个没动。
  （`__init__.py` 是唯一的例外，差异就是上面那些有意删除的东西。）
* 这一步只减注释：文件总行数会随着两轮的功能改动上升（`4015 → 4310`），
  两者是两笔账，别把行数变化当成"注释又长回来了"。

### 验证

* **实渲逐字节不变**：`22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`
  （与 1.10.0 首发版相同）。
* 三环境审计 **FAIL=0（各 92 项 ok）**；五版本多开 **2 轮全过**；
  五版本兼容矩阵全绿；`package --verify` 三处 `failures=0`；`check_github_docs problems=0`。
* 审计与两条测试线也跟着改了断言（面板按钮门槛 8→6、"介绍/条款已删除"改成断言"不在"、
  兼容矩阵从断言"条款按钮在"改成断言"条款按钮已删"）—— 不改就会出现"源码明明删了、
  审计还报区块还在"的假失败。

### 踩坑记录（86–87）

**坑 86**：**审计的是"打好的包"，不是源码。** 删完「介绍」跑隔离审计，它报
"介绍@11 / 条款@14" —— 看着像没删掉。真因是审计脚本装的是**上一次的 zip**。
凡是"装包再验"的验收工具，都得**先重新打包**再跑，否则验的是历史。
（现在 `audit_isolated.py` 第 0 步就是重打包，`audit_three_env.py` 第 0 步是重新安装。）

**坑 87**：**"删掉一个功能"要连它名下的所有引用一起删，包括在别人家的断言里。**
面板少 4 个按钮之后，三处门槛（面板按钮 ≥8、"有条款按钮"、兼容矩阵的 `terms=hasattr`）
全变成假失败。删功能时搜一遍**全仓库**（含 `tools/` 与 `_scratch/` 的断言），
不然代码是干净了，验收线还在拿旧事实判生死。

## 1.10.0 修订（一）—— 多开实测：修掉 6 个真 bug，并清掉源码里的"碎碎念"

这一轮没有再动功能与观感（默认出图仍与上一版**逐字节相同**），做的是两件事：
**把五个 Blender 版本同时开起来真跑一遍**，以及**把注释里讲历史、报实测数字、
写心路历程的部分删掉**。

### 修掉的 6 个 bug

按严重程度排：

1. **「移除泛光」永远清不掉自己建的合成器树**（回归，上一轮重构引入）。
   `mmt_glow.SCENE_TREE_FLAG` 写的是 `"mikumikutoon_glow_tree"`，而
   `mmt_compat.TREE_FLAG` 写入场景用的是 `"mikumikutoon_compositor_tree"` ——
   两边不同键，判"这棵树是不是我建的"永远为假，于是树一直留在场景里、
   跟着 .blend 存下去。现在 `SCENE_TREE_FLAG = mmt_compat.TREE_FLAG`（**只此一份**）。
2. **「描边粗细」会去改文件里所有对象的 SOLIDIFY 修改器。**
   `apply_edge_preview()` 原来扫的是 `bpy.data.objects`，判据是
   "是 SOLIDIFY 或者名字里有 edge"——场景里别的模型、别的插件、用户的雕刻备份
   只要挂着 SOLIDIFY，全被改了粗细。现在只认 mmd_tools 的 `mmd_edge_preview`
   修改器，而且只在**本次操作的对象**上找（`_edge_objects()`）。
3. **同一个函数还会把别人模型的顶点权重清零。** `drop_disabled_edges()` 原来也是
   全文件扫、认"第一个带顶点组的 SOLIDIFY"，然后往那个组里写 0 —— 后果是别人模型上
   一片几何直接消失。现在同样只认 `mmd_edge_preview` 修改器 + 同名顶点组。
4. **「加算球面强度」改的是废弃节点。** `sphere_stage()` 用 `nodes.new()` 建节点、
   没有"先取再建"，于是每点一次「一键卡渲」就堆一层 `mmt_sphere_stage.001/.002`，
   而 `nodes.get()` 永远返回**第一个**（已经不接输出的那个）—— 面板报"成功"，
   画面纹丝不动。现在建之前先 `clear_sphere_stage()`，改之前先 `live_sphere_stage()`
   确认它真的接着卡渲组。
5. **「移除泛光」可能把自发光通道当成画面接回去。** 它取"第一个连上的输入插座"
   当上游，而泛光组的输入里还有自发光/强度 —— 用户手动拔掉「图像」之后，
   点移除会把 Emit 接到输出上，渲染直接变成自发光通道。现在只认「图像」/`Image`，
   找不到就不猜（打印一行说明、渲染层保持原样）。
6. **「移除泛光」连点两次会崩。** `drop_tree()` 已经清掉场景标记，之后那句
   `del scene[SCENE_TREE_FLAG]` 抛 `KeyError: 'property not found in group'`。
   加了一个带守卫的 `mmt_compat.forget_key()`，删除标记统一走它。
   （这条是**三环境审计**查出来的：算上幂等检查，92 项里有 3 项红了。）

顺带修掉的两处：

* `UV_VERSION` 守卫从来没生效过 —— 建 UV 组时没把版本号写回去，每次进来都当"旧版"整组重建。
* `bl_info["blender"]` 谎报成 `(3, 6, 0)`。代码用的是节点组的 `interface` /
  `interface.items_tree` / `interface.new_socket()`，**4.3 才有这套 API**，
  所以真正的最低版本就是 **4.3**；三份 README 里那句"3.6+ 可用但泛光受限"同样是错的，
  一并改掉。谎报最低版本，用户在旧版上装完只会看到一句 `AttributeError`，
  然后来问"为什么用不了"。

### 源码清理：删掉"碎碎念"

按作者要求，把注释与 docstring 里**讲历史、报实测数字、写心路历程**的段落删掉，
只留**用途、接口说明、以及必须知道的约束**（版本差异、"必须先 X 后 Y"、"只读"等）。

* 删了 **79 行**叙事（`__init__.py` 34、`mmt_glow.py` 36、`mmt_util.py` 6 等），
  另有若干处改写成一句约束说明（例如原来那张"四个模型泛光实测对照表"、
  "CPU/GPU 合成器耗时表"、"96 px 取 3 px 量偏了"这类记流水账的段落）。
* 保留的事实一条没丢：`SCENE_TREE_FLAG` 必须与 `TREE_FLAG` 同键、
  `hasattr` 对 RNA 类不可靠、`draw()` 里不许写场景、Emit 通道要在每个视图层上开、
  `xform` 要与 mmd_tools 的 `MMDTexUV` 一致……这些是**读代码必须知道的东西**，留下。
* 清理用的尺子也留在仓库里：`_scratch/audit_comments.py`（量碎碎念）
  与 `_scratch/strip_narrative.py`（带 `--check` 干跑与 AST 校验）。

### 验证

* **实渲逐字节不变**：`22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`
  （与 1.10.0 首发版相同）。
* **三环境审计 FAIL=0（各 92 项 ok）**：隔离环境 + XF Blender 4.5 + Blender 5.2。
* **五版本多开实测，2 轮全部通过**：4.5.13 / XF 4.5.12 / 5.0.0 / 5.1.0 / 5.2.0
  同时启动，每轮每实例 10 个步骤（装 → 启用 → 导入模型 → 一键卡渲 → 添加泛光 →
  套预设 → 加算球面强度 ×2 → 出图 → 完整性 → 移除泛光 → 注销重注册 → 查残留），
  `结束报错=0`、`出图=True`。
* 五版本兼容矩阵全绿（各 6 项）；`package_mmt_toon.py --verify` 三处 `failures=0`；
  `check_github_docs problems=0`。

### 测试环境本身也补了两处（不然测不出来）

* **隔离配置里没有 mmd_tools。** 多开测试用独立 config 跑，而 mmd_tools 是以
  extensions 形式装在**真实**配置里的 —— 5.0 / 5.1 上直接"启用不起来"，
  整个版本一 step 都没跑就全红。现在起测试前把 mmd_tools 连
  `blender_org/.blender_ext` 索引一起复制进每个实例自己的 extensions 目录
  （只复制，不往用户配置里装）。
* **`mmd_ready()` 会假阳性。** 它靠"真调一次 `import_model`"判断，但
  `hasattr(bpy.ops.mmd_tools, ...)` 在插件**没装**时也给 `True`，
  于是"没装"被判成"装好了"。现在先查 `sys.modules`，再真调一次。

### 仓库卫生

`_scratch/` 下那些**跑测试生成**的下划线目录（临时 Blender 配置、出图、对照渲染、
下载的 Blender 本体）以前也进了 git —— 一万两千多个文件，而且跑一次测试就脏一次
工作区，把 `check_github_docs.py` 的"文件完整"那条检查一直顶成误报。
现在全部取消跟踪（**磁盘上原样保留**）、加进 `.gitignore`：`_scratch/_*/`。
生成它们的脚本照常跟踪。

### 踩坑记录（83–85）

**坑 83**：**"扫全文件"的清理函数是最危险的一类代码。** 上面第 2、3 条其实是同一个
毛病：函数开头写 `for obj in bpy.data.objects`，然后在里面按**类型**（是 SOLIDIFY 吗）
筛选 —— 在单人小场景里测永远是对的，一进真实文件就把别人的东西改了。
判据必须是**我们自己的标记**（`mmd_edge_preview` 这个 mmd_tools 独有的名字），
而不是某个通用类型。

**坑 84**：**"取第一个"要问清楚是不是"第一个活的"。** 第 4 条那个 bug 之所以能藏住，
是因为它**每次看起来都成功了**：节点建出来了、参数写进去了、面板也报成功了 ——
只是写在一个不接输出的孤儿节点上。凡是"按名字取节点再改它"的地方，都得先确认
它确实在链路上（`live_sphere_stage()` 就是干这个的）。

**坑 85**：**清标记位的 `del` 必须能删两次。** `del owner[key]` 对不存在的键抛
`KeyError`，而"清理"这件事天然会被调用两次（用户连点、审计故意重复调）。
`drop_tree()` 里刚删过、下一行又删一次 —— 这个 bug 是**幂等性检查**抓到的，
不是正常路径抓到的；回归测试里留一道"同一个操作连做两次"很值。

---

### 1.9.0 之后的那四条修订（也在这一版里）

1. **代码大重构** —— 抽出兼容底座；跨模块私有依赖 8→0、功能代码静默 except 22→0、
   功能代码 −536 行；顺手修掉 4 个潜伏的版本判定错误。
2. **修「装好了但面板不显示／有概率显示」** —— 注册过程逐项兜底、可重复调用，
   面板绘制整块加保护。
3. **兼容矩阵从 2 个版本扩到 5 个** —— 真机下载 Blender 5.0.0 / 5.1.0 一起测。
4. **加算球面层结案 + 可调强度** —— 查清「闪粉偏弱」不是接线错，是底色亮度差；
   新增面板「加算球面强度」（默认 1.00，观感不变）。

## 1.1.7 —— MMD 材质还原度大修

这一版把「看起来像 MMD 原生」这件事往前推了一大步，并且修掉了两个让画面发灰/发花的硬 bug。

### 修掉的两个硬 bug

* **泛光出现绿色重影** —— Blender 4.5/5.x 把 Glare 节点的选项从属性改成了**输入插座**，
  而且枚举变成首字母大写（`Bloom` 不是 `BLOOM`）。旧代码用属性赋值 + 静默 `try/except`，
  一个参数都没设上，节点一直跑默认的 `Streaks`/`Ghosts` —— 画面因此出现彩色重影。
  现在按插座名设置，并且**失败会打印**，不再静默吞掉。
* **宝石/闪片/金属全没了** —— 之前为了治"衣服油腻"，我把球面层强度一刀压到 0.30，
  但 MMD 的球面贴图有两种语义：**加算（mode 2）= 闪片、宝石、金属、目光**，
  这一层就是效果本体；**乘算（mode 1）= 布料上的柔和球面**，压它才是"去油腻"该做的。
  现在按模式分开：加算保持 **1.0**，乘算用预设值（**0.30**）。

### 新增

* **MMD 渐变贴图（toon ramp）驱动明暗** —— 按 MMD 的查表方式：**U = 0.5、V = 受光程度**，
  采样材质自带的 toon 贴图（含共享 `toon01–10`）当暗部遮罩；没有该贴图的材质自动退回自建条带。
* **可调描边粗细** —— 面板「描边粗细」+「应用」按钮，改完即时生效，不用重跑一键卡渲。
  默认 **0.08**（= mmd_tools 原值），想加粗直接填 0.2 / 0.4 / 0.8。
* **材质自带描边参数** —— 读 `edge_color` / `edge_weight`，逐材质给 `mmd_edge.<材质名>` 上色。
* **一键卡渲自动把色彩管理切到「标准」** —— AgX/Filmic 会把卡渲的饱和色洗淡、把明暗压平，
  这也是此前"发灰、发淡、偏平"抱怨的一大半原因。
* **环境色（ambient）接入暗部色调** —— 只有环境色**带颜色信息**（三通道不等）时才生效，
  避免被"统一的灰"污染预设的冷色暗部。
* **独立「Toon」标签页** —— 不再和别的插件挤在同一个侧栏标签下。

### 行为调整

* **一键卡渲 = 卡渲 + MMD 边缘预览**；「设置目影」拆成独立按钮（面板「其他设置」里）。
* **默认取消阴影**（`暗部深浅 = 0`、`分界暖边 = 0`）。想要明暗，把「暗部深浅」调上去即可。
* 卡渲节点组装在自带的 `MikuMikuToonData/MikuMikuToonShading.blend` 里（**可直接打开手改**），
  缺资产时自动回退到代码现场生成。

### 已知未做

* 材质名特殊规则（`发+` 加算高光、`目光/目影`、`肌` 透红、`スフィア`）—— 计划中
* 副纹理（高光贴图）接进高光通道 —— 计划中

### 工具链（`tools/`）

`build_assets.py`（生成资产）· `render_toon_ab.py`（同机位 A/B + 逐像素对比，透明背景只统计模型像素）·
`probe_mask.py`（遮罩探针）· `probe_toon_math.py` / `probe_toon_axis.py`（渐变图数值与轴向）·
`check_toon_ramp.py` / `check_ambient.py` / `check_oneclick.py`（验收脚本）
---

## 1.1.8 —— 衣服不再发深

* **主因找到**：底色链里有个「反差」阶段是往 **`底色²`（平方后的暗版）** 混 ✗ ——
  0.5² = 0.25、0.25² = 0.0625，深色布料被压成死黑。默认 `反差 0.30 → 0.00`
* `贴图亮度 1.05 → 1.28`；乘算球面（布料那层）`0.6 → 0.3`

## 1.1.9 —— 卡渲接管后清掉原有节点

* 一键卡渲套完后，删除 mmd_tools 原来那套（`Mmd Base Tex` / `Mmd Toon Tex` /
  `mmd_shader` / `mmd_tex_uv` / 原理化 BSDF）
* **坑**：第一版按**显示名**匹配（`MMDShaderDev`）✗ —— 真名是小写的 `mmd_shader` ✗

## 1.2.0 —— 「还原成基本材质」尝试重建原始树

* 还原 = 摘描边 ✓ + 清卡渲节点 ✓ + 让 mmd_tools 重建 ✗
* **实测发现 mmd_tools 5.x 没有"重建"能力** ✗：它的 `convert_materials` 是**迁移**
  （源码里直接 `nodes.get("mmd_shader")`），删掉后就再也回不来（重建 0 个）

## 1.2.1 ~ 1.2.4 —— 改成"收进折叠框 + 静音"

* 原节点不再删除，而是收进一个折叠 Frame 并静音；还原时解静音 + 接回输出
* 修 `NodeFrame` 类型名（不是 `ShaderNodeFrame`）
* 修 `node.parent is frame` **恒为假** ✗ —— Blender 的 RNA 包装对象每次访问都重建，
  节点比较必须用 `==`
* 修重复调用 unarchive（第二次必空 → 跑兜底把基础材质盖到刚复原的树上）

## 1.3.0 —— 按要求：去掉「还原成基本材质」+ 非卡渲节点直接删

* 面板按钮与操作符注册都去掉
* 原节点改为**白名单清理**：只留 `mmt_*` 与 Material Output
* ⚠️ 原节点从此**真删**，想回 MMD 原始材质只能**重新导入模型**

## 1.3.1 —— 修 1.3.0 白名单误删（重要）

* 白名单把**渐变查表链的 6 个辅助节点也删了** ✗（它们名字是 Blender 自动生成的：
  `Geometry` / `Math.001` / `Combine XYZ` …）→ **渐变贴图失效** ✗
* 我建的节点全部改名 `mmt_toon_geo / mmt_toon_turn / mmt_toon_angle / mmt_toon_split /
  mmt_toon_v / mmt_toon_uv / mmt_toon_grey` ✓ → 渐变恢复（验收 33/33 ✓）

## 1.4.0 —— 清理死代码

* 删除 6 处死代码：`apply_edge_settings`、`drop_original_nodes`、
  `archive_original_nodes`、`unarchive_original_nodes`、`FRAME_NAME`、`ORIGINAL_HINTS`
  以及已注销的 `MIKUMIKUTOON_OT_restore` 类
* 新增体检脚本 `tools/audit_mmt_toon.py`（注册/面板/节点白名单/渐变链/9 个操作符/
  幂等性/视图变换，一条命令跑完）

### 1.1.7 → 1.4.0 用户可见的变化一览

| 变化 | 说明 |
|---|---|
| 阴影默认**关闭** | `暗部深浅 0`、`分界暖边 0`；想开就调「暗部深浅」 |
| 一键卡渲 | = 卡渲 + 边缘预览；「设置目影」是独立按钮 |
| 描边 | 用材质自带 `edge_color`；面板「描边粗细」+「应用」可调（默认 0.08，绝对值） |
| 宝石/闪片/金属 | 按 MMD 模式分层：加算 1.0（效果本体）、乘算 0.3（去油腻） |
| 衣服颜色 | 不再被「底色²」压深 |
| 材质树 | 只剩 `mmt_*` 节点（干净） |
| 泛光 | 修掉绿色重影（Glare 参数在 4.5/5.x 是插座且枚举首字母大写） |
| 视图变换 | 一键卡渲后自动设为「标准」 |
| 还原成基本材质 | **已移除**（要回原始材质需重新导入模型） |
---

## 1.4.1 —— MMD 使用规范随插件包发布

* 新增 `MMD-NOTICE.md`（使用规范 + 署名格式：`模型：<作者>（<链接>）` / `渲染：BVan`），
  **随插件 zip 一起发布**，别人装完在插件目录里就能看到

## 1.4.2 —— 一键卡渲自动烧录署名

* 一键卡渲时把署名烧进图片（Blender 的 stamp note），默认文字 `渲染：BVan`，面板可改/可关
* 首次一键卡渲后提示一次：「发布作品请署名：模型：<作者>（<链接>）」
* **修**：Blender 5.2 的 `RenderSettings` 没有 `use_stamp_metadata`（改成 `stamp_font_size`）

## 1.4.3 —— 水印精简

* 水印只留 **`MikuMikuToon`**、alpha **0.85**（85% 不透明）、去掉黑底框、字号 18
* 场景里存的旧文字（`渲染：BVan`）自动迁移

## 1.4.4 —— 只留署名一项

* Blender 的 stamp 是**一整块**：`use_stamp` 一开，`file / date / render time / timecode /
  scene / frame / camera / labels …` 各自还开着 → 现在**逐个关掉**，只留 `use_stamp_note`
* 验收：`仍开着的 stamp 子项=['use_stamp_note']` ✓

## 1.4.5 —— 水印文字定稿

* 默认水印改为 **`MikuMikuToon / @BVan`**；旧值（`MikuMikuToon`、`渲染：BVan`）自动迁移
* 面板「其他设置」→ `烧录署名`（开关）+ `署名文字`（文本框）随时可改

### 1.4.x 小结（用户可见）

| 变化 | 说明 |
|---|---|
| 材质树干净 | 非卡渲节点（mmd_tools 那套）在接管后全部清理，只留 `mmt_*` 与输出 |
| 渐变贴图 | 修 1.3.0 白名单误删导致的失效，查表链节点统一 `mmt_toon_*` 前缀 |
| 「还原成基本材质」 | **已移除**（原节点会被清理，想回原始材质请重新导入模型） |
| **水印** | 一键卡渲自动烧录 `MikuMikuToon / @BVan`（85% 不透明、无底框、其它 stamp 标签全关） |
| 使用规范 | `MMD-NOTICE.md` 随包发布（署名格式 + 常见条款 + 常见误区） |
| 体检 | `tools/audit_mmt_toon.py` 一条命令跑 20+ 项检查 |
---

## 1.4.6 —— 水印改成真正透明

* 之前把「85% 透明度」理解成了 85% **不**透明（alpha 0.85，看着是实心）✗
  → 现在默认 **alpha 0.15（= 85% 透明）**
* 面板新增 **`不透明度`** 控件，可实时调（0.05 很淡 ~ 1.0 实心）
## 1.4.7 —— 水印透明度改为 95%

* 默认 **alpha 0.05（= 95% 透明）**，非常淡；面板 `不透明度` 可随时调回去（0.15 = 85% 透明 / 0.3 更明显）
## 1.4.8 —— 水印透明度定为 85%

* 默认 **alpha 0.15（= 85% 透明）**（1.4.7 的 0.05 太淡，回退）
* 面板 `不透明度` 控件仍在，可实时微调
## 1.4.9 —— 水印文字改为 `渲染 BVToon / @BVan`

* 默认水印文字：**`渲染 BVToon / @BVan`**（85% 透明、无底框、其它 stamp 标签全关）
* 旧值（`MikuMikuToon / @BVan`、`MikuMikuToon`、`渲染：BVan`）自动迁移
## 1.5.0 / 1.5.0 —— 强制水印（按下渲染的一瞬间）

* 新增 `render_pre` 处理器：**渲染前一刻**把署名强制设好（`use_stamp` 打开、只留署名一项、
  文字 `渲染 BVToon / @BVan`、85% 透明、无底框）—— 面板上的开关被关掉、文字被改错也绕不过
* 验收（故意破坏后真渲染一次）：
  ```
  FW2 handlers=1
  [MikuMikuToon] 渲染前已强制署名：渲染 BVToon / @BVan
  FW2 真渲染后: use_stamp=True text='渲染 BVToon / @BVan' fg=(1.0,1.0,1.0,0.15)
  ```
* **两个坑**：① `bpy.app.handlers` 的列表**不支持切片赋值** ✗（改成按名字去重后 append ✓）；
  ② 工厂重置 / 重载脚本会清空处理器列表，而模块被缓存后不再重新执行 ✗ →
  改为**每次画面板时补挂一次**（按名字去重 ✓）
## 1.5.0 —— 发布版说明（版本号合并）

* 1.4.6 ~ 1.5.0 的改动**合并进 1.5.0** 发布（水印文字/透明度几次微调 + 渲染前强制署名），
  插件 `bl_info` 版本与 zip 名统一为 **1.5.0**
## 1.5.0 —— 三语使用许可 + 面板语言切换按钮

* 许可改为**GNU GPL v3（含 §7 署名附加条款）（中 / 英 / 日 三语）**：
  ① 允许使用（含商用）② **禁止再分发** ③ **禁止发布修改版** ④ **必须标明原作者**
  `渲染 BVToon / @BVan` ⑤ 无担保 ⑥ 违反即终止
* 面板「其他设置」新增 **`使用条款`** 行 + 三个按钮：**中文 / EN / 日本語**，各自弹窗显示对应语言条款
* 插件包内 `LICENSE` 同步为三语全文；README / RELEASE / MMD-NOTICE / PUBLISH 的许可说明已替换

> 说明：这不是开源许可（开源要求允许再分发与修改）。GitHub 会显示 "Unknown license"，
> 属正常现象。

## 文档三语化

README / RELEASE / MMD-NOTICE / PUBLISH 各自提供 中文（.md）/ English（.en.md）/ 日本語（.ja.md）三个版本，顶部带语言切换条；LICENSE 为三语同文件。


## 版本号统一为 1.5.0

1.5.0 与 1.5.1 的内容合并发布，插件 `bl_info`、zip 名、文档与 Release tag 全部统一为 **1.5.0**。


## 许可改为 GNU GPL v3（+ §7 署名附加条款）

* 以 GNU GPL v3 发布：允许使用、修改与再分发（含商用）；再分发与改版必须同样以 GPL v3 开源。
* 依 GPL v3 第 7 条 (b)(c) 附加：**必须保留署名 `MikuMikuToon / @BVan`**、不得歪曲来源（三语写在 LICENSE 末尾）。
* 注意：GPL 下**不能**禁止再分发或发布修改版；此前自定义许可的相关限制已不再适用。
* GitHub 现在会自动识别为 GPL-3.0（不再是 Unknown license）。

## 修：添加腮红无效

* 症状：点「添加腮红」返回 `FINISHED`，但材质树与渲染**毫无变化**
* 原因：旧实现去操作一个**早就不存在的节点**，失败也不报错（又是静默失败）——
  诊断输出可见节点列表前后完全一致，且源码里连 `nodes.new` 都没有
* 修法：改为**直接写进卡渲组的腮红输入** ——
  `腮红浓淡 0.60` / `腮红色 (1.0, 0.62, 0.66)` / `腮红范围 0.62` / `腮红过渡 0.25`
* 验收（5.2）：`腮红浓淡 0.0 -> 0.6`，`腮红 -> 39 个材质` ✓

---

## 1.6.0 —— 完整性校验（哈希防盗）

这一版让插件自己证明「有没有被人改过」：打包时把清单算好，**加载时**与**每次渲染前**各核对一遍，
对不上就自己带着标记 —— 但**绝不阻止渲染**。

### 清单（打包时生成）

* 打包时生成 `MikuMikuToonData/integrity.json`，内容是 **7 个顶层 `.py`**（`__init__.py` /
  `mmt_integrity.py` / `mmt_damage.py` / `mmt_glow.py` / `mmt_materials.py` / `mmt_shading.py` / `mmt_util.py`）
  **＋ `MikuMikuToonData/MikuMikuToonShading.blend`** 的 **SHA-256**，随 zip 一起发出去
  （zip 里一共 **11 个文件 + 1 份清单**）
* 核对时机：**加载时** + **每次渲染前**（带大小/mtime 缓存，代价只有几次 stat）
* 新增模块 `mmt_integrity.py` —— **不导入 `bpy`**，所以打包/安装脚本能复用同一套规则
* 版本号现在**只在 `bl_info` 写一次**：面板底栏、条款弹窗标题都从它取（以前是硬编码，容易对不上）

### 水印三态

| 状态 | 触发条件 | 水印 |
|---|---|---|
| 正常 | 清单在且文件都对得上 | `渲染 BVToon / @BVan`（白字、字号 18、85% 透明、无底框） |
| 未授权修改版 | 清单在，但有文件被改 / 丢失 / 多出一个顶层 `.py` | `未授权修改版 / UNAUTHORIZED MODIFIED COPY`（红字、字号 24、**完全不透明** + 半透明黑底） |
| 未验证副本 | 没有清单，或清单读不懂/格式不对 | `未验证副本 / UNVERIFIED COPY`（同样红字不透明 + 黑底） |

* **为什么分三态**：从 GitHub 源码目录直接拷进 `addons` 的人（或自己改代码的人）不该被当成盗版 ——
  清单是**打包产物**，源码目录里本来就没有。所以「对不上」= 修改版，「没有清单」= 未验证；
  **两种都不会再印出 `渲染 BVToon / @BVan`**
* 异常状态时：**控制台打印一整块醒目警告**（含具体是哪些文件 + "自己改了代码想恢复正常水印
  就重跑安装/打包脚本重算清单"）+ **面板最上面多一块红色告警框**（`alert` 高亮）

### 行为与边界

* **绝不阻止渲染** —— GPL v3 允许修改与再分发，这里只做标记与警告
* **诚实前提**：哈希校验**不是加密**，懂行的人可以连清单一起重算；它挡的是"随手改个名就说是
  自己写的"那种改法，并让改过的副本自己带着标记
* **与许可的关系**：LICENSE 里 §7 附加条款第 2 条本来就要求「修改版必须以合理方式标明与原始
  版本不同」，这个水印就是那条要求的**技术实现**（不是新增限制）
* 面板「使用条款」弹窗新增**第 5 条**，说明这个哈希校验行为（中/英/日三语都有）

### 工具链（`tools/`）—— 打包脚本这次是真的

* **坑**：`tools\package_mmt_toon.py` 与 `tools\install_mmt_toon.py` 以前其实是 MBTs 时代的旧脚本
  （指向工作区根目录那个"不可上架的私有版"），**HANDOFF 里写的打包命令实测直接报错退出**
  （`REFUSING: missing MikuMikuToon_Fix.py`）—— 照着文档做反而装不出来。
  现在这两个名字下是真正的 **clean-room 打包/安装脚本**
* 旧脚本改名保留：`tools\package_private_mbts.py`、`tools\install_private_mbts_patch.py`
* 打包脚本会**拒绝**：版本与 tag 不一致、语法错误、缺文件、LICENSE 不是 GPL v3 + §7、
  插件里又出现硬编码版本号、`__init__.py` 没接 `mmt_integrity.verify()`、仓库里缺三语
  `RELEASE-<版本>.md`；打完还会**把 zip 拆开核对**「清单里的哈希 == zip 里那些文件的哈希」
* `--verify` 会在**每个** Blender 里用一次性配置真装一遍，实测**五种情形**：正常 / 改一个字节 /
  多出一个 `.py` / 删掉清单 / 重算清单 —— 逐个检查水印文字与面板告警
* 体检脚本 `tools\audit_mmt_toon.py` 也加了一整段完整性检查（清单覆盖范围、三态、水印文字与
  透明度、面板告警）

### 校验不过时：可以把画面弄坏（`mmt_damage.py`）

* 面板「其他设置」新增 **`校验不过`** 三档：`只标记水印` / **`被改就损毁画面`（默认）** /
  `被改或未验证都损毁`
* 损毁 = **像素化（马赛克）+ 压色阶 + 去饱和压暗**，出图一眼就是废图；水印同时还是那行红字警告
* 走**合成器**（合成器是渲染管线的一部分）：静帧、动画、视口渲染都生效，不用去猜输出文件名改文件
* 恢复正常（重算清单）后节点会被**摘掉、接线还原**，不在别人的合成器里留常驻节点
* 节点名/插座名是**探测过的**（这项目的老坑：Glare 的参数就搬过家）：
  `CompositorNodePixelate` 是 `Color`/`Size`，`Posterize` 是 `Image`/`Steps`，
  `HueSat` 是 `Image`/`Saturation`/`Value`；图像混合 4.5 用 `CompositorNodeMixRGB`、
  5.2 起只有 `ShaderNodeMix`（由 `mmt_glow._mix` 兜住）
* 诚实边界：开关是场景属性，能关掉；愿意改代码的人本来就能把整个校验删掉。
  它拦的是"拿改过的副本出图冒充原版"—— 让那些图自己废掉。GPL v3 允许修改与再分发，
  这里动的只是**这个副本自己渲染出来的画面**

### 修：重新加载文件之后，强制署名会静默失效（渲图当场抓到的真 bug）

* **症状**：同一机位渲三张不同完整性状态的图，水印**一模一样** —— 全是正常署名
* **原因一**：`wm.read_homefile`（文件 > 新建）与 `wm.read_factory_settings` 会**清空
  `bpy.app.handlers`**；处理器没有 persistent 标记就没了，而"面板绘制时补挂"只在
  **有人打开 Toon 面板**时才发生 —— 后台渲染根本没有面板可画，于是静默失效
* **原因二**：工厂重置还会把插件一起关掉，而 Blender **重新启用**插件时不会再跑一遍
  模块顶层代码，所以只在文件末尾挂一次的话，重新启用之后再也挂不上
* **修法**：处理器加 `@bpy.app.handlers.persistent`；挂载收进 `mount_watermark_handler()`，
  由 `register()`（每次启用）与面板绘制各补一次；`unregister()` 顺手摘掉
* **回归测试**：`package_mmt_toon.py --verify` 与 `audit_mmt_toon.py` 现在都会真渲一张 64×64 ——
  先把水印破坏成「入侵者」，再看处理器有没有把它设回来（新建文件 / 工厂重置+重新启用 两条路径都测）
* 连带把 `force_watermark` 里"拿不到 scene 就静默 return"改成会打印原因
* 效果图与复现步骤：`_damage_demo/`（同机位四步渲染 + 水印放大裁图）

### 安装注意

* 从源码目录手工拷贝安装的副本**没有清单**，水印会显示「未验证副本」；用 Release 里的 zip，
  或在副本目录跑 `python tools\install_mmt_toon.py --target <目录>` 就会补上清单

### 已知未做

* 材质名特殊规则（`发+` 加算高光、`目光/目影`、`肌` 透红、`スフィア`）—— 计划中
* 副纹理（高光贴图）接进高光通道 —— 计划中

---

## 1.7.0 —— 腮红重做（只给脸 + 用模型自带的腮红贴图当遮罩）

1.6.0 与 1.7.0 是同一次交付（1.6.0 未单独发布），完整性校验 / 水印三态 / 损毁画面那些都在
上一节里；这一节是 1.7.0 新增的部分。

### 腮红只加在脸上（`mmt_materials.py`）

* 「添加腮红」以前是**无差别写到每个卡渲材质上** —— 实测这个模型 39 个材质全中，
  衣服、头发、裙子、腿一起泛红。现在先认出"脸"，只写它，**并把其余材质上的腮红清零**
* 认脸的办法（先准后宽，命中就停）：① 材质名里有 `颜/顔/脸/face/フェイス…`
  ② 用它的网格名里有 ③ 底色贴图名像脸且唯一 ④ 唯一的肤色材质（`肌/skin`）。
  **一种都没命中就报警并把材质名列出来**（绝不猜、也绝不"干脆全加"）
* 面板模式＝`替换单个【材质】`时听用户的：直接用当前激活的材质槽，不看名字
* 面板上多了一行 `脸材质：颜`，点完就知道刚才加到了谁身上
* **顺带修掉一个"假有效果"**：腮红遮罩是 `clamp((范围 - 亮度) / 过渡) × 浓淡`，默认范围 0.62
  而这张脸渲出来亮度中位数约 0.85（脸上多在 0.9~0.97）⇒ **阈值对脸完全够不着**，
  只加脸时实测 **0 个像素变化**；以前"看着有效果"是因为它糊在了衣服和皮肤上。
  在真实模型上量过之后，默认改成 **范围 0.99 / 过渡 0.20 / 浓淡 0.80** —— 脸颊、鼻梁、
  下巴、眼睑泛红，头发衣服手臂一点不变（`tools/check_blush_face.py` 用像素断言：
  头部区域外出现变化直接判失败；另有"全都加"的对照组，证明这套测法测得出跑偏）
* 回归测试：`tools/check_blush_face.py`（渲三张 + 逐像素断言）、`tools/audit_mmt_toon.py`
  新增 8 项腮红检查

### 腮红：优先用模型自带的腮红贴图当遮罩（`照れ`）

* 先做**行为对照**（只跑那个私有旧版、不读它代码，见 HANDOFF 第 19 条）：
  它的腮红也是只动脸部（1090 像素、行 922–952、只压 G/B 通道 ⇒ 加红），
  比我们当时的纯着色器版**更窄更浓**（我们是 2498 像素、行 900–981）
* 于是按第一原理改：**优先拿模型自带的腮红贴图（`照れ` 之类）当遮罩** —— 形状是作者画的
  * 这种贴图是**用 alpha 画图案**的：实测 `照れ.png` 是 2048²、**98% 全透明**、
    RGB 几乎是均匀浅粉（亮度均值 0.858）⇒ **拿亮度当遮罩完全没用**，必须走 alpha
  * 卡渲组新增输入 **`腮红贴图`**（默认 1.0 = 不接贴图，行为与以前完全一样）；
    插件在脸部材质树里插 `mmt_blush_tex`（贴图，UV 跟底色贴图一致）+
    `mmt_blush_mask`（`Map Range`：alpha 0.15 以下当没有、0.50 以上当满遮罩）——
    照れ 的 alpha 整体很淡，直接乘会把腮红抹没（实测只剩 38 像素）
  * 渲染结果：**两个明确的脸颊红点**（192 像素、跨 8 行），而不是整脸一片潮红（2096 像素、跨 63 行）
  * 模型没有这种贴图 → 自动退回原来的着色器腮红（亮度阈值那套）
* 面板会显示用的哪条路：`腮红：用模型自带的腮红贴图「照れ.png」当遮罩`
* 试过但**否掉**的路：把模型那个 `颜+`（照れ）材质"放出来"（alpha 置 1）——
  MMD 的照れ 材质是"漫反射白 + alpha 0"的 morph 材质，只放 alpha 会渲成**黑脸**（实测），
  要修就得改 `mmd_material` 数据，跟我们"不改写 MMD 数据"的承诺冲突
* 顺带修掉一个自己写出来的 bug：遮罩接线时把组输入变量覆盖掉了，遮罩接到了 `Map Range`
  自己的插槽上（组的输入根本没接）—— 被 `check_blush_face.py` 的断言当场抓住

### 损毁没有档位可选（永远最严格）

* **这个设置项整个删掉了**：早先版本做过"三档下拉框"（`只标记水印` / `被改就损毁画面` /
  `被改或未验证都损毁`），后来又改成"校验不过时强制第三档并上锁" ——
  按作者要求，最后**连设置项都不留**：场景属性、面板下拉框、模块里的档位常量全部删除，
  也没有"只标记水印"这种温和档可走
* **规则只剩一条**：校验通过 → 画面照常；校验不过（被改 / 未验证）→ 画面一定被损毁
  （像素化 + 压色阶 + 去饱和压暗）
* 面板上只留一行说明（不是选项、点不动）：`损毁：被改或未验证都损毁（唯一档位，无选项）`；
  校验不过时顶部另加红色告警块
* **代价（知情后选的）**：因为"未验证"也算不过，所以从源码目录直接拷进 `addons` 的副本
  （没有清单）**也会被损毁**；恢复正常只有一条正路：跑一次 `tools/install_mmt_toon.py` 重算清单
* 效果图与断言：`_damage_demo/`（四步：正常 → 被改损毁 → 未验证损毁 → 恢复）；
  `package_mmt_toon.py --verify` 与 `audit_mmt_toon.py` 都断言
  **场景上没有损毁档位属性**（`not hasattr(scene, "mmt_damage_mode")`）、
  **面板任何状态下都不画这个属性行**、以及损毁强度表（被改/未验证 → 1，通过 → 0）
* 这一节的过程留档：先是"三档 + 面板可改" → 改成"校验不过时强制第三档并上锁（属性还在、
  恢复后还回用户档位）" → 最终"整项删除"；每一步都是被真实反馈推进的，
  断言也跟着从"面板有没有禁用某行"变成"属性是否存在"

---

## 1.7.1 —— 腮红重做第二版（这次是真的看得见了）

1.7.0 的腮红在**很多模型上根本看不见**（老 PMD 的 初音ミク / MEIKO / 鏡音リン / 巡音ルカ，
以及一批游戏角色）。这一版把它掀开重做：**遮罩不再看明暗，只看几何**。

### 三个原因（都量过，缺一个都解释不了现象）

* **绝对亮度阈值**：旧遮罩是 `clamp((腮红范围 1.10 − 亮度) / 腮红过渡 0.30)`。老 PMD 的脸是
  **纯白贴图 × 亮度 1.05**，渲出来常年 >1 ⇒ 这一项恒 0 ⇒ 初音ミク / MEIKO / 鏡音リン 实测
  **0 像素变化**（`_scratch/probe_pmd_truth.py`、`probe_blush_extreme.py`）
* **换成"相对亮度"（除以自己的峰值）照样恒 0**：探针 `probe_relative.py` 把组内部的值当颜色
  通道渲出来量，**最终色是参考峰值的 1.0~4.6 倍**，阈值依旧够不着
* **脸颊球心的算法让球只是"擦"过脸**：原先是"脸中心 + 沿脸朝向推 55% 凸出"，球心落在头颅
  里面，球面和颊面几乎不相交

**把它揪出来的实验**（`_scratch/probe_giant_cheek.py`）：把脸颊半径设成 100（遮罩恒 1）——
胡桃立刻 **2300 像素**变化，默认半径只有 **21 像素** ⇒ 问题在遮罩，不在"腮红有没有接进最终颜色"。
**先隔离"有没有生效"和"值算得对不对"，别一口气猜三个原因。**

### 现在怎么算

* 遮罩 **`= 腮红保底 + (1 − 腮红保底) × 脸颊圈`**，纯几何，没有任何能整体归零的项。
  `腮红保底` 默认 **0.35** → 整块脸材质都有一点气色，两颊最浓
* **脸颊圈贴着几何算**：取脸材质自己的顶点 → 只留颈部以上 → 在"脸的左右/上下"平面里挑
  **离目标点最近的真实顶点**当球心（保证球切得到颊面）→ 再沿脸朝里压进半径的 55%
  （让球与颊面交出一个圆盘）。半径 = 脸半宽 × 42%，软边 55%，比例全按
  **物体局部坐标**算（和 `TexCoord.Object` 同一套）⇒ 模型多大、导入比例多少都不用改数字
* 组输入：**新增** `腮红保底 / 腮红左 / 腮红右 / 腮红半径 / 腮红软边`；
  **删除** `腮红范围 / 腮红过渡`（就是那两个坑）
* **腮红色压深**：`(1.0, 0.62, 0.66)` → `(1.0, 0.52, 0.56)`。旧色跟肤色只差 ~0.2，
  实测最大像素差只有 **0.05** —— 数字上"有变化"，人眼一片没有
* **认脸猜得太小时会说出来**：猜到的脸材质 **面数 < 128**（实测 鏡音リン：颈部以上只有一块
  58 面的材质，那是眼睛/嘴之类）→ 面板弹红字 + 报告里带 ⚠，让人选中真脸材质按「脸=当前材质」。
  **宁可说"我认不出来"，也不默默加到错的地方**
* 模型自带 `照れ` 贴图那条路（alpha 当遮罩）沿用 1.7.0 的做法，未改

### 验收（9 个模型，640×853，EEVEE，同机位，断言"变化只在头部"）

| 模型 | 变化像素 | 模型 | 变化像素 |
|---|---|---|---|
| MEIKO | 5547 | 胡桃 | 1203 |
| 初音ミク | 661 | 芙宁娜 | 549 |
| 巡音ルカ | 1775 | 雷电将军 | 444 |
| 沃雅妮莎 | 633 | 蕾米埃尔-白 | 200 |

鏡音リン 仍然是 0：那个模型没有可识别的"脸"材质，面板会红字提示手动指定。
（这轮之前的旧实现：PMD 三个模型 0 像素，脸颊圈版也只有 21~75 像素。）

### 工具坑（害得一轮数据全废，值得单独记）

* **Blender 渲图不认相对路径，而且是"静默不写"**：`scene.render.filepath = "out/x.png"` +
  `write_still=True` 一个文件都不写也不报错；紧接着 `bpy.data.images.load("out/x.png")`
  **竟然不抛异常**，返回一张莫名其妙的图 ⇒ 后面的像素统计全是垃圾。
  现在所有验收/探针脚本一律 `os.path.abspath()` 输出目录
* 复现/看图工具：`_scratch/check_blush_corpus.py`（跨模型断言）、`probe_mask_only.py`、
  `probe_giant_cheek.py`、`probe_blush_apply.py`、`probe_face_pick.py`、
  `crop_head.py` / `crop_rect.py` / `diff_amp.py`

### 升级注意

* 组定义变了（现在 **75 节点 / 31 接口**），升级后请**再点一次「一键卡渲」**（或「添加腮红」），
  旧材质上的 `腮红范围 / 腮红过渡` 不再被读取

---

## 1.7.2 —— 泛光不再"看人下菜"（深色角色和奥黛塔一样亮）

作者反馈：**泛光不统一，胡桃等角色明显低于奥黛塔**，要求把所有角色都提到奥黛塔那个量级。
量下来是真的：同一套参数、同机位（640×853 EEVEE），**奥黛塔剪影外那圈光 +0.160，胡桃只有 +0.017**。

### 原因：整条泛光链吃的都是**绝对亮度**

* 泛光的源是渲染的 Emit 通道（卡渲本来就是全自发光）+ 画面里超过 `阈值 0.95` 的部分；
  外发光还有一道"自发光三通道最大值 > `0.60`"的门槛
* 于是"角色本身多亮"直接决定"泛光多亮"：

| 模型 | 角色平均亮度（关泛光） | 角色上的泛光增量 | 剪影外那圈光 |
|---|---|---|---|
| 奥黛塔（皮肤衣服都白） | 0.735 | +0.0497 | **+0.160** |
| 芙宁娜 | 0.586 | +0.0075 | +0.029 |
| 胡桃（深色衣服） | 0.421 | +0.0060 | **+0.017** |
| 初音ミク | 0.964 | +0.0099 | +0.271 |

* **试过但否掉**：按"材质平均底色 × 亮度"折一个增益。**不准** —— 材质的平均亮度预测不了
  "屏幕上亮部占多大比例"：胡桃按材质算只要 1.44 倍，实测要 ~9 倍才追平

### 现在：加了相机就**实测**，不猜

* 点「添加泛光」时渲两张 **192×192**（强度 0 / 当前值），量**剪影外那圈光**被提亮多少
  （"关着是黑、开着才亮、且贴着剪影 2 像素以内"的像素求平均），然后**闭环**：
  不够亮就按比例加，最多重来 3 轮（"关"的那张只渲一次）
* 目标值 **0.16** —— 就是奥黛塔在大家认可的那套设置下量到的值
* **只往上调，不往下压**：本来就比 0.16 亮的角色（初音ミク 0.271）一动不动，
  作者要的是"别让深色角色比别人暗"，不是"把亮的也压下去"。自动值夹在 `[0.03, 2.50]`
* 量不出来时（没相机 / 没框住 / 剪影外少于 12 个像素）**如实说**（报告 + 场景属性 `mmt_glow_note`），
  强度保持默认 0.10，不假装量过
* 测量期间临时把分辨率压到 192、关掉署名，并**临时摘掉强制署名处理器**（白字会污染测量），
  量完立刻挂回去（`audit_mmt_toon.py` 现在专门断言这一点）；渲染设置全部还原、临时图删掉
* 新增组输入 **`增益`**（默认 1.0）：手动乘在"自发光"那一支上，位置在**外发光门槛之前**，
  所以门槛也跟着变成相对这个模型的（深色角色终于也有剪影外那圈光）
* ⚠️ 量的时候那一圈必须按**画面比例**取（192 取 2 px ≈ 1%）：泛光半径本身就是画面百分比，
  取宽了就把紧贴剪影的亮芯算进来、量出的响应偏大（96 px 取 3 px 时胡桃被量成 0.265，
  全分辨率其实只有 0.166）。一次测量也不够准（泛光在亮部会顶到 1.0：奥黛塔每单位响应
  在强度 0.10 时是 1.49、1.2 时只剩 0.43）—— 所以闭环迭代

### 效果（同机位、各自自动强度下）

* 剪影外那圈光：奥黛塔 **0.152**、胡桃 **0.144**、芙宁娜 **0.142** —— 相差 **1.07 倍**（原来 7 倍）
* 初音ミク按"只往上调"保持 **0.271**
* 角色上的泛光：胡桃 **+0.0060 → +0.083**，芙宁娜 **+0.0075 → +0.061**

### 验收

* 新脚本 `tools\check_glow_uniform.py`：每个模型都断言剪影外的光 **≥ 0.10**（看得见）、
  **≤ 0.45**（没糊成白雾）、强制署名处理器还在，且归一化过的模型之间 **≤ 1.6 倍** ——
  当前 `failures=0`
* `audit_mmt_toon.py` 新增 6 项泛光检查（目标值/迭代次数、`增益` 输入、强度有出处、
  只往上调、署名处理器还在）—— 现在 **70 通过 / 2 个已知假失败**
  （`remove_glow`、`set_eye_shadow` 返回 CANCELLED 属正常）
* 效果图：`_glow_demo\`（每个模型一对 `<名字>-0-noglow.png` / `<名字>-1-glow.png`）

### 升级注意

* 泛光组多了 `增益` 输入 —— 升级后**移除泛光再添加一次**（或直接再点一次「添加泛光」）
* 强度是**按当前相机/姿势实测**出来的：换了机位或换了模型，想重新量就再点一次「添加泛光」
* 已知边界：目标 0.16 是在奥黛塔这一个参照模型上量的；强度挂在合成器的组节点上（场景级），
  同一场景里放好几个亮度差很大的角色时，量的是整个相机视野 —— 需要各自的值就分场景


## 1.7.2 修订 —— 腮红按几何重做（作者反馈"还是不够完美"）

版本号按作者要求仍是 **1.7.2**（他不接受更高的版本号），改动只动腮红这一块。

### 原来的两个毛病（都在真模型上量出来）

* **腮红压在眼睛上**：老写法把颊心放在"脸心往下 5% 半高"，而脸材质包围盒的中心
  **差不多就在眼睛高度**（上沿是额头/帽檐）—— 实测胡桃的腮红 **33% 的变化量落在"眼睛带"、
  鼻颊带只有 9%**，看着像"眼睛肿了"而不是"脸颊红"。
* **整脸连额头一起染红**：遮罩是 `保底 0.35 + (1-保底) × 脸颊圈`，那个 0.35 是**整张脸**的，
  额头、眼皮一起上色（初音ミク 8%、奥黛塔 12.8% 的变化量在额头顶那一带）。

### 现在的做法

* **按几何找颧骨**（不再用拍出来的比例）：眼线 = 同一网格上眼睛类材质顶点的平均高度；
  下巴 = 脸顶点最低处；**颊面 = 眼线往下 42% 的"眼线→下巴"跨度**；
  左右 = 在颊面那一带里取横向最外的顶点，**另一侧跨脸中线镜像**（人脸本来就对称，
  两侧独立取点会一大一小）。
* **上界软切**（卡渲组新增三个输入 `腮红上界法线 / 腮红上界 / 腮红上界软边`）：
  物体坐标投影到"脸自己的上"方向，过了上界就淡出 —— 只切**内置遮罩**，
  模型自带腮红贴图（照れ）是作者画的形状，不切。
* 保底 0.35 → **0.18**、颜色 (1.0,0.52,0.56) → **(1.0,0.44,0.50)**（浅肤色模型上才看得见）、
  球心压入 0.55 → **0.45**（必须比"满遮罩区"浅，否则颊面上没有任何一点能到 1）、
  半径 = 中线→颧骨 × **1.05**。

### 实测（`_scratch\dbg_blush_face.py`，脸特写 320×320，含"摘掉贴图遮罩"的纯着色器路径）

| 模型 | 变化像素 | 最大像素差 | 左右像素 |
|---|---|---|---|
| 胡桃 | 5799 | 0.192 | 2897 / 2902 |
| 芙宁娜 | 1786 | 0.180 | 890 / 896 |
| 雷电将军 | 6719 | 0.133 | 3381 / 3338 |
| 奥黛塔（浅肤色） | 6733 | 0.078 | 3423 / 3310 |
| 初音ミク（老 PMD，脸被刘海挡） | 272 | 0.192 | 233 / 39（一侧被头发挡住） |

验收：`check_blush_face.py` **failures=0**（5 个模型）；`audit_mmt_toon.py` **2 个已知假失败**
（`remove_glow` / `set_eye_shadow` 返回 CANCELLED 属正常）。

### 顺带修掉的脚本问题

* `audit_mmt_toon.py` 里 `blush_region` 的解包还是 4 个返回值 → 改成 7 个（不然审计直接崩）。
* `check_blush_face.py` 有两条**过时断言**：一条断言"把所有材质都加腮红，头部以下会变" ——
  但这个脚本渲的是**脸部特写**，身体根本不在画面里（实测对照与只加脸的强度完全相同，
  是空断言）；另一条对"可见脸被刘海挡住"的老 PMD 卡绝对像素数。现在前者改成打印参考值、
  后者在小脸模型上显式跳过并报数。


## 1.7.2 修订（二）—— 按要求**移除腮红功能**

作者要求："去除腮红功能"。做法是把腮红从插件里**删干净**，而不是留个开关：

* `__init__.py`：面板上的「添加腮红（只给脸）」「脸=当前材质」「清掉」三行 + "脸材质/腮红机制/⚠"
  提示全部删除；`add_blush` / `set_face_material` / `clear_face_material` 三个操作符与它们在
  `CLASSES` 里的注册一并删除；模块说明与 `bl_info` 描述里的"腮红"字样去掉。
* `mmt_shading.py`：腮红节点链、腮红的 10 个输入插座、`cheek_mask` 助手全部删除；
  主色链直接接条带/渐变的结果（原来经过腮红混色）。**轮廓光与输出级原样保留。**
* `mmt_materials.py`：腮红常数与 `blush_*` / `place_blush` / `cheek*` 函数，以及只服务腮红的
  "认脸"助手（`face_materials` / `_material_zone` / `_face_zone_scores` / `_neck_z`）全部删除。
* 资产重建：`MikuMikuToonShading.blend` 从 78 节点 / 34 插座变成 **50 节点 / 22 插座**
  （20 个输入：底色…渐变强度，**没有任何腮红插座**）。
* 三语 README 更新（功能表、面板示意、腮红小节）；`tools/check_blush.py` 与
  `tools/check_blush_face.py` 删除；审计恢复成 1.7.2 版并只去掉腮红断言。
* 实测：`one_click` 正常、面板无腮红按钮、材质组的输入里没有腮红；
  **渲染与移除前完全一致**（胡桃 36910 个角色像素、平均 0.413 —— 腮红默认本来就是关的）。

## 1.7.2 修订（三）—— 泛光性能（开泛光的代价从 +2.9 秒降到 +0.5 秒）

作者要求：「性能优化，不启用泛光要3秒，启用却要7秒（尽可能的优化性能到最少）」。

结论先放这儿（**3840×2160、胡桃、同机、预热一帧后"关/开"交替各 3 轮取中位**）：

| 构建 | 泛光关 | 泛光开 | 开泛光多花 |
| --- | --- | --- | --- |
| 旧 1.7.2（4.5，合成器默认 CPU） | 2.83 s | 5.17 s | **+2.34 s（+97%）** |
| 本版（4.5） | 2.17 s | 2.63 s | **+0.46 s（+21%）** |
| 旧 1.7.2（5.2） | 2.11 s | 2.55 s | +0.44 s |
| 本版（5.2） | 2.12 s | 2.55 s | +0.43 s |

再把三种状态分开量（同一进程、预热一帧后交替、取最小）：

| 状态（4.5，3840×2160） | 旧 1.7.2 | 本版 |
| --- | --- | --- |
| 什么都没开 | 1.93 s | 2.14 s |
| 只开 Emit 通道 | 2.15 s（+0.22） | 2.45 s（+0.32） |
| **泛光全开** | **4.65 s（+2.72）** | **3.12 s（+0.99）** |

也就是：**开泛光的"总"开销（Emit 通道 + 合成器）从 +2.72 秒降到 +0.99 秒（约 1/2.7）**，
其中合成器那一段从 +2.34 秒降到 +0.46 秒（约 1/5）。剩下的 +0.99 秒里，
Emit 通道（+0.3 秒）是泛光的光源、省不掉，其余是合成器每个节点的一次调度。
作者那边的 3 秒 / 7 秒，按同一比例大致会变成 3 秒 / 4.5 秒。

### 改了三处（按收益排序）

* **合成器切 GPU** —— 4.5 的合成器**默认走 CPU**，而泛光整条链都在合成器里。
  4K 实测：CPU 上泛光增量 **+3.01 秒**，GPU 只要 **+1.04 秒**，而且两张图**逐像素一致**
  （最大亮度差 0.004）。点「添加泛光」时自动切到 GPU；**用户原来的设置会被记住，
  摘掉泛光时原样还回去**。5.2 默认已经是 GPU，不动它。
* **Glare 质量 HIGH → MEDIUM** —— 两层 Glare 是泛光里最贵的一段。4.5 的 CPU 合成器上
  HIGH→MEDIUM 省 **0.6 秒**、HIGH→LOW 省 0.8 秒，而画面最大亮度差只有 **0.016**（MEDIUM）
  / 0.028（LOW）：泛光是大半径低频的东西，金字塔少一级看不出来。
* **可选的降分辨率计算（`GLOW_CANVAS`，默认关）** —— 把泛光前段放到 1/N 画布上算、
  末尾再升回全分辨率（画面本身不经过降采样）。量下来**只有 CPU 合成器上划算**：
  0.5 画布让 4.5 CPU 的增量从 +3.38 秒掉到 +1.13 秒；但 GPU 合成器上一点都不省
  （+0.47 vs +0.49），却会让剪影外的光往外摊一点（角色上的泛光 **-16%**）。
  所以**默认 1.0：一个像素都不动**，只在"显卡用不了、只能 CPU 合成"时手改成 0.5。

### 画面到底变了多少（4K 同机位逐像素）

* 4.5：全画面平均差 **0.0021**、最大差 0.0196；**剪影外那圈光 0.0669 → 0.0668（没变）**。
* 5.2：平均差 0.0015、最大差 0.0118；剪影外 0.0561 → 0.0581。
* 跨模型统一性（`tools/check_glow_uniform.py`，奥黛塔/芙宁娜/胡桃/雷电将军）
  **failures=0**，最大/最小 **1.14 倍**（旧版 1.09 倍）。
* 唯一能测出来的差别：**角色身上**沾到的泛光比旧版低约 **9%**（0.0841 → 0.0766，
  暗色模型上更明显）。原因是 Glare 降到 MEDIUM 后外层金字塔少一级，光更集中在外圈；
  剪影外那圈（"泛光看得见的那件事"）没动。想要旧版的贴合感，把 `mmt_glow.GLOW_QUALITY`
  改回 `"HIGH"` 即可。

### 还能不能再压？（量完了：不能，已经贴地板）

作者追问"还可以压缩到极致吗"。把 4K 下剩下的约 +1.0 秒逐段量开（同一进程、
预热后交替取中位，脚本 `_scratch/bench_trim.py` / `bench_trim3.py` / `bench_trim4.py`）：

| 这一段 | 4.5 实测 | 5.2 实测 | 能不能省 |
| --- | --- | --- | --- |
| Emit 通道（多渲一张 AOV，泛光的光源） | +0.33 s | +0.34 s | **不能** —— 去掉它泛光就不再由"模型自己的自发光"驱动 |
| 合成器框架（空树 RLayers→Composite 也要花） | +0.33 s | +0.35 s | **不能** —— 只要用合成器就要付 |
| 泛光本身的运算（两层 Glare + 模糊 + 15 个逐像素节点） | +0.33 s | +0.33 s | 见下 |

逐项验证"泛光本身"这 0.33 秒能不能抠（都是交替 A/B，两条曲线漂移自动抵消）：

* **每多一个节点 ≈ +0.001 ~ 0.009 s**（往树里插 4 个"原样穿过"的节点量出来的）
  —— 所以删节点是白费劲：删 4 个才 0.03 秒。
* **Glare 质量 MEDIUM→LOW**：GPU 上 **0.00 s**（只在 CPU 合成器上省 0.18 s）。
* **只留一层 Glare**（删掉贴着亮部的 core）：**−0.02 s**，而画面最大差 0.081（看得出来发平）
  —— 白赔画面。
* **去掉外发光模糊**、**整支外发光全删**：**0.00 s**，而且胡桃这张图**逐像素完全一致**
  （原因见下面那条：门槛 0.60 对深色模型根本不触发）。
* **"压到黑"节点**（LIGHTEN 夹负数）：画面逐像素一致，省 0.03 ~ 0.09 s —— 在噪声里，不值当改管线。

**结论**：剩下的 ~1 秒里约 2/3 是"多渲一张 AOV + 合成器本身要开着"，1/3 才是泛光运算，
而泛光运算里每一刀都只有 0.00~0.02 秒。真要再往下砍只剩两条路，都是改效果而不是优化：
把 Emit 通道去掉（泛光改成吃画面亮度）、或者干脆不起合成器。所以这一轮**没有改动管线** ——
量出来不值得为噪声级收益冒改画面的风险。真要省，只有 CPU 合成器的场合值得把
`GLOW_CANVAS` 改成 0.5（那一刀 2.25 秒）。

### 顺带修掉的工具误报

`tools/audit_mmt_toon.py` 有三条**过时断言**（旧包同样失败，属误报）：

* 面板按钮数还按"有腮红"时的 **9** 个算 —— 腮红已按要求删除，现在是 **8** 个；
* 第二次 `remove_glow`（没东西可摘）和 `set_eye_shadow`（模型里没有「目影」材质）
  返回 `CANCELLED` 被判成失败 —— 这两种 CANCELLED 都是正确行为。

现在只对**首次**调用要求 `FINISHED`；改完两个 Blender 的真实配置里审计 **0 FAIL**。

## 1.8.0 —— 移除腮红功能 + 泛光性能大修

版本号从 **1.7.2** 抬到 **1.8.0**：下面三条「1.7.2 修订」当时版本号没动（只装在本机），
内容全部随本版发布，所以在这里正式收口。

* **腮红功能移除**（作者要求）—— 面板三行按钮、三个操作符、`mmt_shading.py` 的腮红链与
  10 个输入插座、`mmt_materials.py` 的腮红常数与认脸助手全部删掉；卡渲资产从
  **78 节点 / 34 插座**重建为 **50 节点 / 22 插座**。实测**渲染与移除前逐像素一致**
  （腮红本来就是关的）。详见「1.7.2 修订（二）」。
* **泛光性能**：4K 下开泛光的**总**开销（含 Emit 通道）**+2.72 秒 → +0.99 秒**，
  其中合成器那一段 +2.34 → +0.46 秒。做法是「添加泛光时把合成器切到 GPU」+
  「Glare 质量 HIGH → MEDIUM」+ 新增可选的 `GLOW_CANVAS`（默认关闭）。画面：剪影外那圈光
  **不变**，角色身上低约 9%。详见「1.7.2 修订（三）」，以及那一节里的"还能不能再压"拆账
  （结论：不能，剩下的 2/3 是 Emit 通道与合成器框架的结构成本）。
* 完整性校验 / 水印三态 / 损毁画面 / 强制署名与 1.7.2 一致（`mmt_integrity` 未改动）。
* 跨模型泛光统一性 `tools\check_glow_uniform.py` **failures=0**（1.14 倍，1.7.2 是 1.09 倍）；
  两个 Blender 的真实配置审计 **0 FAIL**（顺带修掉审计脚本里三条过期断言）。
* 顺带修掉**打包器**里的同类假失败：`tools/package_mmt_toon.py --verify` 的安装自检
  一直要求面板按钮 **>= 9** 个（腮红时代），删掉腮红后每次 `--verify` 都报"按钮不全" ——
  门槛改成 8，三个 Blender 的安装自检重新 **failures=0**。
* 交付物：`dist\MikuMikuToon-1.8.0.zip`（13 文件 + 清单，含插件说明三语）。

## 1.8.0 修订（一）—— 描边按 MMD 的 edge_flag：眼和嘴不该有描边

作者报「嘴部描边出问题了」（嘴上多了一圈不该有的黑边、黑线穿过嘴唇，只有跑过一键卡渲才这样），
紧接着补了一句「眼睛也不应该有描边」。

### 根因：mmd_tools 建边壳只读 `edge_weight`（多粗），**没读 `edge_flag`（画不画）**

* MMD 的每个材质有两个描边参数：**edge_flag = 画不画**、**edge_size/weight = 多粗**。
* mmd_tools 的「边缘预览」是**一个** Solidify 修改器 + 每个材质一个 `mmd_edge.<名>` 材质；
  对"描边关"的材质它**照样按 edge_weight 把壳全长出来**（作者模型里眼「白目/目/星目」、
  嘴「口线/口舌/齿」都是 **关 / 1.00**，也就是满粗细的壳贴在脸上），只是把那些面换成共享的
  **透明**材质 `mmd_edge.disabled` 盖住 —— 全靠那层透明在挡。
* 那层透明一旦失效，壳就露出来。**实测复现**：把 `mmd_edge.disabled` 的 Alpha 点成 1
  （4.5 与 5.2 都一样），眼睛立刻多一圈黑边、嘴上多一条黑线，头发/领子也一起长边，
  与作者的截图完全一致。

### 修法：从几何上解决，不看材质脸色

`mmt_materials.apply_edge_preview()` 末尾新增 `drop_disabled_edges()`：把**所有相邻面都属于
「描边关」材质**的顶点在 `mmd_edge_preview` 顶点组里的权重**清零**。
壳厚 = 全局粗细 × 顶点组权重，权重 0 的顶点长不出壳 —— 于是不管那层透明在不在，
眼、嘴、目影这类 MMD 明说"不画描边"的地方都不会再出现描边。
跨材质的边界顶点保持原样，免得把相邻材质（比如嘴唇对皮肤）的描边啃掉一块。

### 验证

* 复现脚本 `_scratch/repro_disabled_visible.py`（把 `mmd_edge.disabled` 手动点成看得见）：
  **修前**眼一圈黑边 + 嘴一条黑线；**修后**眼、嘴干净，头发/领子/头饰的描边照旧。
  尼可清掉 14220 个顶点、雅珂达 10736 个、千夏 23573 个。
* **正常状态（透明还在）画面几乎不变**：修复前后逐像素平均差 **0.00008**，
  只有 71 个像素（占 0.017%）有差异，全部集中在嘴那一带的抗锯齿边 —— 因为那层"看不见的壳"
  本来还会在脸上投一点影/产生轻微 z 争用，现在真的没有了。
* 两个真实配置审计 **0 FAIL**、实渲 79895 像素 / 0.419、完整性 ok（4.5 与 5.2 一致）。

## 1.8.0 修订（二）—— 名字里带 瞳 / 目 / 眉 的材质一律不画描边

作者要求：「有关于：瞳，目，眉（有一个字都算）的都不要加描边」。

* `mmt_materials.NO_EDGE_NAME_HINTS = ("瞳", "目", "眉")`：材质名里**带这三个字任意一个**
  就当作"不画描边"，**哪怕模型自己把 `edge_flag` 标成"画"**。
  覆盖常见命名：瞳 / 目 / 白目 / 星目 / 目光 / 目影 / 目2 / 眉 / 眉毛 …
  只认这三个字 —— 名字里带"眼"的配饰（例如「神之眼AL」）**不**在列（作者没点名"眼"）。
* 实测：申鹤的「星目」在 MMD 里是 **开/0.54**
* 参照案例 **`C:\Users\zhouh\Desktop\Vesna_MMD\Vesna.pmx`**（作者给的那个模型）：
  25 个材质**全部**标着「描边开/0.60」，其中就有 **目(2351 面) / 瞳(192 面) / 眉(52 面)** ——
  所以这个模型天生眼睛带黑圈。本版把这三块拦下：壳权重 0.01083 → **0.00000**，
  共清掉 **2177 个顶点**；4.5 与 5.2 实渲都是"眼睛/眉毛干净、头发衣服脸的描边照旧"，
  与改动前逐像素差 3381 个像素（>0.02），全部落在脸部 148–332 行那一带。
，上一版（只认 `edge_flag`）还会给它描边，
  壳权重 0.01083；本版把它按名字拦下，权重 **0.00000**，`白目/目/眉` 本来就已按标记清零。
* 实现仍是同一处：`drop_disabled_edges()` 清零那些顶点的壳权重（几何上就长不出壳），
  跨材质边界顶点保持原样。

## 1.8.0 修订（三）—— MMD 的「底色贴图 × 材质底色」：纯色材质不再变白

作者反馈「第三方模型兼容性太差，其他游戏兼容性也差」。做了一次**模型库批量体检**
（新工具 `tools\check_compat_batch.py`：每个模型渲"原生 / 一键卡渲"两张自动对比，
18 个模型跑完），抓到并修掉一个影响面很大的兼容性 bug。

### 症状：没有底色贴图的材质**整体变白**

**经典 PMD 初音ミク**（`MikuMikuDance\UserFile\Model\初音ミク.pmd`）一键卡渲后
**整个人变白**，只剩瞳孔还有颜色：

* 它 17 个材质**没有任何底色贴图** —— 颜色全写在材质的 `diffuse_color` 里
  （材質1 = (0.133, 0.62, 0.714) 青色头发、材質13 红、材質11 黑…），
  材质里那几张 `toon01/02/03.bmp` 是 MMD 的**渐变图**，不是底色贴图；
* 我们以前只把**贴图**接进卡渲组的「底色」，没有贴图就什么都不接 ——
  于是用组的默认值（白）→ 整人变白。
* 实测数据：亮度 0.527 → **0.868**（+65%）；修好后 0.658。

### 根因：MMD 的最终颜色是「底色贴图 × 材质底色」，我们两步都只用贴图

* 没有贴图 → 拿到默认白（上面那个 bug）；
* 有贴图、但材质底色不是白的（不少游戏模型拿底色做整体压暗/染色）→ 整体偏亮。

### 修法（`mmt_util.base_tint()` + `mmt_materials`）

* 有贴图且材质底色不是纯白 → 在底色前插一个 `MULTIPLY`（节点名 `mmt_base_tint`）：
  `底色 = 贴图 × 材质底色`；纯白底色不插节点（省一遍无用乘法）；
* **没有贴图 → 直接把材质底色填进「底色」插座**（不再留默认白）；
* 这一步接在**球面层之前**（MMD 也是在反照率上先乘材质底色、再叠球面）。

### 体检结果（18 个模型：Vesna / 初音ミク / 胡桃 / 芙宁娜 / 尼可 / 艾莉丝 / 雅珂达 / 千夏 /
菈乌玛 / 奈芙尔 / 沃雅妮莎 / Eagletta / 申鹤 / 雷电将军×2 / 奥黛塔 / Typhoeus / Vodyanitsa）

* **全部无报错、无发黑、无丢几何**（角色像素全部保住，只有描边带来的 ±0.2% 变化）；
* 亮度普遍 +20% 上下是**正常**的：卡渲是全自发光平涂，mmd_tools 原生是带渐变查表的受光着色；
* 3 个模型报"丢贴图"，**是模型包自己的问题**，不是插件：
  千夏缺 `裤.png`；沃雅妮莎只有 `Skin.png` 而 PMX 指向 `skin.bmp`；
  Eagletta 的 PMX 把 `spa` / `Textures` **两个文件夹**当贴图引用（游戏拆包常见的坏路径）。

## 1.8.1（那次阴影版，**已放弃**，从未发布）—— 阴影系统试做记录

时间线：作者要求「增加阴影系统（用你逆向出来的思路）」→「还原原神阴影效果」→
「放弃阴影这个」。**整段已撤回**，交付回到 **1.8.0**（平涂、无阴影），
`bl_info` 与 zip 名都退回 1.8.0。

代码留在 git 里，随时可取回：

```bat
git checkout 686812c -- clean-room/MikuMikuToon github/MikuMikuToon   :: 逆向条带 + 暖色带 + 真实光照
git checkout 6ce20a0 -- clean-room/MikuMikuToon github/MikuMikuToon   :: 再叠"原神三段色 + 深影段"
```

放弃前已经做完并验证过的东西（记录，免得重做）：

* 分界与灯光解耦的条带（相机空间法线绕视轴转，一个数字转分界）、分界暖色带、暗部暖色渗出、
  「跟真实光照」分支（`Shader to RGB` 在 4.5 可用，能吃到真实投影）；
* 面板一栏 + `mikumikutoon.set_shadow` 操作符（不重跑一键卡渲就能改）；
* 原神结构：`shade = mix(暗部色, 浅色, 分界)` 再 `mix(深影色, shade, 深影段)`，基色 × shade；
  暗部色 `(0.66,0.63,0.80)`、深影色 `(0.50,0.47,0.70)`；
* 实测：关阴影 0.304 ↔ 原神默认 0.284；深影 0 → 0.286；无暖色 B−R −0.078 → 带暖色 −0.091；
  16 模型批量体检无报错/无发黑/无丢几何。

**结论与代价**：这套东西会**改变每一个模型的观感**（暗部整体压一档、颜色偏冷），
作者不要这个变化 —— 所以撤回，默认回到"全自发光平涂"。

## 1.8.0 修订（四）—— 描边颜色可调

作者要求「增加描边可调颜色功能」。以前描边色**只能**用模型作者写在 PMX 里的
`edge_color`（逐材质，改不了）；现在面板「其他设置」里多了一行：

* **「统一描边颜色」** 勾上 → 右边选色器选什么颜色，整个模型的描边就用什么颜色；
  不勾（默认）→ 保持原样：每个材质用它自己的 `edge_color`。
* 旁边的 **「应用」** 按钮现在同时重套**粗细**与**颜色**（不用重跑一键卡渲）；
  一键卡渲也会按当前设置套一遍。

实现要点（`mmt_materials.apply_edge_preview(..., colour=...)`）：

* 颜色写进 `mmd_edge.<材质名>` 的 MMDEdgePreview 组「Color」插座 + `diffuse_color`（视口）。
* **做了一次 Gamma 补偿**：那个组里颜色后面跟着一个 `Gamma 2.2`（`out = color ** (1/2.2)`），
  所以统一颜色时先写 `color ** 2.2` —— **面板上选什么，渲出来就是什么**
  （实测：选 (0.6,0,0) 描边像素平均 (0.32,0.03,0.03)、选 (0,0,1) → (0.30,0.23,0.71)、
  选白 → 0.75 亮）。用模型自带颜色时保持 mmd_tools 的原样写法，画面与以前逐像素一致。
* **"不画描边"的材质不受影响**：它们用的是共享的透明材质 `mmd_edge.disabled`，
  我们的颜色查找按 `mmd_edge.<材质名>` 走，根本找不到它；再加上 `drop_disabled_edges()`
  本来就把这些材质的壳权重清零了。实测 Vesna（目/瞳/眉 都是"描边关"）统一成白色后，
  眼睛周围**没有**白圈。

## 1.8.2（**已删除、不发布**）—— 日志与构建号试做记录

时间线：作者要求「报错检查日志修改」→ 做了日志（`mmt_log.py` 三档 + 14 处静默异常改成有记录 +
48 处操作日志 + 面板「打开日志」）与「构建号」（面板底栏 / 日志抬头 / 清单 `build` 字段）→
作者说「删除 1.8.2 版本回退 1.8.0」→ **整段撤回**，交付回到 **1.8.0**。

代码留在 git 里，随时可取回：

```bat
git checkout e1c21d7 -- clean-room/MikuMikuToon github/MikuMikuToon   :: 日志系统
git checkout 1f08db0 -- clean-room/MikuMikuToon github/MikuMikuToon   :: 再叠构建号
```

撤回前验证过的东西（记录，免得重做）：

* 日志三档落盘、`error` 档带 traceback、写不进去也不影响插件；
* **日志上线第一天就抓到一条真实的静默差异**：5.2 上 `CompositorNodeBlur` 没有
  `size_x` / `size_y` 属性（尺寸改到插座上了），所以**外发光的模糊半径没设上** ——
  表现是 5.2 的泛光比 4.5 少一层外发光，以前完全静默；
* 排查"没有窗口选项 + 报错"时的两个可复用工具（还在 `_scratch\`）：
  `panel_dump.py`（逐项 dump 面板）、`real_session.py`（真实配置全流程 0 失败）。

**遗留（下次要做的话）**：5.2 的外发光模糊半径没设上；要么用 `Size` 插座设
（会改变 5.2 的泛光观感），要么继续这样（跟 4.5 不一样）。

## 1.8.0 修订（五）—— 纯灰的材质底色不再当染色（其他游戏模型发暗的主因）

作者反馈「插件对其他游戏兼容性差，终末地角色皮肤偏黄黑（不亮暗沉）」，
测试文件 `D:\da\Liino`（明日方舟：终末地 Liino 的 MMD 转换包）。

**量化**（同一取景、皮肤像素平均，和包里的官方海报比）：

| | 明度 | 色相 |
|---|---|---|
| 官方海报（目标） | 0.775 | 2.6° |
| 修之前 | **0.654**（暗 16%） | 10.1° |
| 修之后 | **0.718**（≈ 贴图自身的 0.737，97%） | 9.7° |

**根因**：这个包**每个材质**的底色都是 `(0.8, 0.8, 0.8)`（转换器统一写的默认值）。
MMD 的渲染是 ``贴图 × (材质底色 × 光照 + 环境色)`` —— **纯灰的底色不是颜色，是"受光程度"**：
MMD 模型默认就是"0.8 灰底 + 0.4 环境色"，在 MMD 里那代表"全亮"。
而卡渲是**全自发光**（不打光），再乘 0.8 只会平白压暗 20% —— 正好对上量到的 −16%
（0.8 × 预设亮度 1.05 = 0.84）。

**修法**（`mmt_util.tint_from_diffuse`，`base_tint` 先过它）：

* **有色偏**（最大最小差 > 0.05）→ 当染色，原样乘（初音ミク 那种纯色材质靠的就是它）；
* **纯灰且不暗**（亮度 ≥ 0.6）→ **不乘**：0.8 灰、1.0 白这类"默认值"不再压暗；
* **纯灰但明显压暗**（亮度 < 0.6）→ 保留（作者是故意做暗件的）。

**全量回归**（19 个模型 = 终末地 Liino + 原有的 18 个）：无报错、无发黑、无丢几何；
每个模型都有 **6 ~ 29 个灰底材质**受这条规则影响 —— 说明这是**系统性**的压暗，不只是终末地。
`tools\check_compat_batch.py` 现在多报一列「**灰底不算染色 N**」，以后一眼就能看出这条规则有没有生效。

**保留**：初音ミク 的「纯色材质不再变白」（那些材质是**有色偏**的，照旧当染色）。

## 1.8.0 修订（六）—— 面板不再"少几个选项"（draw() 里不许写场景）

作者贴出了报错全文，就是上一轮「没有对应的窗口选项 + 报错」的真凶：

```
File "...\MikuMikuToon\__init__.py", line 173, in draw
    context.scene["mmt_edge_use_color"] = 0
AttributeError: Writing to ID classes in this context is not allowed:
Scene, Scene data-block, error setting Scene.mmt_edge_use_color
```

**面板 `draw()` 里在写场景**。Blender 有些上下文（文件浏览器、预览渲染、受限上下文…）
**禁止写 ID**；一抛异常，**这一行下面的所有行都画不出来** —— 所以作者看到的是
"面板上没有那个选项"，而"报错"就是这条 traceback。两件事是同一个 bug。

**修法**：

* 面板要用的场景属性（描边粗细/统一描边颜色/描边颜色/烧录署名/署名文字/不透明度/提示已弹过）
  全部改成**注册过的真属性**（`bpy.types.Scene.mmt_*`）—— 它们**永远存在**，
  面板不需要（也不允许）现场补建；
* `draw()` 里**一个字节都不写场景**，只读；
* 顺带把属性写成正经的 UI 类型：`mmt_edge_color` 现在是带取色器的颜色属性、`mmt_edge_scale` 有范围与精度，
  比以前的裸自定义属性好用；
* 老场景不受影响：Blender 的 `scene["名字"] = 值` 在属性已注册时**会路由到注册属性**，
  所以以前存下来的设置照样读得到（实测确认）。

**新增两道检查**（这次是靠"作者贴报错"才发现的，不能再靠运气）：

* `tools\audit_mmt_toon.py`：① 静态检查 —— `draw()` 的源码里不许出现写场景的语句；
  ② 运行时 —— 拿一个"**写就抛**"的假场景真画一遍面板，必须照样画全。
  这样以后任何人往 draw 里塞一句写操作，审计当场 FAIL。

## 1.8.1 —— 正式发布（描边颜色 + 其他游戏兼容性 + 面板修复）

> 注意：之前的「1.8.1」是那次**已放弃的阴影系统**（记录在本文件后面，从未发布）。
> 这一节是 1.8.1 的**正式内容**。

把 1.8.0 之后攒下的修订收口成一个发布版：

1. **描边颜色可调** —— 面板「统一描边颜色」+ 取色器；不勾就用模型自带的 `edge_color`，
   勾上就统一。「应用」同时重套粗细与颜色。写色时对 `Gamma 2.2` 做了反向补偿（选什么显示什么）。
2. **描边认 MMD 的「画不画」** —— `edge_flag = 0` 的材质几何上不长壳；
   名字里带 **瞳 / 目 / 眉** 的一律不画描边（哪怕模型标着"画"）。
3. **其他游戏转来的模型不再发暗** —— 纯灰的材质底色不再当染色（终末地 Liino 皮肤
   0.654 → 0.718，≈ 贴图自身的 97%）；19 模型批量体检无报错/无发黑/无丢几何。
4. **面板不再"少几个选项"** —— `draw()` 只读（以前在里面写场景，受限上下文一抛异常，
   后面的按钮全都画不出来）；面板属性改成注册属性，并加了静态 + 运行时两道审计检查。
5. **泛光性能** —— 4K 下开泛光的总开销 +2.72 秒 → **+0.99 秒**。

验证：两个真实配置 + 隔离配置 audit 0 FAIL（含新增的 `draw()` 只读两条）；
实渲 79895 像素 / 0.419（4.5 与 5.2 一致）；完整性 ok；`package_mmt_toon.py --verify` 三处
failures=0；`check_github_docs problems=0`。

## 1.8.1 修订（一）—— 署名改成强制：取消「烧录署名」选项

作者要求「取消强制烧录选项，强制执行不能选择」。

* 面板上原来的三个可选项（**烧录署名** 勾选框 / **署名文字** / **不透明度**）**全部去掉**，
  换成一行说明：`署名：强制烧录，不可关闭（选项已取消）`（跟「损毁」那行同一个风格）；
* **一律烧录**：一键卡渲与渲染前处理器都不再判断开关，画面一定带上署名；
* **文字固定**：正常态永远是 `渲染 BVToon / @BVan`；被改过/未验证的副本由完整性决定
  （「未授权修改版」/「未验证副本」）—— 以前的"面板文字可改"也一并取消；
* **不透明度固定** 0.15（85% 透明）；
* 场景属性 `mmt_stamp_on` / `mmt_credit_text` / `mmt_credit_alpha` **不再注册**（面板没有它们了）；
  老场景里存下来的值不会报错，只是不再被读取；
* 审计新增 4 条检查，把"关不掉"钉死：
  老开关全设成关 + 自定义署名文字 + 透明度 0 → 走一遍强制署名，画面**仍然**是默认署名；
  以及"面板上没有署名的可选项"。

## 1.8.1 修订（二）—— 泛光细化：折叠菜单 + 三个游戏预设

作者要求「泛光细化（以折叠菜单的方式添加在泛光下），增加不同游戏对应的按钮」。

* 「添加泛光」下面多了一个**折叠子面板**「**游戏泛光预设**」（`bl_parent_id` 挂在主面板下，
  `DEFAULT_CLOSED` 默认收起），里面三个按钮：
  「**终末地泛光**」「**原神泛光**」「**绝区零泛光**」；
* 每个按钮 = 把这五個参数写进泛光组节点（**作者给的数值，逐值实现**）：

  | 按钮 | 强度 | 阈值 | 大小 | 外发光 | 增益 |
  |---|---|---|---|---|---|
  | 终末地泛光 | 1.10 | 0.55 | 9 | 0.24 | 1 |
  | 原神泛光 | 0.08 | 1.20 | 9 | 0.24 | 1 |
  | 绝区零泛光 | 0.10 | 1.30 | 9 | 0.24 | 1 |

* 场景里还没有泛光时，点预设会**先自动加一层**（等价于点「添加泛光」）再套参数；
  面板上还写着当前套的是哪个预设 + 三行数值（省得猜）；
* 实现：`mmt_glow.LOOKS` 表 + `mmt_glow.apply_look(scene, 名字)` + 操作符 `mikumikutoon.glow_look`；
* 审计新增 4 条：折叠菜单挂在主面板下且默认折叠、在**禁止写场景**的上下文里能画出来、
  三个预设写进去的数值**逐个与作者给的对照**。

**实测**（胡桃，400×480，暗底，整幅平均亮度）：自带自动强度 0.2774 ｜
终末地泛光 **0.3355**（+21%，非常强，亮部会爆白）｜ 原神泛光 0.2765 ｜ 绝区零泛光 0.2771。
—— 想要多强就改节点上的「强度/阈值」，面板上那行数字就是当前值。

## 1.8.1 修订（三）—— 泛光收成一个独立小区块（底色更深）

作者要求「把泛光与展开向合并到一个单独的小区块（颜色深一点的）」。

以前泛光按钮在「其他设置」里，而游戏预设是**子面板**（子面板只能画在面板末尾，落不到按钮旁边）。
现在合成**一个独立的小区块**：

```
[泛光]                        ← 独立 box（比周围深一档）
   [添加泛光]  [🗑]
   ▸ 游戏泛光预设              ← 折叠头（开关 + 三角图标，默认折叠）
     └ 展开后**再套一层 box**（更深的底色）
         [终末地泛光] [原神泛光] [绝区零泛光]
         三行数值
```

* 折叠改用**场景开关** `mmt_glow_presets_open`（注册属性，默认 False）+ 三角图标
  （`TRIA_RIGHT`/`TRIA_DOWN`）—— Blender 的 Python API 没有"布局内可折叠容器"，
  子面板塞不进 box，只能这么折；
* 删掉了子面板类 `MIKUMIKUTOON_PT_glow_presets`（注册表里也去掉了）；
* 面板绘制依然**只读**（开关是由用户点的，属于 Blender 的正常写入路径）；
* 审计同步改：折叠开关是注册属性且默认折叠、**展开后整个面板仍能画出来且正好 3 个预设按钮**、
  按钮与预设同框、三个预设数值逐个对照作者给的数。

## 1.8.1 修订（四）—— 泛光预设跟着泛光显隐

作者要求「可不可以改成点击添加泛光后出现，点击删除泛光后隐藏」。

* 「**游戏泛光预设**」那一行（以及展开后的三个按钮）**只在场景里真的有泛光时才画**：
  没泛光时区块里只有「添加泛光 / 移除」，外加一行提示
  `点「添加泛光」后，这里会出现各游戏的泛光预设`；
* 判断用的是 `mmt_glow.glow_state(scene)`（**只查合成器里的节点，不建树、不写场景** ——
  `draw()` 必须只读这条底线不能破）；
* 点「移除泛光」时顺手把 `mmt_glow_look`（当前套的预设）与 `mmt_glow_presets_open`（展开状态）
  清掉 —— 否则再加泛光时会显示上一次的旧信息；
* 审计把这条**状态机**钉住了：
  ① 没泛光 → 预设按钮 0 个（就算开关是开的）；
  ② 加泛光 + 展开 → 正好 3 个；
  ③ 点「移除泛光」→ 又回到 0 个，且 `open` / `look` 都被清空。

## 1.8.1 修订（五）—— 区块重划：「其它设置」（描边 + 目影）与「介绍」

作者要求「描边和目影也单独拆开组合成"其它设置"，原本的"其他设置"改为"介绍"」。

面板现在是四个区块：

```
[MikuMikuToon 一键卡渲]   模式 / [一键卡渲] / 提示
[泛光]              [添加泛光] [🗑] +（有泛光时）折叠的「游戏泛光预设」
[其它设置]           描边粗细 + [应用] ／ [设置目影] ／ 统一描边颜色 + 取色器   ← 新拆出来的功能块
[介绍]              署名（强制烧录，不可关闭）／ 使用条款（三语）／ 损毁（唯一档位，无选项）
维护：BVan / DEEPSEEK · MikuMikuToon x.y.z
```

* 描边那两行（粗细 + 应用、统一描边颜色）从原来的「其他设置」挪进新的「其它设置」，
  和「设置目影」合成一个**功能块**；
* 原来那块改名「**介绍**」，只留说明性内容（署名 / 条款 / 损毁）；
* 审计新增 3 条**结构断言**（按绘制顺序判定归属，以后谁挪错了当场报）：
  ① 有「其它设置」与「介绍」两个区块且顺序正确；② 描边与目影都在「其它设置」里（介绍之前）；
  ③ 条款在「介绍」里。

## 1.8.1 修订（六）—— 游戏泛光预设改成「按模型收力」（作者报"开泛光后角色变半透明 / 崩坏"）

作者拿 `D:\black sawn`（奥黛塔 黑天鹅）试 1.8.1 的泛光预设，报「开启泛光后角色变半透明」。

**先量，再修**（同一取景、alpha 认角色）：

| 状态 | 平均亮度 | 细节(梯度) | 爆白 |
|---|---|---|---|
| 卡渲（无泛光） | 0.569 | 0.0646 | 30.0% |
| 自动泛光（强度 0.11） | 0.660 | 0.0525 | 35.6% |
| 终末地泛光（原值 1.10） | 0.924 | **0.0182** | **72.8%** |
| 终末地泛光（收力后 0.22） | 0.727 | **0.0446** | **40.1%** |

排查结论：

* **不是 alpha 被写坏**：开/关泛光，角色像素的 alpha 都是 1.000（中位数也是 1.000）——
  "看着半透明"是**整幅被泛光糊成一片白**（平均 0.924）造成的观感；
* **不是外发光那层**：把「外发光」从 0.24 降到 0 几乎没变化（细节 0.0137 → 0.0132）；
* **「阈值」在我们管线里几乎不起作用**：0.55 / 0.95 / 1.30 三档结果几乎一样 ——
  因为泛光源是 **Emit 通道（全自发光 = 整个角色都是发光源）**，阈值只卡"画面"那一项；
* **真凶是「强度」**：细节随强度线性掉（0.10 → −18%、0.30 → −32%、0.60 → −45%、1.10 → −65%）。
  作者给的那三组数值是在**有光照的管线**里定的（那边泛光源只有少数高光像素），
  搬进全自发光管线就会糊。

**改法**：`apply_look(..., tame=True)`（默认开）

* 套预设时先量**这个模型**的自动强度（剪影外目标 0.16 对应的值），
  把预设强度收到 `自动值 × GLOW_LOOK_FACTOR(=2.0)` 以内；黑天鹅实测 1.10 → **0.20~0.22**；
* 面板上多一个「**按模型收力（推荐）**」开关（注册属性 `mmt_glow_tame`，默认开）——
  关掉就**原样使用作者给的数值**（审计里两条检查分别盯住这两种行为）；
* 阈值/大小/外发光/增益**照原值写**，不动。

## 1.8.1 修订（七）—— 按模型自适应曝光（作者选 B；修"亮色材质细节被削平"）

承接修订六：黑天鹅那种模型的问题不只是泛光，**卡渲本身**就把亮色材质（银饰、白靴、丝袜）
削成一片白 —— 实测脚部区域 **67.4% 爆白**、带子/扣件的形体全没了（原生靠光照压出来的形体，
平涂全自发光没有明暗可分）。

**先量曲线**（`_scratch\sweep_exposure.py`，角色区域爆白占比）：

| 亮度 | 黑天鹅 | 胡桃（对照） |
|---|---|---|
| **1.05（原默认）** | **29.4%** | 16.8% |
| 0.95 | **1.7%** | 1.7% |
| 0.85 | 0.1% | 0% |
| 0.75 | 0% | 0% |

结论：**降到 0.95 就几乎不削顶**；而"正常模型"在 1.05 下本来就有 16% 左右削顶
（那是作者认可的观感，**不该动**）。所以规则是"**只在严重削顶时才压**"：

* 触发：角色区域爆白 > **25%**（`mmt_glow.EXPOSURE_TRIGGER`）；
* 停：压到 < **3%**（`EXPOSURE_STOP`）或到下限 **0.75**（`EXPOSURE_FLOOR`）；
* 步长 0.05、最多 4 轮（`EXPOSURE_STEP` / `EXPOSURE_ROUNDS`），**闭环测量**（压一档量一次）。

**实测**：

| 模型 | 一键卡渲后的亮度 | 爆白（全身） | 爆白（脚部特写） |
|---|---|---|---|
| 黑天鹅 | 1.05 → **0.95** | 30.4% → **2.0%** | 67.4% → **7.0%** |
| 胡桃 | **1.05（不动）** | 16.5%（不超 25%） | — |

面板「一键卡渲」区块里新增开关「**按模型自适应曝光（亮部不削顶）**」
（注册属性 `mmt_auto_exposure`，默认开；关掉就回到固定 1.05）。

⚠️ **踩过的坑**：这个测量必须放在 **视图变换设成「标准」之后**。一开始把它插在描边那一步
（前面还是 AgX），AgX 会把高光压下来 → 量出来"爆白 0.0%"、自适应曝光等于没生效
（实测黑天鹅 29% 削顶被量成 0%）。审计里加了一条静态检查盯住这个顺序。

## 1.9.0 —— 正式发布（1.8.1 之后攒下的七条修订收口）

1. **描边颜色可调** —— 「统一描边颜色」+ 取色器；对 `Gamma 2.2` 做反向补偿（选什么显示什么）。
2. **描边认 MMD 的「画不画」** —— `edge_flag = 0` 几何上不长壳；**瞳 / 目 / 眉** 一律不画。
3. **其他游戏转来的模型不再发暗** —— 纯灰的材质底色不再当染色（终末地 Liino 皮肤 0.654 → 0.718）。
4. **按模型自适应曝光** —— 严重削顶（>25%）时自动压「亮度」到 3% 以下（黑天鹅 1.05 → 0.95，
   全身爆白 30.4% → 2.0%、脚部特写 67.4% → 7.0%）；正常模型（胡桃 16.5%）一点不动。
5. **游戏泛光预设** —— 终末地 / 原神 / 绝区零三组数值（逐值实现）+ **按模型收力**（默认开，
   收到 自动值 × 2 以内；黑天鹅细节 ×2.45、爆白 72.8% → 40.1%）。
6. **面板不再"少几个选项"** —— `draw()` 只读 + 属性改成注册属性 + 审计两道检查。
7. **署名强制执行** —— 三个可选项取消，一律烧录、文字固定。

外加：泛光性能（4K 总开销 +2.72 秒 → +0.99 秒）、面板重排成四个区块、泛光收成一个独立小区块
（预设随泛光显隐）、`tools\check_compat_batch.py` 模型库批量体检。

验证：三个环境（隔离 + XF 4.5 + Blender 5.2）审计 0 FAIL（67 项 ok）、实渲 79895 像素 / 0.419、
19 模型批量体检无报错/无发黑/无丢几何、`package_mmt_toon --verify` 三处 failures=0、
`check_github_docs problems=0`。

## 1.9.0 修订（一）—— 自适应曝光不再跟取景耦合（作者问「你真的改了吗」）

作者用黑天鹅截图问「你真的改了吗」——**问得对**：上一版的自适应曝光是拿**当前相机视图**量
"爆白占比"的，于是**结论随取景变化**：全身取景量到 26.8%（触发，亮度 1.05 → 0.95），
上半身特写只有 18.9%（不触发，亮度不动）—— 作者那种构图正好落在不触发的一侧，画面**没变化**。

**改法**：`measure_blown(scene, objects=…)` 量之前临时建一个**正交相机把整个模型框住**
（`_frame_camera`），量完删掉 —— 从此与用户取景无关；没有相机也能量。

**实测**（同一取景各测一遍）：

| 取景 | 修前 | 修后 |
|---|---|---|
| 全身 | 26.8% → 触发，亮度 1.05→0.95 | 触发（同一结论） |
| 上半身特写 | **18.9% → 不触发，画面无变化** | **触发，亮度 1.05→0.95**，该取景爆白 23.9% → **2.3%** |
| 胡桃（正常模型） | 不动 | 不动（16.0%） |

## 1.9.0 修订（二）—— 查清「加算球面层偏弱」，并加一个可调强度

作者反馈：黑天鹅用 MikuMikuToon 卡渲时**胸衣闪粉片**、**胸口饰件雕花**、**裙子印花**丢了，
mmd_tools 原生正常。按 §2 定好的五步计划逐步排查，**每一步都出图 + 出数字**。

### 先给结论

**球面层一条线都没接错，也没有被削弱。** 逐层量下来，从 UV 到贴图像素到混合系数，
我们和 mmd_tools **逐像素完全相同**；两边画面差异的**唯一来源**是：卡渲预设把底色渲得比
MMD 原生亮约 5 倍、而且明暗是平的，于是「固定亮度往上一加」的球面层在成片里被淹没。
这也解释了作者看到的「大约 1/5」——相对贡献率实测正好差 **5.7 倍**。

### 五步排查（全部实测）

| 步 | 量的是什么 | 结果 |
|---|---|---|
| 1 | 我们的 `球面 UV` ↔ mmd_tools 的 `MMDTexUV.Sphere UV`，各渲成颜色后逐像素 diff | **平均 0.00000 ／ 最大 0.00000**（13.4 万角色像素、15 个共有材质）**完全一致** |
| 2 | 只留球面贴图采样逐材质比 | 15 个材质**全部 0.00000**；贴图解析、色彩空间（都是 `Linear Rec.709`）、节点图全部一致 |
| 3 | 逐材质核球面模式 / 路径 / 混合系数 | **15/15 都是模式 2（加算）**，「有问题 0 个」：路径解析对、色彩空间对、`ADD`、系数 1.0、`Sphere Tex Fac`=1.0 |
| 4 | 挂载位置 A/B | 见下表 |
| 补 | 两边**载入后的贴图像素**逐像素比 | 15 个材质 **全部 0.00000**（含 BMP/PNG、色彩空间转换后） |

第 4 步三个挂法（同一相机、同一批物件、同一度量）：

| 挂法 | 球面净贡献 | 细节 | 判定 |
|---|---|---|---|
| **A 现状**：接在「卡渲组·底色入口」 | 0.004854 | 0.05062 | ✅ **保留** |
| B 组后：在「卡渲组·着色输出之后」加算 | 0.011457（**2.36×**） | 0.05073 | ❌ 裙摆彩条被**洗成一片奶白**，破坏已认可的观感 |
| C 色调后：等价于 MMD 的 `(amb+diff)×底色×渐变 + 球面` | 0.004683 | 0.05065 | 与 A 等价（**0.96×**），说明 A 本来就是 MMD 口径 |

> C 的 0.96× 是关键证据：**A 与 MMD 的公式等价**，不需要挪位置。

### 真正的原因（数字）

同口径「球面开 / 球面关」对比（带光，原生 `mmd_shader` 必须给光才有画面）：

| | 角色平均亮度 | 细节 | 摘掉球面后细节 | 相对贡献 |
|---|---|---|---|---|
| mmd_tools 原生 | 0.7968 → 0.7530 | 0.04566 | 0.03851（**−15.7%**） | **5.81%** |
| MikuMikuToon 卡渲 | 0.5769 → 0.5711 | 0.04943 | 0.04740（**−4.1%**） | **1.02%** |

比值 **15.7 / 4.1 = 3.8×**、相对贡献 **5.81 / 1.02 = 5.7×** —— 和作者说的「大约 1/5」对得上。
换句话说：**球面层本身是好的，是底色太亮太平，把它比下去了**；再加一个「纯白底 + 纯红球面」
的极限对照，也确认两边注入的能量同级（我们甚至略多），只是我们把它摊在更大的面上。

### 所以这一版做了什么

* **不动默认**：接法保持 A（= MMD 口径），**默认观感一个字都不变**。
* **新增面板「其他设置 → 加算球面强度」**（`mmt_sphere_add`，默认 `1.00`，范围 0–4）
  \+ **「应用」按钮**（`mikumikutoon.set_sphere_add`，不用重跑一键卡渲）。
  调回 1.00 会把加强节点整个删掉，节点树回到与默认**逐字节相同**的状态。
* **实测这个旋钮的力度（不夸大）**：×2.00 → 细节 0.03886→0.04044（+4.1%）；×4.00 → 0.04217（+8.5%）。
  黑天鹅全身均值只 +0.7% ／ +1.6% —— **它是细调，不是万能药**；根因是底色亮度差，那个属于
  观感层面，不在这一版动。

### 验证

* **默认逐字节不变**：把 HEAD 版与改后版各装进一个隔离环境，同参数实渲同一模型，
  出图 **sha256 完全相同**（`22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`）。
* 旋钮可逆：×2.00 应用后与默认的空间差异 0.001442；回到 ×1.00 后与默认差异 **0.00000000**，
  加强节点数 15 → **0**。
* 三个环境审计 **FAIL=0（各 68 项 ok）**：隔离环境 + XF Blender 4.5 + Blender 5.2。
* `package_mmt_toon.py --verify` 三处 `failures=0`；实渲正常（5.2：黑天鹅 48895 像素 / 0.517，
  Liino 73412 像素 / 0.568）。

### 顺带记录（下次少走弯路）

* `scene.ray_cast()` 在 Blender 5.2 返回 **7** 项（多一个 evaluated object），
  按 6 项解包会把 `polygon_index` 读错，进而报 `index out of range`。
* 探针脚本里**别把 socket 指针存下来**：`one_click()` 会重建材质树，之前抓的 socket 会变野指针
  （表现为 `socket.node` 是 `None`、或报 `Same input/output direction of sockets`）。
  改成只记「节点名 + 插座名」，用的时候现查。
* 量原生 `mmd_shader` 的亮度**必须先给灯**：它用 Diffuse BSDF，世界背景再亮也照不亮它，
  之前一版探针把原生渲成近黑，据此得出的「原生更暗」结论是错的。
* 量细节时要区分画面：原生那版爆白 51%，削顶会把球面差异吃掉一部分，别只看绝对差值。

## 1.9.0 修订（三）—— 修「装好了但面板不显示／有概率显示」（5.0+ 兼容加固）

作者反馈「安装好了但不显示菜单，或者说有概率显示」。**复现成功，而且原因不在安装**：
安装本身在 5.0 / 5.1 / 5.2 / 4.5 上都是好的，坏的是**注册过程不抗错**。

### 根因（两条机制，都会让面板整块消失）

1. **`register()` 中途一抛，后面的类就全注册不上**（主因）。
   旧代码是这么写的：

   ```python
   for cls in CLASSES:
       bpy.utils.register_class(cls)      # ← 没有逐项兜底
   ```

   而 `bpy.utils.register_class()` 对**同一个类调第二次**会抛
   `ValueError: register_class(...): already registered as a subclass 'MIKUMIKUTOON_PT_panel'`。
   偏偏 Blender 的做法是：**重新启用插件时不会再跑一遍模块顶层代码**，而是对着内存里那个
   模块**直接再调一次 `register()`** —— 于是第二次必抛；又因为循环没有兜底，
   **排在抛点后面的类（面板就是其中之一）就再也注册不上**。插件在偏好里显示"已启用"，
   侧栏里却没有 Toon 面板。下次启用时抛点/顺序稍有不同就可能成功 —— 这就是**"有概率显示"**。
   实测（真实日志）：旧代码在 5.0 / 5.1 / 5.2 / 4.5 / XF 4.5 **五个版本上全部**在
   `重复 register()` 这一步抛 `ValueError`。

2. **面板 `draw()` 里只要有一个控件写不出来，整个面板就不画了**。
   （和 1.8.0 修订六那个 bug 同源，那次修的是"写场景"，这次是把**每一个**控件都做成取不到就跳过。）

### 改法

* `register()` / `unregister()` 全面加固 —— **可重复调用、逐项兜底、不许半途炸**：

  ```python
  for cls in classes:
      if _class_exists(cls.__name__):
          continue                    # 已注册就跳过（不是错误）
      try:
          bpy.utils.register_class(cls)
      except Exception as error:
          print("注册失败（跳过这一项，继续注册其余的）：%s" % error)
          continue                    # ← 关键：一项失败不能让面板跟着陪葬
  ```

* 场景属性同样加 `hasattr` 前置判断（重复注册不再抛），并且**只清自己注册过的**。
* 面板正文抽成模块级 `_panel_body()`，`draw()` 外面再包一层 try/except ——
  **宁可少画几个控件，也不让面板整块消失**；真出错时面板上留一行提示、控制台打全回溯。
* 每个控件统一走 `_prop()`：属性取不到就跳过这一行，不再连累整个面板。
* `register()` 结束时打印面板注册结果（`面板已注册` / `★没注册上！`），
  以后一眼能从控制台看出问题在哪。
* 新增版本兼容工具 `_has()` / `_set()` / `_prop()` / `BLENDER_VERSION`，
  新旧版本有差异的 API 统一走这三个口子，失败只打印不抛。

### 验证：**新增两个 Blender 版本进矩阵**

原来只测 4.5 与 5.2，这次把 **Blender 5.0.0 与 5.1.0 真机下载下来**一起测
（5.0 是 Python 3.11、5.1 是 Python 3.13）：

| 检查项 | 5.0.0 | 5.1.0 | 5.2.0 | 4.5.13 | XF 4.5.12 |
|---|---|---|---|---|---|
| ① 新装后启用 | ✅ | ✅ | ✅ | ✅ | ✅ |
| ② **重复 `register()`** | ✅ | ✅ | ✅ | ✅ | ✅ |
| ③ 关掉再打开 | ✅ | ✅ | ✅ | ✅ | ✅ |
| ④ `importlib.reload` 后 | ✅ | ✅ | ✅ | ✅ | ✅ |
| ⑤ 注销再注册（不重启换版本） | ✅ | ✅ | ✅ | ✅ | ✅ |
| ⑥ 启停 8 轮面板不丢 | ✅ | ✅ | ✅ | ✅ | ✅ |

（② 和 ⑤ 在改之前**五个版本全部失败** —— 这就是那条 bug 的回归证据。）

* 三环境审计 **FAIL=0**（隔离 + XF 4.5 + 5.2，各 **79 项** ok，比上一版多 11 项：
  新增注册幂等 / 注销干净 / 重新注册 / draw 兜底等检查）。
* `package_mmt_toon.py --verify` 三处 `failures=0`。
* **默认出图与改前逐字节相同**（HEAD 版与改后版各装一个隔离环境同参数实渲，
  sha256 都是 `22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a`）——
  这次只动了注册与面板绘制，没碰渲染。

### 踩坑记录（71–73）

**坑 71**：**插件的 `register()`/`unregister()` 必须当成"会被反复调用"来写。**
Blender 重新启用插件时不重跑模块顶层代码，只再调一次 `register()`；`register_class()` 对
同一个类是**会抛**的。任何"一个类失败就整批不注册"的写法，代价都是**面板凭空消失**。

**坑 72**：**"面板不见"与"报错"往往是一件事。** 面板 `draw()` 抛异常时，Blender 是
**整块面板不画**，不是画一半；所以 `draw()` 里任何可能失败的东西都要自己兜住，
而且面板正文最好抽成函数，外面再包一层。

**坑 73**：**审计用的假面板对象要能被真 `draw()` 接受。**
我把正文抽成模块级 `_panel_body(self, context)` 之后，审计里的
`type("Panel",(),{"layout":rec})()` 因为没有方法而直接抛 `AttributeError`，
表现为"面板按钮数 0"——看起来像面板坏了，其实是探针构造得不对。
探针要跟着代码结构一起改。

### 下载与复用

为了测 5.0/5.1，`download.blender.org` 走 Cloudflare 会 403，改用镜像：
`https://mirrors.aliyun.com/blender/release/Blender5.0|5.1/blender-5.0.0|5.1.0-windows-x64.zip`
（解压到 `_scratch\_blver\`；`_scratch\compat_validate.py` 会自动把五个版本都跑一遍）。

## 1.9.0 修订（四）—— 代码大重构：抽出兼容底座，清掉重复与静默失败

这一版**不改任何功能、不改任何观感**：重构前先把"实渲结果 + 五版本兼容矩阵 + 三环境审计"
存成基线，每一步改完都跟基线比，**实渲出图始终逐字节一致**（sha256 `22ced718…31190a`，
从第一步到最后一步都没变过）。所以它是纯内部整理，作者侧看不到任何变化。

### 起因（作者：代码像屎山，繁杂代码与无用代码太多）

先把"体量"和"坏味道"分开量了一遍。**体量不是问题** —— `mmt_glow.py` 那 1000 多行是
一个完整功能（合成器泛光 + 三套游戏预设 + 按模型自动定强度）。真正的坏味道是四条：

| 坏味道 | 重构前实测 | 处理 |
|---|---|---|
| 模块伸手进别人私有 | `mmt_damage` 借 `mmt_glow` 的 **8 个 `_` 私有函数**（还带一个 `BORROWED` 自检列表） | 抽出共享底座 |
| 同一件事多处实现 | `_has`/`_set` 在 `mmt_glow` 与 `__init__` 各一份；节点/插座兜底写了三套；`_mix_factor`/`_mix_colors` 在 `mmt_util` 又一份 | 收敛成一份 |
| 静默吞异常 | 功能代码里 **22 处** `except Exception:` 后直接 `pass`，出错无从得知 | 清零 |
| 死代码 / 过期注释 | `mmt_damage` 文档还写着早删掉的 OFF/MODIFIED/ALL 三档与面板下拉框；`_polygon_count` 无引用 | 删 |

### 做了什么

**新增 `mmt_compat.py`（380 行）—— 唯一知道 Blender 版本差异的地方。**
4.5 / 5.0 / 5.1 / 5.2 之间真正会变的只有三件事：节点类型名、参数从"属性"搬到"插座"、
合成器树挂在哪个属性上。以前这三件事散在三个文件里各写一份，现在只有这里知道：

* 属性与插座：`has` / `set_value` / `set_socket` / `socket_in` / `socket_out` /
  `socket_like` / `color_sockets` / `factor_socket`
* 建节点：`new_node`（多候选类型名）/ `mix_node`（4.5 与 5.x 的混合节点不是同一个）
* 合成器树：`scene_tree` / `existing_tree` / `drop_tree` / `find_sink` / `find_source` /
  `resolve_reroutes` / `sink_input` / `tree_socket`
* 版本判定：`BLENDER_VERSION` / `HAS_COMPOSITING_GROUP` / `TREE_API` / `HAS_LEGACY_MIX`

**顺手修掉三个潜伏的判定错误**（都是"以前没炸只是运气"）：

1. `hasattr(bpy.types.Scene, "compositing_node_group")` 在 **5.2 上是 `False`**，
   而实例上是 `True`（RNA 类不暴露属性）—— 旧写法把"5.2 的合成器树挂在哪"判反了。
   现在统一走 `_has_rna_property()`（RNA 属性表）或拿真实实例问。
2. 同一个坑在 `hasattr(bpy.types.NodeTree, "interface")` 上也存在 —— 4.5 与 5.2
   其实**都**有 `tree.interface`，旧代码的判定会让 4.5 走错分支。
3. `tree_socket` 曾经把 `tree.inputs` 提前取出来放着 —— 5.2 上这个属性根本不存在，
   一取就抛。改成走到哪条分支才碰哪个属性。
4. 合成器树是新建的时候里面什么都没有，`find_sink`/`find_source` 以前**不建节点**，
   于是"被改 → 接损毁节点"在 5.2 上静默失败（审计当场抓到）。现在按需补
   `NodeGroupOutput` / `Composite` / `RLayers`。

**静默失败清零。** 22 处静默 `except` 全过了一遍：确实"有意忽略"的
（属性在本版本不存在、临时目录清不掉、试下一个候选枚举值…）加了一行注释说明是**有意**的；
其余该报的就报。审计里加了静态检查，**以后再出现静默吞异常直接 FAIL**。

**重复实现收敛。** `mmt_glow` 删掉 77 行重复助手、57 处调用改接底座；
`mmt_util` 的 `_mix_factor`/`_mix_colors`/`_color_output_index` 删掉改用底座；
`mmt_materials` 删掉无引用的 `_polygon_count`；`__init__` 把
`target_objects`/`target_materials`/`edge_colour`（本质是"从场景挑 MMD 材质"）
下沉到 `mmt_util`。

### 数字

| | 重构前 | 重构后 |
|---|---|---|
| 总行数 | 4275 | **4119** |
| 其中"版本兼容代码" | 散在 3 个文件里 | **集中在 `mmt_compat.py` 380 行** |
| 功能代码 | 4275 | **3739**（−536） |
| 跨模块私有引用 | 8 处 | **0** |
| 功能代码里的静默 except | 22 处 | **0** |

逐文件：`mmt_glow.py` 1076→819（−257）｜`__init__.py` 983→852（−131）｜
`mmt_materials.py` 652→583（−69）｜`mmt_damage.py` 297→247（−50）｜
`mmt_shading.py` 487→467｜`mmt_util.py` 540→531｜`mmt_integrity.py` 240→240（本来就干净）。

### 验证（每一步都跟基线比）

* **实渲逐字节一致**：`22ced71858bef9fe62730743547c630a4d3d1492c4b5ba910523e06f0c31190a` ——
  重构全程没变过（每一步都重跑）。
* **三环境审计 FAIL=0，各 83 项 ok**（比上一版 +4 项：新增"无静默 except"
  "无跨模块私有引用""版本兼容集中在 mmt_compat""mmt_compat 已加载"四道卫生检查）。
* **五版本兼容矩阵全绿**：5.0.0 / 5.1.0 / 5.2.0 / 4.5.13 / XF 4.5.12（各 6 项）。
* `package_mmt_toon.py --verify` 三处 `failures=0`；`check_github_docs problems=0`；
  `install --check` 两处 ok。

### 踩坑记录（75–77）

**坑 75**：**`hasattr` 对 Blender 的 RNA 类不可靠。** `hasattr(bpy.types.Scene, X)`
可能是 `False` 而实例上是 `True`（`bl_rna.properties` 里也有）。判断"某个版本有没有某属性"
要问 RNA 属性表或真实实例，**不要问类**。

**坑 76**：**重构要先把"不变的东西"变成数字。** 这次先把实渲 sha256、五版本矩阵、
审计项数存成 `_scratch\refactor_baseline.json`，每改一步跑一次比对 —— 不然"我改的只是
代码结构"这句话没有任何证据。也正因为有这个门槛，才当场抓到"5.2 上损毁接不上"这个
**本来就有、只是审计没覆盖**的问题。

**坑 77**：**"重复实现"最容易藏版本判定。** 同一个 `hasattr(scene, "compositing_node_group")`
在三个文件里各写一遍，于是同一个错误也写了三遍。收敛到一处之后，一次修好三个地方。

### 复用脚本

`_scratch\refactor_baseline.py`（存/比基线：实渲 sha256 + 三环境审计 + 五版本矩阵 +
代码度量）｜`_scratch\annotate_excepts.py`（给有意忽略的 except 补说明）｜
`_scratch\refactor_glow_swap.py`（把旧助手调用批量改接底座）。
