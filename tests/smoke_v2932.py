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
check(not hasattr(g, 'map_open'), 'v2.9.33：小地图字段已移除')

# ---- 导弹：拖拽落点（v2.9.33 不再开地图） ----
_sk = g.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
if _sk is not None:
    _sk.current_level = 5
_tx, _ty = g.player.x + 300, g.player.y + 200
_ok = g._skill_airstrike((_tx, _ty))
check(_ok, '带落点参数直接发射导弹')
check(not hasattr(g, 'map_open'), '导弹不再打开地图')
check(bool(getattr(g, 'missiles', None)), '导弹已发射')
_m = g.missiles[-1]
check(_m.get('delay', 0) >= 7.0, '导弹有 10s 级来袭预警窗口')
check(_m.get('impact_r', 0) >= 3000, 'Lv5 核弹范围 ≥ 半图量级')
_bc = getattr(g, 'missile_broadcast', None)
check(bool(_bc) and _bc.get('nuke'), '核弹有全图特殊播报')

# ---- 爆炸：清掩体 + 掩体减伤 ----
_w = g.world
_o = {'rect': pygame.Rect(int(_tx) - 40, int(_ty) - 40, 80, 80), 'type': 'sandbag',
      'color': (130, 110, 70), 'rotation': 0}
# 先清掉落点处原有的地图掩体，避免"摧毁后仍被别的障碍挡住"的误判
_w.destroy_obstacles_in_radius(_o['rect'].centerx, _o['rect'].centery, 220, keep_solid=False)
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

# ---- v2.9.33：小地图已整体移除 ----
_scr = getattr(g, 'screen', None) or pygame.display.get_surface()
_r = Renderer(_scr, g)
check(not hasattr(_r, '_draw_map_button') and not hasattr(_r, '_draw_map_overlay'),
      '小地图按钮/面板绘制函数已删除')

# ---- 导弹推进 & 爆炸视觉 ----
try:
    _fx_seen = 0
    for _ in range(800):
        g._update_missiles(0.05)
        _er = g.blast_fx if hasattr(g, 'blast_fx') else []
        _fx_seen = max(_fx_seen, len(_er))
    check(_fx_seen > 0, '导弹落地后生成爆炸视觉（火球/冲击波/蘑菇云 %d 条）' % _fx_seen)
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

# ---- 导弹拖拽（输入层，v2.9.33 不再有地图选点） ----
try:
    check(not hasattr(g, '_update_map_input'), '小地图输入处理已删除')
    check(hasattr(g, 'screen_to_world'), '拖拽瞄准使用统一 screen_to_world 变换')
except Exception as e:
    check(False, '导弹拖拽输入检查异常: %r' % e)

print('===== v2.9.32 快速回归: PASS=%d FAIL=%d =====' % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)
