import bpy, addon_utils, sys, os, re, shutil, tempfile, traceback

FAIL=[]

def chk(name, ok, detail=""):

    print("  [%s] %s%s" % ("ok  " if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""))

    if not ok: FAIL.append(name)

bpy.ops.wm.read_factory_settings(use_empty=True)

# 启用 mmd_tools：**必须验证操作符真的注册上了**再 break。

# addon_utils.enable 对不存在的模块名不抛异常，光看 try/except 会在老版本上

# （mmd_tools 是旧式 addon 而不是扩展）假装成功，后面导模型才炸 "could not be found"。

for k in ("bl_ext.blender_org.mmd_tools","mmd_tools"):

    try:

        addon_utils.enable(k, default_set=True, persistent=True)

    except Exception: pass

    if "import_model" in dir(bpy.ops.mmd_tools):

        print("AUDIT mmd_tools =", k)

        break

else:

    print("AUDIT ★mmd_tools 没启用成功（下面导模型的检查会失败）")

addon_utils.enable("MikuMikuToon", default_set=True, persistent=True)

m=sys.modules["MikuMikuToon"]

print("AUDIT_START version=%s" % (m.bl_info.get("version"),))

sc=bpy.context.scene

chk("bl_info 版本 >= 1.6.0", tuple(m.bl_info.get("version")) >= (1,6,0), str(m.bl_info.get("version")))

chk("场景属性 mmt_mode 存在", hasattr(sc,"mmt_mode"))

chk("面板在 MMT 标签", getattr(m.MIKUMIKUTOON_PT_panel,"bl_category",None)=="MMT", str(getattr(m.MIKUMIKUTOON_PT_panel,"bl_category",None)))

# --- 纯开源校验：无防改损毁、无本机ID盲水印、无远程强制锁版 ---------------
for forbidden_mod in ("mmt_integrity", "mmt_damage", "mmt_watermark", "mmt_update"):
    chk("纯开源无防改/盲水印/锁版模块 %s" % forbidden_mod, getattr(m, forbidden_mod, None) is None)
if True:
    chk("插件里没有强制署名那一套（纯开源已移除）",
        not any(hasattr(m,n) for n in
                ("DEFAULT_CREDIT","apply_watermark_style","integrity_warning",
                 "force_watermark","mount_watermark_handler","CREDIT_ALPHA",
                 "apply_credit_stamp","arm_credit_stamp")),
        str([n for n in ("DEFAULT_CREDIT","apply_watermark_style","integrity_warning",
                         "force_watermark","mount_watermark_handler","CREDIT_ALPHA",
                         "apply_credit_stamp","arm_credit_stamp")
             if hasattr(m,n)]))
    legacy=getattr(m,"LEGACY_CREDIT",None)
    chk("老版署名串留着（只用来擦掉旧场景里那一行）", bool(legacy), repr(legacy))
    chk("render_pre 挂着 before_render",
        any(getattr(h,"__name__","")=="before_render" for h in bpy.app.handlers.render_pre))
    try:
        sc.render.use_stamp=True; sc.render.use_stamp_note=True; sc.render.stamp_note_text=legacy
    except Exception:
        pass
    m.before_render(sc)
    chk("渲染前只擦旧署名、不再强烧",
        sc.render.use_stamp is False and sc.render.stamp_note_text=="",
        "use_stamp=%s note=%r" % (sc.render.use_stamp, sc.render.stamp_note_text))
    chk("面板上没有署名的可选项（三个属性已不注册）",
        not any(hasattr(bpy.types.Scene,n) for n in
                ("mmt_stamp_on","mmt_credit_text","mmt_credit_alpha")),
        str([n for n in ("mmt_stamp_on","mmt_credit_text","mmt_credit_alpha")
             if hasattr(bpy.types.Scene,n)]))

    # 面板绘制（正常态不该报警；这段也顺带证明 draw() 里的完整性查询不会崩）

    class _Rec(object):

        def __init__(self):

            object.__setattr__(self,"alert",False); object.__setattr__(self,"labels",[]); object.__setattr__(self,"ops",[])

            object.__setattr__(self,"order",[])      # 按绘制顺序记 ["标签", 文本] / ["按钮", id]

        def __setattr__(self,n,v):

            if n=="alert" and v: object.__setattr__(self,"alert",True)

            else: object.__setattr__(self,n,v)

        def box(self,**k): return self

        def row(self,**k): return self

        def column(self,**k): return self

        def label(self,**k):

            self.labels.append(k.get("text","")); self.order.append(("标签", k.get("text",""))); return None

        def prop(self,*a,**k):
            # 属性行的标题也可能是区块抬头（进阶设置就是这么画的），
            # 位置检查要靠它判区间 —— 不记的话 _i_settings 永远是 -1。
            if k.get("text"):
                self.labels.append(k["text"]); self.order.append(("标签", k["text"]))
            return None
        def operator(self,i,**k):

            self.ops.append(i); self.order.append(("按钮", i)); return type("Op",(),{})()

    # 进阶设置默认收起：不展开的话那块里的按钮根本不会被画出来，
    # 下面按 rec.order 判位置的检查会假红。录完还原。
    _advanced_before = bool(getattr(bpy.context.scene, "mmt_advanced_open", False))
    try:
        bpy.context.scene.mmt_advanced_open = True
    except Exception:
        pass
    rec=_Rec()

    try:

        m.MIKUMIKUTOON_PT_panel.draw(type("Panel",(),{"layout":rec})(), bpy.context)

        # 门槛随面板改动走：腮红那组已删（9->8），「介绍」整块也删了

        # （少了 3 个条款按钮 + 1 个自检按钮 -> 6）。

        chk("面板能画出来且正常态不报警", (not rec.alert) and len(rec.ops)>=6,

            "alert=%s ops=%d" % (rec.alert, len(rec.ops)))

    except Exception as error:

        chk("面板能画出来且正常态不报警", False, repr(error)[:80])

        try:
            bpy.context.scene.mmt_advanced_open = _advanced_before
        except Exception:
            pass


# --- 区块划分：作者要求删掉「介绍」整块，现在只剩「其它设置」 ---

def _pos(order, kind, value):

    for i, item in enumerate(order):

        if item[0] == kind and item[1] == value:

            return i

    return -1



_o = rec.order                      # 上面那次完整绘制留下的顺序表

_i_intro = _pos(_o, "标签", "介绍")

#: 进阶设置那一块的标题（插件面板 draw 里的英文原文）。改面板时这里跟着改。
_ADVANCED_LABEL = "5. Advanced (outline / eye shadow / sphere / detail normal)"
_i_settings = _pos(_o, "标签", _ADVANCED_LABEL)
_i_edge = _pos(_o, "按钮", "mikumikutoon.set_edge_width")

_i_eye = _pos(_o, "按钮", "mikumikutoon.set_eye_shadow")

_i_terms = _pos(_o, "按钮", "mikumikutoon.terms_zh")

chk("「介绍」区块已整块删除", _i_intro < 0, "介绍@%d" % _i_intro)

chk("「进阶设置」区块还在，且描边/目影都在里面",
    _i_settings >= 0 and _i_edge > _i_settings and _i_eye > _i_settings,

    "进阶设置@%d 描边@%d 目影@%d" % (_i_settings, _i_edge, _i_eye))
chk("使用条款按钮已删除（面板上不再有 terms）", _i_terms < 0, "条款@%d" % _i_terms)



# --- draw() 里不许写场景（2026-09-20 作者报错：面板少了几行 + 报错）--------

# 受限上下文（文件浏览器、预览渲染…）禁止写 ID，draw 里写就会抛

# `AttributeError: Writing to ID classes in this context is not allowed`，

# 而且**一抛之后的按钮全画不出来** —— 作者看到的是"面板上没有那个选项"。

# 两道检查：① 源码里 draw() 不许有写操作；② 拿一个"写就抛"的假场景真画一遍。

import inspect

_panel_source = inspect.getsource(m.MIKUMIKUTOON_PT_panel.draw)

_writes = [line.strip() for line in _panel_source.splitlines()

           if re.search(r"(scene|context\.scene)\s*\[.*\]\s*=", line)

           or re.search(r"context\.scene\.\w+\s*=\s", line)]

chk("draw() 里没有写场景的操作", not _writes, "；".join(_writes)[:70])



class _StrictScene(object):

    """写就抛（跟 Blender 受限上下文的报错一致）。"""

    def __init__(self, real):

        object.__setattr__(self, "_real", real)

    def __getitem__(self, key):

        return self._real[key]

    def __setitem__(self, key, value):

        raise AttributeError("Writing to ID classes in this context is not "

                             "allowed: Scene, Scene data-block, error setting "

                             "Scene.%s" % key)

    def __contains__(self, key):

        return key in self._real

    def get(self, key, *args):

        return self._real.get(key, *args)

    def __getattr__(self, name):

        return getattr(object.__getattribute__(self, "_real"), name)



_strict = type("Ctx", (), {})()

_strict.scene = _StrictScene(sc)

_strict.selected_objects = bpy.context.selected_objects

_strict.object = bpy.context.object

_strict.mode = bpy.context.mode

_rec2 = _Rec()

try:

    m.MIKUMIKUTOON_PT_panel.draw(type("Panel", (), {"layout": _rec2})(), _strict)

    chk("受限上下文（禁止写场景）下面板照样画全", len(_rec2.ops) >= 6,

        "ops=%d" % len(_rec2.ops))

except Exception as error:

    chk("受限上下文（禁止写场景）下面板照样画全", False, repr(error)[:80])



# --- 泛光：独立小区块 + 折叠的游戏预设（2026-09-20 作者要求）-----------------

# 结构：主面板里一个 box「泛光」= 添加/移除按钮 + 折叠头（开关 + 三角）+ 展开后的预设按钮。

# 不用子面板，是因为子面板只能画在面板末尾、塞不进这个 box（作者要求"合并到一个小区块"）。

g = getattr(m, "mmt_glow", None)

chk("泛光折叠开关是注册属性（默认折叠）",

    hasattr(bpy.types.Scene, "mmt_glow_presets_open")

    and bpy.types.Scene.bl_rna.properties["mmt_glow_presets_open"].default is False,

    getattr(bpy.types.Scene, "mmt_glow_presets_open", None) is not None)

_rec3 = _Rec()

def _draw_panel(rec):

    m.MIKUMIKUTOON_PT_panel.draw(type("Panel", (), {"layout": rec})(), _strict)



try:

    # ① 没有泛光 → 预设那一行不出现（作者要求：添加泛光后才出现）

    if g is not None:

        g.remove_glow(sc, keep_tree=True)

        # 「按模型收力」：强度超过"自动值 × GLOW_LOOK_FACTOR"时会被收到那个上限。

        # 2026-09-20 作者报「开泛光后角色变半透明 / 崩坏」：作者给的数值定在**有光照**的

        # 管线里，我们全自发光（整个角色都是发光源），照搬会把画面糊成白。

        try:

            ok, why = g.apply_look(sc, "Endfield Glow", tame=True)

            present, _api, node = g.glow_state(sc)

            used = float(node.inputs["Strength"].default_value) if node is not None else -1

            chk("套预设时按模型收力（强度 <= 自动值×%.1f）" % g.GLOW_LOOK_FACTOR,

                bool(ok) and used < 1.10, "实际强度 %.3f ｜ %s" % (used, why))

            ok, why = g.apply_look(sc, "Endfield Glow", tame=False)

            present, _api, node = g.glow_state(sc)

            used = float(node.inputs["Strength"].default_value) if node is not None else -1

            chk("关掉收力后就用作者原值", abs(used - 1.10) < 1e-4, "实际强度 %.3f" % used)

            g.remove_glow(sc, keep_tree=True)

        except Exception as error:

            chk("套预设时按模型收力（强度 <= 自动值×%.1f）"

                % getattr(g, "GLOW_LOOK_FACTOR", 2.0), False, repr(error)[:80])

    _rec3 = _Rec()

    sc.mmt_glow_presets_open = True            # 就算开关是开的，没泛光也不该画

    _draw_panel(_rec3)

    _n_no_glow = len([op for op in _rec3.ops if op == "mikumikutoon.glow_look"])

    chk("没有泛光时：预设按钮不出现（只有添加/移除）",

        _n_no_glow == 0 and "mikumikutoon.add_glow" in _rec3.ops,

        "glow_look=%d add_glow=%s" % (_n_no_glow, "mikumikutoon.add_glow" in _rec3.ops))

    # ② 添加泛光 → 展开后出现 3 个预设按钮

    if g is not None:

        g.insert_glow(sc)

    _rec3 = _Rec()

    sc.mmt_glow_presets_open = True

    _draw_panel(_rec3)

    _n_glow = len([op for op in _rec3.ops if op == "mikumikutoon.glow_look"])

    chk("有泛光时：展开后小区块里画出 3 个预设按钮",

        _n_glow == 3, "glow_look=%d 总按钮=%d" % (_n_glow, len(_rec3.ops)))

    chk("泛光按钮与预设按钮在同一个面板里（主面板能画全）",

        "mikumikutoon.add_glow" in _rec3.ops and "mikumikutoon.remove_glow" in _rec3.ops,

        "add=%s remove=%s" % ("mikumikutoon.add_glow" in _rec3.ops,

                              "mikumikutoon.remove_glow" in _rec3.ops))

    # ③ 点「移除泛光」→ 又隐藏，并且把"当前预设/展开状态"清掉

    bpy.ops.mikumikutoon.remove_glow()

    _rec3 = _Rec()

    _draw_panel(_rec3)

    chk("移除泛光后：预设又隐藏了，且旧状态被清掉",

        len([op for op in _rec3.ops if op == "mikumikutoon.glow_look"]) == 0

        and not sc.mmt_glow_presets_open and not sc.get("mmt_glow_look"),

        "glow_look=%d open=%s look=%r"

        % (len([op for op in _rec3.ops if op == "mikumikutoon.glow_look"]),

           sc.mmt_glow_presets_open, sc.get("mmt_glow_look")))

except Exception as error:

    chk("泛光预设的显隐随泛光存在与否", False, repr(error)[:80])

finally:

    sc.mmt_glow_presets_open = False           # 收回去，别影响后面的检查

# 作者给的数值，逐个对

_WANT = {"Endfield Glow": {"Strength": 1.10, "Threshold": 0.55, "Size": 9.0, "Aura": 0.24, "Gain": 1.0},

         "Genshin Glow": {"Strength": 0.08, "Threshold": 1.20, "Size": 9.0, "Aura": 0.24, "Gain": 1.0},

         "Zenless Glow": {"Strength": 0.10, "Threshold": 1.30, "Size": 9.0, "Aura": 0.24, "Gain": 1.0}}

if g is not None:

    for _name, _want in _WANT.items():

        # tame=False：这里校验的是**作者给的原值**；收力是另一条检查（见下）

        ok, why = g.apply_look(sc, _name, tame=False)   # 没有泛光会自己加一个

        present, _api, node = g.glow_state(sc)

        got = {k: (None if node is None or node.inputs.get(k) is None

                   else round(float(node.inputs[k].default_value), 4))

               for k in _want}

        bad = {k: (_want[k], got[k]) for k in _want

               if got[k] is None or abs(got[k] - _want[k]) > 1e-4}

        chk("泛光预设「%s」数值正确" % _name, bool(ok) and not bad,

            ("写入 %s" % got) if not bad else ("不一致 %s" % bad))

    g.remove_glow(sc, keep_tree=True)



# --- 「损毁画面」（校验不过时把画面弄坏）----------------------------------

dmg=getattr(m,"mmt_damage",None)

chk("损毁模块已随插件加载", dmg is not None)

if dmg is not None:

    def _dmg_factor():

        node=dmg.find_node(sc)

        if node is None: return None

        for s in node.inputs:

            if s.type=="VALUE": return round(float(s.default_value),3)

        return None

    chk("损毁：面板档位属性已删除（没有可选项）",

        not hasattr(sc,"mmt_damage_mode"),

        str([n for n in dir(sc) if "damage" in n]))

    chk("损毁：正常态不接损毁节点", dmg.find_node(sc) is None)

    chk("损毁：损毁强度表（被改/未验证 → 1，通过 → 0）",

        (dmg.factor_for("modified")==1.0 and dmg.factor_for("unverified")==1.0

         and dmg.factor_for("ok")==0.0),

        "modified=%s unverified=%s ok=%s" % (dmg.factor_for("modified"),

                                             dmg.factor_for("unverified"),

                                             dmg.factor_for("ok")))

    chk("损毁：模块里没有可选档位（ITEMS/MODE_OFF/effective_mode 都没了）",

        (not hasattr(dmg,"ITEMS") and not hasattr(dmg,"MODE_OFF")

         and not hasattr(dmg,"effective_mode") and getattr(dmg,"MODE",None)=="ALL"),

        "MODE=%s" % getattr(dmg,"MODE","?"))

    try:

        dmg.enforce(sc, {"state":"modified"})

        chk("损毁：被改 → 接上损毁节点且强度=1", _dmg_factor()==1.0, str(_dmg_factor()))

        dmg.enforce(sc, {"state":"ok"})

        chk("损毁：恢复正常 → 损毁节点被摘掉（接线还原）",

            dmg.find_node(sc) is None, str(_dmg_factor()))

        chk("损毁：摘得掉", dmg.remove(sc) is False)

    except Exception as error:

        chk("损毁：接进合成器", False, repr(error)[:80])

    # 说清楚：档位那套（DEFAULT_MODE 之类）1.7.0 已经整项删除，别再按老接口调



for op in ("one_click","apply_preset","add_glow","remove_glow","set_eye_shadow","edge_preview_create","edge_preview_clean","set_edge_width"):

    chk("操作符 %s 已注册" % op, hasattr(bpy.types,"MIKUMIKUTOON_OT_"+op))

chk("还原操作符已注销", not hasattr(bpy.types,"MIKUMIKUTOON_OT_restore"))



# --- 注册必须能重复调用、而且不许半途炸掉（作者报「装了但面板不显示，有概率」）---------

# 旧写法 `for cls in CLASSES: bpy.utils.register_class(cls)` 没有逐项兜底：某个类先抛

# （重复启用时必抛 "already registered as a subclass"），**排在它后面的面板就注册不上**。

# 这里是那条 bug 的回归检查：register() 跑两遍不许抛，且面板始终在。

chk("新增操作符 set_sphere_add 已注册", hasattr(bpy.types,"MIKUMIKUTOON_OT_set_sphere_add"))

chk("条款按钮类已彻底删除", not hasattr(bpy.types,"MIKUMIKUTOON_OT_terms_zh")

    and not hasattr(m, "TERMS") and not hasattr(m, "TERMS_CLASSES"))

try:

    m.register()                                   # 第二次（已启用状态下）

    _repeat_ok = True

    _repeat_err = ""

except Exception as error:

    _repeat_ok = False

    _repeat_err = repr(error)[:90]

chk("register() 可以重复调用（面板不会被连带掉）", _repeat_ok, _repeat_err)

chk("重复 register() 后面板仍在", hasattr(bpy.types,"MIKUMIKUTOON_PT_panel"))

chk("重复 register() 后场景属性仍在",

    hasattr(bpy.types.Scene,"mmt_mode") and hasattr(bpy.types.Scene,"mmt_sphere_add"))

try:

    m.unregister()

    _unreg_ok = True

    _unreg_err = ""

except Exception as error:

    _unreg_ok = False

    _unreg_err = repr(error)[:90]

chk("unregister() 不抛异常", _unreg_ok, _unreg_err)

chk("unregister() 后面板已摘干净", not hasattr(bpy.types,"MIKUMIKUTOON_PT_panel"))

chk("unregister() 后场景属性已摘干净", not hasattr(bpy.types.Scene,"mmt_mode"))

try:

    m.register()

    _rereg_ok = True

    _rereg_err = ""

except Exception as error:

    _rereg_ok = False

    _rereg_err = repr(error)[:90]

chk("注销后能重新 register()（不重启 Blender 换版本）", _rereg_ok, _rereg_err)

chk("重新 register() 后面板回来了", hasattr(bpy.types,"MIKUMIKUTOON_PT_panel"))

chk("面板 draw 有整体兜底（不会整块消失）",

    "panel draw error" in __import__("inspect").getsource(m.MIKUMIKUTOON_PT_panel.draw),
    "draw() 里有 try/except 兜底")



# --- 自检机制：面板没生成出来必须**强制打印**（作者要求）---------------------------

# 面板不见时 Blender 界面上什么都不说。插件要自己发现并打出来：

# 正常一行带过；缺任何一项就打整块诊断（缺什么 / 为什么 / 怎么办）。

chk("有自检函数 check_registration", callable(getattr(m, "check_registration", None)))

chk("有自检打印 report_registration", callable(getattr(m, "report_registration", None)))

chk("有手动触发操作符 mikumikutoon.selfcheck",

    hasattr(bpy.ops.mikumikutoon, "selfcheck"))

chk("有延迟自检 schedule_selfcheck", callable(getattr(m, "schedule_selfcheck", None)))

_missing0, _detail0 = m.check_registration()

chk("自检在正常态判定为「全部正常」", not _missing0, str(_missing0[:3]))

chk("自检明细含面板/操作符/属性/署名四项",

    all(_k in _detail0 for _k in ("panel class", "operator", "scene property", "render pre-handler")),

    str(sorted(_detail0)))



# 故意摘掉面板类 -> 自检必须报出来（不能静默）

try:

    _panel_cls = m.MIKUMIKUTOON_PT_panel

    bpy.utils.unregister_class(_panel_cls)

    _missing1, _ = m.check_registration()

    _caught1 = any("panel class" in _item for _item in _missing1)

    bpy.utils.register_class(_panel_cls)

    chk("摘掉面板类后自检报得出来（不静默）", _caught1, str(_missing1[:2]))

except Exception as error:

    try:

        bpy.utils.register_class(m.MIKUMIKUTOON_PT_panel)

    except Exception:

        pass

    chk("摘掉面板类后自检报得出来（不静默）", False, repr(error)[:80])



# 故意摘掉场景属性 -> 要指出是哪一条，而且打印本身不许抛

_saved_mode = bpy.types.Scene.mmt_mode

try:

    del bpy.types.Scene.mmt_mode

    _missing2, _ = m.check_registration()

    _caught2 = any("mmt_mode" in _item for _item in _missing2)

    m.report_registration()          # 这一句以前会 KeyError，现在必须安全

    chk("摘掉场景属性后自检报得出来且打印不抛", _caught2, str(_missing2[:2]))

except Exception as error:

    chk("摘掉场景属性后自检报得出来且打印不抛", False, repr(error)[:80])

finally:

    bpy.types.Scene.mmt_mode = _saved_mode

# 面板按钮删掉之后，自检仍然要从 Python 控制台能手动触发（bpy.ops.mikumikutoon.selfcheck）

chk("自检操作符还能手动调用（面板按钮已随「介绍」一起删掉）",

    hasattr(bpy.ops.mikumikutoon, "selfcheck"),

    str([_item for _item in _o if "selfcheck" in str(_item)]))



# --- 代码卫生（2026-09-21 重构立的规矩：重构完不许再长回来）-----------------------

# ① 功能代码里不许**静默**吞异常（except 后面直接 pass/continue 且没有说明）

# ② 不许跨模块摸别人的私有（mmt_xxx._yyy）—— 那是"模块边界烂了"的信号；

#    版本相关的兜底统一放 mmt_compat，业务代码只管调。

import os as _os, re as _re, glob as _glob

_src_dir = _os.path.dirname(_os.path.abspath(m.__file__))

_silent = []

_leaks = []

for _path in sorted(_glob.glob(_os.path.join(_src_dir, "*.py"))):

    _name = _os.path.basename(_path)

    with open(_path, "r", encoding="utf-8") as _fh:

        _text = _fh.read()

    if _name != "mmt_compat.py":          # 兼容底座天生要"试一下不行就换"

        for _match in _re.finditer(

                r"except Exception[^\n]*:\s*\n\s*(?:pass|continue)\s*(?:\r?\n)",

                _text):

            _silent.append("%s:%d" % (_name, _text[:_match.start()].count("\n") + 1))

    for _match in _re.finditer(r"\bmmt_[a-z_]+\._[a-z_]+", _text):

        _leaks.append("%s:%s" % (_name, _match.group()))

chk("功能代码里没有静默吞异常（有意的都写了说明）", not _silent,

    str(_silent[:6]) if _silent else "0 处")

chk("没有跨模块摸别人的私有（mmt_xxx._yyy）", not _leaks,

    str(sorted(set(_leaks))[:6]) if _leaks else "0 处")

chk("版本兼容代码集中在 mmt_compat（别的模块不出现合成器 API 判定）",

    all(not _re.search(r"compositing_node_group", _line.split("#")[0])

        for _p in _glob.glob(_os.path.join(_src_dir, "*.py"))

        if _os.path.basename(_p) != "mmt_compat.py"

        for _line in open(_p, encoding="utf-8").read().splitlines()

        if not _line.lstrip().startswith(('"""', "'", "*", "#"))

        and '"""' not in _line and "``" not in _line),

    "只有 mmt_compat.py 里出现（注释与文档串不算）")

chk("mmt_compat 已随插件加载", hasattr(m, "mmt_compat"))



bpy.ops.mmd_tools.import_model(filepath=r"C:\Users\zhouh\Desktop\新建文件夹\奥黛塔 原模型.pmx", scale=0.08, clean_model=True)

objs=[o for o in sc.objects if o.type=="MESH" and getattr(o,"mmd_type","NONE")=="NONE"]

bpy.ops.object.select_all(action='DESELECT')

for o in objs: o.select_set(True)

bpy.context.view_layer.objects.active=objs[0]

sc.mmt_mode="REPLACE_MODEL"

print("AUDIT one_click=%s" % (bpy.ops.mikumikutoon.one_click(),))

chk("一键卡渲后视图变换=Standard", sc.view_settings.view_transform=="Standard", sc.view_settings.view_transform)

stray=[]

for mat in bpy.data.materials:

    if mat.node_tree is None or mat.node_tree.nodes.get("mmt_shading") is None: continue

    for n in mat.node_tree.nodes:

        if not n.name.startswith("mmt_") and n.bl_idname!="ShaderNodeOutputMaterial":

            stray.append("%s/%s" % (mat.name,n.name))

chk("材质树无非卡渲节点", not stray, str(stray[:4]))

missing=[]

# 只查**被拆掉那条链**的节点名（mmt_toon_tex 是另一件事：MMD 渐变贴图那张图节点，留着）

_GONE_NODES = ("mmt_toon_geo", "mmt_toon_turn", "mmt_toon_centre", "mmt_toon_angle",

               "mmt_toon_split", "mmt_toon_v", "mmt_toon_uv", "mmt_toon_sample",

               "mmt_toon_grey", "mmt_toon_mask")

for mat in bpy.data.materials:

    if mat.node_tree is None or mat.node_tree.nodes.get("mmt_shading") is None: continue

    for n in mat.node_tree.nodes:

        if n.name in _GONE_NODES:

            missing.append("%s/%s" % (mat.name, n.name))

chk("渐变贴图查表链已经拆掉（2.3.0 起明暗分界由合成器「投影阴影」负责）",

    not missing, str(missing[:4]))

# 每个操作符各点一次，抓异常。两点说明（2026-09-20 修）：

# * 重复调用（第二次 add_glow / remove_glow）本来就该返回 CANCELLED —— 没东西可摘；

# * 「目影」要模型里真有名字带「目影」的材质才 FINISHED，奥黛塔没有，CANCELLED 是对的。

# 所以只对**首次**调用要求 FINISHED，其余只要求"不抛异常、结果别是空的"。

# 边缘预览同理：这段跑到时模型多半已经有边缘预览了（前面套预设那几步建的），
# 再点一次返回 CANCELLED 是幂等保护（"已经建过了"），不是坏掉。
SOFT_OPS={"set_eye_shadow","edge_preview_create"}
seen=set()

for op, kw in (("add_glow",{}),("add_glow",{}),("remove_glow",{}),("remove_glow",{}),

               ("set_eye_shadow",{}),("set_edge_width",{}),

               ("edge_preview_create",{}),("one_click",{})):

    try:

        r=getattr(bpy.ops.mikumikutoon,op)(**kw)

        first = op not in seen

        seen.add(op)

        if first and op not in SOFT_OPS:

            ok = "FINISHED" in r

        else:

            ok = ("FINISHED" in r) or ("CANCELLED" in r)

        chk("调用 %s -> %s" % (op, tuple(r)), ok)

    except Exception as e:

        chk("调用 %s" % op, False, repr(e)[:90])

# --- 自适应曝光（2026-09-20 作者选 B：严重削顶时按模型压「亮度」）-------------

import inspect as _inspect

chk("按模型自适应曝光的开关是注册属性（默认开）",

    hasattr(bpy.types.Scene, "mmt_auto_exposure")

    and bpy.types.Scene.bl_rna.properties["mmt_auto_exposure"].default is True,

    getattr(bpy.types.Scene, "mmt_auto_exposure", None) is not None)

chk("auto_exposure 随插件加载", hasattr(m.mmt_materials, "auto_exposure"))

# ⚠️ 必须在「视图变换 = 标准」之后量：AgX/Filmic 会把高光压下来，在它下面量永远是

# "爆白 0%"（踩过：黑天鹅 29% 削顶被量成 0%，自适应曝光等于没生效）。

_one_click_src = _inspect.getsource(m.MIKUMIKUTOON_OT_one_click.execute)

_i_view = _one_click_src.find('view_transform = "Standard"')

_i_auto = _one_click_src.find("auto_exposure(scene)")

chk("自适应曝光在「视图变换 -> 标准」之后才量",

    0 <= _i_view < _i_auto, "view@%d auto@%d" % (_i_view, _i_auto))

try:

    # 以前没相机就跳过；现在 measure_blown 会**自己建一个临时全身取景相机**（取景无关），

    # 所以没相机也应该能量、能给出结论（报"不用动"也算）。

    _value, _why = m.mmt_materials.auto_exposure(sc, rounds=1)

    chk("没有场景相机也能量曝光（临时全身取景相机）",

        _value is not None and ("clipped" in str(_why) or "brightness" in str(_why)),
        "亮度=%s ｜ %s" % (_value, _why))

    chk("量完不留临时相机（场景相机没被改坏）",

        getattr(sc, "camera", None) is None

        or getattr(sc.camera, "name", "") != "mmt_exposure_cam",

        getattr(getattr(sc, "camera", None), "name", None))

except Exception as _error:

    chk("没有场景相机也能量曝光（临时全身取景相机）", False, repr(_error)[:80])



edges=sum(1 for o in bpy.data.objects for mm in o.modifiers if "edge" in mm.name.lower())

print("AUDIT 描边修改器=%d 描边材质=%d" % (edges, len([x for x in bpy.data.materials if x.name.startswith("mmd_edge")])))

# 腮红功能已按要求移除（作者：去除腮红功能），相关断言一并删除。



# --- ⑨ 贴图文件不在磁盘上时，不许把模型搞成白模（2026-09-25 用户报的）-----------

# 「点卡渲后角色直接发白变成白模」：贴图打包进 .blend、或者模型目录被挪走/改名之后，

# pmx 里的相对路径在磁盘上已经找不到，但图片数据还在（原生渲染完全正常）。

# 旧代码这时候直接放弃 → 底色掉回材质底色，而 MMD 材质几乎都是纯白 → 整个模型变白。

def _upstream_image(socket, _seen=None):

    """顺着输入往上找第一张真接上的贴图。



    底色不是直接连贴图的：中间还夹着「底色 × 材质底色」的 MIX 节点，加算球面还会

    再串一层，所以只能顺着连线往上走，不能只看 socket.links[0]。

    """

    if socket is None:

        return None

    _seen = set() if _seen is None else _seen

    for _link in socket.links:

        _node = _link.from_node

        if _node.as_pointer() in _seen:

            continue

        _seen.add(_node.as_pointer())

        if _node.type == "TEX_IMAGE" and _node.image is not None:

            return _node.image

        for _item in _node.inputs:

            _found = _upstream_image(_item, _seen)

            if _found is not None:

                return _found

    return None



_probe = []

_no_rel_path = 0

_carded = 0

for _mat in bpy.data.materials:

    if getattr(_mat, "mmd_material", None) is None or _mat.node_tree is None:

        continue

    if _mat.node_tree.nodes.get("mmt_shading") is None:

        continue

    _carded += 1

    if not getattr(_mat.mmd_material, "texture_rel_path", ""):

        _no_rel_path += 1

    _base = _mat.node_tree.nodes.get("mmt_base_tex")

    if _base is not None and _base.image is not None:

        _probe.append((_mat, _base.image))



# 老版 mmd_tools（3.x / 4.1）材质上根本没有 texture_rel_path 字段：

# 那种环境走的是"直接复用 mmd_tools 建的那张贴图"，没有文件名可以重新认，

# 下面的失效-重认场景**结构上不成立**，不能拿它判失败。改成断言"底色确实接上了"。

if _carded and _no_rel_path == _carded:

    chk("老版 mmd_tools（无 texture_rel_path）：底色仍接得上",

        bool(_probe), "%d 个材质里 %d 个接上了底色贴图" % (_carded, len(_probe)))

    _probe = []



# 把**所有**贴图的磁盘路径都指到不存在的地方，文件名保持不变 ——

# 这就是"贴图打包进 blend / 模型目录被挪走"之后的样子：文件找不到，数据还在。

# 只弄坏底色那一张是复现不出来的：别的贴图节点还在，resolve() 靠它们的目录

# 又能把真文件捞回来。

_gone_dir = "//_textures_are_gone_/"

for _image in bpy.data.images:

    if _image.source != "FILE":

        continue

    _image.filepath = _gone_dir + os.path.basename(_image.filepath or _image.name)



_white_names = []

for _mat, _image in _probe:

    _tree = _mat.node_tree

    _stale = _tree.nodes.get("mmt_base_tex")

    if _stale is not None:

        _tree.nodes.remove(_stale)              # 逼 apply_preset 重新找一次

    m.mmt_materials.apply_preset(_mat, 0)

    if _upstream_image(_tree.nodes.get("mmt_shading").inputs.get("Base Color")) is None:

        _white_names.append(_mat.name)

if _probe:

    chk("贴图文件不在磁盘上时底色仍接得上（不会变白模）",

        not _white_names,

        "试了 %d 个材质 ｜ 白模 %d 个 %s"

        % (len(_probe), len(_white_names), str(_white_names[:4])))



# --- ⑩ 两个开关：投影阴影系统 / 细节法线系统（2026-10-03 作者要求换掉明暗分界）--

# 2.3.0 起材质侧那套「阴影（明暗分界）」整条拆掉了：暗部分界改由合成器里的

# 「投影阴影」节点组做（与眼透同一套屏幕空间做法）。细节法线仍是自己的开关。

_props = ("mmt_detail_normal", "mmt_detail_strength",

          "mmt_projected_strength", "mmt_projected_distance",

          "mmt_projected_shade")

chk("细节法线与投影阴影的旋钮都是注册的场景属性",

    all(hasattr(sc, n) for n in _props),

    "、".join("%s=%s" % (n, hasattr(sc, n)) for n in _props))

chk("细节法线默认关（默认档与改前逐字节一致的前提）",

    getattr(bpy.context.scene, "mmt_detail_normal", None) is False,

    "细节 %s" % getattr(bpy.context.scene, "mmt_detail_normal", None))

chk("投影阴影没有「总开关」属性（开没开着看合成器里那颗节点在不在）",

    not hasattr(sc, "mmt_shadow_on")

    and not hasattr(sc, "mmt_projected_shadow"))

chk("两个「应用」操作符都注册上了",

    hasattr(bpy.ops.mikumikutoon, "projected_shadow")

    and hasattr(bpy.ops.mikumikutoon, "projected_shadow_off")

    and hasattr(bpy.ops.mikumikutoon, "set_detail"))

chk("面板上画出了这两块的按钮，且分属「卡渲」与「进阶设置」",
    _pos(rec.order, "按钮", "mikumikutoon.projected_shadow") >= 0

    and _pos(rec.order, "按钮", "mikumikutoon.set_detail") >= 0

    and _pos(rec.order, "按钮", "mikumikutoon.projected_shadow") < _i_settings

    and _pos(rec.order, "按钮", "mikumikutoon.set_detail") > _i_settings,

    "投影阴影@%d ｜ 细节@%d ｜ 进阶设置@%d"
    % (_pos(rec.order, "按钮", "mikumikutoon.projected_shadow"),

       _pos(rec.order, "按钮", "mikumikutoon.set_detail"), _i_settings))



# 材质侧那套必须**拆干净**：插座、两档值、算子、环境色染暗部、渐变查表、光源同步

GONE = ("反差", "暗部色", "暗部深浅", "受光方向", "分界宽度", "分界暖边",

        "暖边色", "渐变遮罩", "渐变强度", "光照方向", "跟随光源")

_group0 = m.mmt_shading.shading_group()

_left = sorted(set(GONE) & {item.name

                            for item in m.mmt_compat.group_sockets(_group0, "INPUT")})

chk("卡渲组里明暗分界那些插座已拆净", not _left, str(_left))

_dead = [name for name, holder in (("shadow_values", m.mmt_shading),

                                   ("SHADOW_OFF", m.mmt_shading),

                                   ("SHADOW_ON", m.mmt_shading),

                                   ("set_shadow", m.mmt_materials),

                                   ("_toon_mask_chain", m.mmt_materials),

                                   ("_ambient_dark_tint", m.mmt_materials),

                                   ("mmt_light", m))

        if hasattr(holder, name)]

chk("明暗分界那套代码已删（shadow_values / set_shadow / 查表链 / mmt_light）",

    not _dead, str(_dead))

_src = inspect.getsource(m.mmt_shading.stale_group)

chk("新旧组判据是对称差（多出来的插座也算旧，否则老场景会留着一棵死的明暗分界树）",

    "^" in _src and m.mmt_shading.stale_group(_group0) is False,

    "对称差=%s ｜ 当前组 stale=%s" % ("^" in _src, m.mmt_shading.stale_group(_group0)))



# 投影阴影模块：组搭得出来、插座齐全、旧组认得出、默认没挂在合成器上

_shadow = getattr(m, "mmt_shadow", None)

chk("投影阴影模块已随插件加载", _shadow is not None)

if _shadow is not None:

    _g = _shadow.build_group()

    _sok = {item.name for item in m.mmt_compat.group_sockets(_g, "INPUT")}

    _want = {_shadow.SOCKET_X, _shadow.SOCKET_Y, _shadow.SOCKET_STRENGTH,

             _shadow.SOCKET_DISTANCE, _shadow.SOCKET_SHADE,

             _shadow.SOCKET_MASK, _shadow.SOCKET_TRANSP}

    chk("投影阴影组有那几个旋钮插座", _want <= _sok, "缺 %s" % sorted(_want - _sok))

    chk("投影阴影组里没有 2.3.1 那套深度容差（算式已换成与眼透一模一样的）",

        "深度容差" not in _sok,

        "插座 %s" % sorted(_sok))

    chk("投影阴影用的是与眼透同一套算式（透明通道取 Alpha → 置换 → 相减）",

        _shadow.SOCKET_TRANSP in _sok

        and any(item.bl_idname == "CompositorNodeSeparateColor" for item in _g.nodes)

        and sum(1 for item in _g.nodes

                if item.bl_idname == "CompositorNodeDisplace") == 1,

        "Transp=%s ｜ 分离颜色=%d ｜ 置换=%d"

        % (_shadow.SOCKET_TRANSP in _sok,

           sum(1 for item in _g.nodes

               if item.bl_idname == "CompositorNodeSeparateColor"),

           sum(1 for item in _g.nodes

               if item.bl_idname == "CompositorNodeDisplace")))

    chk("新搭的投影阴影组不是旧算式", _shadow.stale_reason(_g) is None,

        str(_shadow.stale_reason(_g)))

    _pair = m.mmt_compat.scene_tree(sc)

    _ctree = _pair[0] if _pair else None

    chk("投影阴影默认不挂在合成器上（默认出图逐字节不变的前提）",

        _ctree is None or not _shadow.shadow_holders(_ctree),

        "树=%s" % getattr(_ctree, "name", None))

    # 接一次再摘掉：接上时 Image/Depth 都要有线，摘掉后节点不许剩、深度通道要复原

    _layer = bpy.context.view_layer

    _z_before = _layer.use_pass_z

    _wired = _restored = False

    try:

        _shadow.connect(bpy.context, _shadow.shadow_group())

        _pair2 = m.mmt_compat.scene_tree(sc)

        _ctree2 = _pair2[0] if _pair2 else None

        _holders = _shadow.shadow_holders(_ctree2) if _ctree2 is not None else []



        def _from_layers(name):

            socket = _shadow._socket(_holders[0], name) if _holders else None

            if socket is None or not socket.links:

                return False

            return socket.links[0].from_node.bl_idname == "CompositorNodeRLayers"



        _wired = bool(_holders) and all(_from_layers(name) for name in ("Image", "Depth"))

        # 不受影遮罩（脸 + 头发不落影子）是"建得出来就必须接上"：场景里认不出脸 / 头发

        # 材质时建不出来，那种情况遮罩插座留着默认黑、算式原样通过，不算错

        _has_mask_aov = any(item.name == _shadow.AOV_MASK for item in _layer.aovs)

        _mask_ok = _from_layers(_shadow.SOCKET_MASK) if _has_mask_aov else True

    except Exception as error:

        chk("点一下「投影阴影」就接进合成器（Image/Depth 都接上）", False, repr(error)[:70])

    else:

        chk("点一下「投影阴影」就接进合成器（Image/Depth 都接上）", _wired,

            "节点 %d 个" % len(_holders))

        chk("有不受影遮罩 AOV 时它接进了投影阴影节点（脸和头发不落影子的前提）",

            _mask_ok, "AOV=%s ｜ 接上=%s"

            % (_has_mask_aov, _from_layers(_shadow.SOCKET_MASK)))

    finally:

        try:

            _shadow.disconnect(bpy.context)

        except Exception as error:

            print("  投影阴影关掉时抛了：%r" % error)

    _pair3 = m.mmt_compat.scene_tree(sc)

    _ctree3 = _pair3[0] if _pair3 else None

    _restored = (not _shadow.shadow_holders(_ctree3)) if _ctree3 is not None else True

    chk("关掉之后节点摘净、深度通道复原",

        _restored and _layer.use_pass_z == _z_before,

        "剩 %d 个节点 ｜ use_pass_z %s→%s"

        % (len(_shadow.shadow_holders(_ctree3)) if _ctree3 is not None else 0,

           _z_before, _layer.use_pass_z))



# 着色组必须有细节法线那几个插座（少了材质树上就接不进去）

_group = m.mmt_shading.shading_group()

_sockets = {item.name: item for item in m.mmt_compat.group_sockets(_group, "INPUT")}

_wanted = {"Detail Normal", "Detail Strength", "Detail Sharpness", "Detail Color"}

chk("卡渲组有细节法线那几个插座", _wanted <= set(_sockets),

    "缺 %s" % sorted(_wanted - set(_sockets)))

chk("细节强度默认 0（那一层严格加 0，默认出图不动）",

    abs(float(_sockets["Detail Strength"].default_value)) < 1e-9

    if "Detail Strength" in _sockets else False,

    str(_sockets.get("Detail Strength").default_value if "Detail Strength" in _sockets else None))

chk("旧的 BVToon 时代组不会被当成当前组用（旧接口的组必须让位）",

    not m.mmt_shading.stale_group(_group), "stale=%s" % m.mmt_shading.stale_group(_group))



# 平涂贴图 -> 平法线：增益必须是**绝对**的，不能按画面自归一化（否则噪声被放大成浮雕）

_probe_image = bpy.data.images.new("mmt_audit_flat", 64, 64, alpha=True)

_probe_image.pixels.foreach_set([0.5, 0.5, 0.5, 1.0] * (64 * 64))

_array, _how = m.mmt_detail.normal_array(_probe_image)

_flat_ok = bool(_array is not None and _array.shape[2] == 4

                and abs(float(_array[:, :, 0].mean()) - 0.5) < 0.01

                and abs(float(_array[:, :, 1].mean()) - 0.5) < 0.01

                and abs(float(_array[:, :, 2].mean()) - 1.0) < 0.01)

bpy.data.images.remove(_probe_image)

chk("平涂贴图算出来是平法线，而且是 RGBA（存图时不会崩）", _flat_ok, _how)





class _FakeMat(object):

    """只带名字的假材质：分类判据必须只看名字（球面模式会把皮肤/眼睛也拖进来）。"""

    def __init__(self, name):

        self.name = name

        self.use_nodes = False

        self.node_tree = None





chk("细节法线分类：头发/金属按名字命中，皮肤/眼睛不命中",

    m.mmt_detail.classify(_FakeMat("前髪"))[0] == "hair"

    and m.mmt_detail.classify(_FakeMat("金属2"))[0] == "metal"

    and m.mmt_detail.classify(_FakeMat("宝石"))[0] == "metal"

    and m.mmt_detail.classify(_FakeMat("肌1_s"))[0] is None

    and m.mmt_detail.classify(_FakeMat("白目"))[0] is None,

    "前髪=%s 金属2=%s 肌1_s=%s"

    % (m.mmt_detail.classify(_FakeMat("前髪"))[0],

       m.mmt_detail.classify(_FakeMat("金属2"))[0],

       m.mmt_detail.classify(_FakeMat("肌1_s"))[0]))



# 在真模型上接一遍再摘干净：接得上、摘得掉、不留现算的图

_carded = [mat for mat in bpy.data.materials

           if mat.node_tree is not None and mat.node_tree.nodes.get("mmt_shading") is not None]

if _carded:

    _done, _ = m.mmt_detail.apply_all(_carded, 1.0, enabled=True)

    _live = sum(1 for mat in _carded if m.mmt_detail.wired(mat))

    _stripped = sum(m.mmt_detail.remove(mat) for mat in _carded)

    _again = sum(m.mmt_detail.remove(mat) for mat in _carded)      # 连做两次不许抛

    _left = sum(1 for mat in _carded if m.mmt_detail.wired(mat))

    m.mmt_detail.apply_all(_carded, 1.0, enabled=False)

    _images = [image for image in bpy.data.images

               if image.name.startswith(m.mmt_detail.DETAIL_IMAGE)]

    chk("细节法线在真材质上接得上、摘得掉、连做两次不抛、不留图",

        _live == _done and _left == 0 and _again == 0 and not _images,

        "接线 %d ｜ 摘掉 %d 个节点 ｜ 摘完还连着 %d ｜ 残留图 %d"

        % (_live, _stripped, _left, len(_images)))

else:

    chk("细节法线在真材质上接得上、摘得掉", False, "没有卡渲过的材质（上面的卡渲检查先失败了）")

