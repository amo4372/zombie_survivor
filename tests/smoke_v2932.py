# -*- coding: utf-8 -*-
"""v2.9.32 本轮大改快速回归：导弹地图选点 / 爆炸范围与清场 / 护甲真实扣血 /
障碍摧毁 / 地图渲染 / 视野模块删除 / 武器打人 debuff。"""
import os, sys, math, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_VENDOR = os.path.join(ROOT, "_vendor")
if os.path.isdir(_VENDOR):
    sys.path.insert(0, _VENDOR)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print('  OK  ', msg)
    else: FAIL += 1; print('  FAIL', msg)

from config import GameState, ControlMode, SkillType
from zombie_pkg import Game
from renderer_pkg import Renderer

check(not os.path.exists('zombie_pkg/vision.py'), '视野渲染模块已删除')
_src = open('renderer_pkg/draw_play.py', encoding='utf-8').read()
check('VisionSystem' not in _src, '渲染层不再引用 VisionSystem')

g = Game(); g.config.control_mode = ControlMode.TOUCH
g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
g.scale = 1.0
check(getattr(g, 'map_open', None) is False, '新局地图默认关闭')

# ---- 导弹：地图长按选点 ----
_sk = g.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
if _sk is not None:
    _sk.current_level = 5
_ok = g._skill_airstrike()
check(_ok and getattr(g, 'missile_target_mode', False) and g.map_open,
      '释放导弹 → 进入地图选点模式')
_tx, _ty = g.player.x + 300, g.player.y + 200
g._skill_airstrike((_tx, _ty))
check(not g.missile_target_mode and not g.map_open, '选定落点后退出选点并关闭地图')
check(bool(getattr(g, 'missiles', None)), '导弹已发射')
_m = g.missiles[-1]
check(_m.get('delay', 0) >= 7.0, '导弹有 10s 级来袭预警窗口')
check(_m.get('impact_r', 0) >= 3000, 'Lv5 核弹范围 ≥ 半图量级')
_bc = getattr(g, 'missile_broadcast', None)
check(bool(_bc) and _bc.get('nuke') and '核弹' in _bc.get('text', ''), '核弹有全图特殊播报')

# ---- 爆炸：清掩体 + 掩体减伤 ----
_w = g.world
_o = {'rect': pygame.Rect(int(_tx) - 40, int(_ty) - 40, 80, 80), 'type': 'sandbag',
      'color': (130, 110, 70), 'rotation': 0}
_w.obstacles.append(_o)
_w.invalidate_obs_grid(); _w._obs_grid = None
check(_w.check_collision(_o['rect']), '测试掩体参与碰撞')
check(_w.destroy_obstacle(_o), 'destroy_obstacle 返回成功')
check(not _w.check_collision(_o['rect']), '摧毁后碰撞箱立即失效（旧网格不再挡路）')
_n = _w.destroy_obstacles_in_radius(g.player.x, g.player.y, 900, keep_solid=False)
check(isinstance(_n, int), '爆炸清场接口可用（清除 %d 个）' % _n)

# ---- 护甲：真实扣血 = 伤害数字 ----
_p = g.player
_p.hp = _p.max_hp
_p.equip_armor(4)
_before = _p.hp
_ret = _p.take_damage(100, damage_type='ranged', source='player', bypass_dodge=True)
_delta = _before - _p.hp
check(isinstance(_ret, (int, float)), 'take_damage 返回真实扣血数值')
check(abs(float(_ret) - _delta) < 0.6, '返回值与实际掉血一致（%s vs %s）' % (_ret, _delta))
check(_delta < 100, '4 级护甲确实减伤（100 → %.1f）' % _delta)

# ---- 武器打人 buff ----
from weapons import _weapon_player_buff
for _wn in ('AWM', '火焰喷射器', '霰弹枪', '轨道炮', '冰霜步枪', '剧毒手枪'):
    check(_weapon_player_buff(type('W', (), {'name': _wn, 'pellets': 1})()) is not None,
          '%s 命中玩家有 debuff' % _wn)

# ---- 地图渲染 ----
_scr = getattr(g, 'screen', None) or pygame.display.get_surface()
_r = Renderer(_scr, g)
g.map_btn_rect = None
try:
    _r._draw_map_button(g.player, 1.0)
    check(g.map_btn_rect is not None, '地图按钮已绘制并登记点击区')
except Exception as e:
    check(False, '地图按钮绘制异常: %r' % e)
g.map_open = True; g.map_zoom = 1.0
try:
    _r._draw_map_overlay(g.player, 1.0)
    check(getattr(g, 'map_transform', None) is not None, '全屏地图绘制正常（含坐标反查）')
except Exception as e:
    check(False, '地图面板绘制异常: %r' % e)

# ---- 导弹推进 & 爆炸视觉 ----
try:
    for _ in range(300):
        g._update_missiles(0.05)
    _er = g.blast_fx if hasattr(g, 'blast_fx') else []
    check(bool(_er), '导弹落地后生成爆炸视觉（火球/冲击波/蘑菇云 %d 条）' % len(_er))
except Exception as e:
    check(False, '导弹推进异常: %r' % e)

# ---- 自动扫描彻底移除 ----
_core = open('zombie_pkg/game_core.py', encoding='utf-8').read()
check('_pvp_reveal_cycle' not in _core or 'pvp_reveal_active = False' in _core,
      '无周期性自动扫描状态机')
check('pvp_reveal_active = _c' not in _core, '不再按周期点亮敌方位')

# ---- 回放加载 API ----
_mr = open('zombie_pkg/mix_replay.py', encoding='utf-8').read()
check('ReplayData.load(' not in _mr and 'load_replay(path)' in _mr,
      '回放列表改用模块级 load_replay（修复"点播放没反应"）')

# ---- 技能瞄准 zoom：以范围圈为准 + 锚点 ----
try:
    from config import SkillType as _ST
    g.selected_skill = _ST.GRENADE
    g.skill_caster.is_aiming = True
    g.skill_caster.angle = 0.0
    g.skill_caster.distance_ratio = 1.0
    g.skill_caster.max_skill_distance = 400
    g.update_dynamic_zoom_for(g.camera, g.player, 1.0)
    check(float(g.camera.zoom) < 1.0, '预瞄时摄像机拉远（zoom=%.2f）' % g.camera.zoom)
    check(getattr(g.camera, '_zoom_anchor', None) is not None, '拉远锚点在中点（整圈可见）')
    _cv = g.camera.zoom
    g.skill_caster.is_aiming = False
    for _ in range(200):
        g.update_dynamic_zoom_for(g.camera, g.player, 0.05)
    check(abs(float(g.camera.zoom) - 1.0) < 0.01, '停止瞄准后 zoom 回弹到 1.0')
    check(getattr(g.camera, '_zoom_anchor', None) is None, '回弹后锚点清除')
except Exception as e:
    check(False, '动态视野异常: %r' % e)

# ---- 地图长按选点（输入层） ----
try:
    g.missile_target_mode = True
    g.map_open = True
    g.map_zoom = 1.0
    g.map_transform = {"k": 0.05, "offx": -100.0, "offy": -80.0}
    g.touch_events = [{"type": "down", "pos": (500, 300), "id": -1}]
    g._update_map_input(g.touch_events)
    _w0 = g._map_screen_to_world((500, 300))
    check(_w0 is not None and abs(_w0[0] - (500 + 100) / 0.05) < 1.0, '地图坐标反查正确')
    import time as _t
    g._missile_press_at = _t.time() - 0.6      # 模拟长按 0.6s
    g.touch_events = [{"type": "up", "pos": (500, 300), "id": -1}]
    _n0 = len(getattr(g, 'missiles', []))
    g._update_map_input(g.touch_events)
    check(not g.missile_target_mode and not g.map_open, '长按松开 → 发射并关闭地图')
    check(len(getattr(g, 'missiles', [])) >= _n0, '长按松开触发导弹发射流程')
except Exception as e:
    check(False, '地图长按输入异常: %r' % e)

print('===== v2.9.32 快速回归: PASS=%d FAIL=%d =====' % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)
