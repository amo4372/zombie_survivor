# -*- coding: utf-8 -*-
"""v2.9.33 回归：摄像机统一变换 / 小地图移除 / 导弹拖拽 / 范围圈随等级 /
多人护甲 HUD / 开发者被动技能 / 单人扫描权重 / 僵尸穿掩体 / 冰罐减速 /
伪神+使徒 Boss 体系。"""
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

from config import GameState, ControlMode, SkillType, EnemyType
from zombie_pkg import Game
from renderer_pkg import Renderer

g = Game(); g.config.control_mode = ControlMode.TOUCH
g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
g.scale = 1.0
_scr = pygame.display.get_surface()
r = Renderer(_scr, g)

# ---- 1. 摄像机：world_to_screen 与视口中心互逆 ----
from renderer_pkg.view_transform import world_to_screen, screen_to_world, camera_view
_gc = g.camera_for(g.player)
_cx, _cy, _sc = camera_view(_gc, g.player, g.scale)
_px, _py = world_to_screen(g.player.x, g.player.y, _cx, _cy, _sc, 0, 0)
_ox, _oy, _vw, _vh = g.viewport_rect_for(g.player)
check(abs(_px - _vw / 2) < 40 and abs(_py - _vh / 2) < 40,
      '玩家世界坐标 → 屏幕 ≈ 视口中心（摄像机不再偏移）')
_bx, _by = screen_to_world(_vw / 2, _vh / 2, _cx, _cy, _sc, 0, 0)
check(abs(_bx - g.player.x) < 40 and abs(_by - g.player.y) < 40, '屏幕中心 → 世界坐标互逆')
_gc.zoom = 0.6
_cx2, _cy2, _sc2 = camera_view(_gc, g.player, 1.0)
check(_sc2 < 1.0 and abs(_sc2 - 0.6) < 0.05, 'zoom 拉远后 scale 同步')
_gc.zoom = 1.0

# ---- 2. 小地图运行期移除 ----
_src = open('renderer_pkg/draw_play.py', encoding='utf-8').read()
check('def _draw_map_overlay' not in _src and 'def _draw_map_button' not in _src,
      '小地图绘制代码已彻底删除')
check(getattr(g, 'map_open', 'missing') in (False, None, 'missing'), '新局无 map_open 状态')

# ---- 3. 导弹：拖拽瞄准（不再开地图） ----
_sk = g.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
if _sk is not None:
    _sk.current_level = 3
_src2 = open('zombie_pkg/mix_skills.py', encoding='utf-8').read()
check('self.map_open = True' not in _src2, '导弹不再打开地图')
_ok = g._skill_airstrike((g.player.x + 200, g.player.y))
check(_ok and getattr(g, 'missiles', None), '带落点参数 → 直接发射')
_m = g.missiles[-1]
from zombie_pkg.mix_skills import missile_impact_radius
check(_m['impact_r'] >= missile_impact_radius(3) * 0.9, '导弹范围随等级走')
check(_m.get('delay', 0) >= 10.0, '导弹前摇 ≥10s')
from config import SKILL_COOLDOWNS
check(SKILL_COOLDOWNS[SkillType.AIRSTRIKE] >= 30, '导弹 CD 拉长到 30s+')

# ---- 4. 技能范围圈随真实等级 ----
_sk_lv3 = g.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
_sk_lv3.current_level = 1
_r1 = g.skill_effect_radius(SkillType.AIRSTRIKE, g.player)
_sk_lv3.current_level = 3
_r3 = g.skill_effect_radius(SkillType.AIRSTRIKE, g.player)
_sk_lv3.current_level = 5
_r5 = g.skill_effect_radius(SkillType.AIRSTRIKE, g.player)
_sk_lv3.current_level = 3
check(_r3 > _r1 > 0 and _r5 > _r3, '导弹范围圈随等级增大')
_gr = g.player.skill_tree.get_skill(SkillType.GRENADE)
_g1 = g.skill_effect_radius(SkillType.GRENADE, g.player)
if _gr is not None:
    _gr.current_level = 3
_g3 = g.skill_effect_radius(SkillType.GRENADE, g.player)
if _gr is not None:
    _gr.current_level = 1
check(_g3 >= _g1 > 0, '手雷范围圈随等级增大')
_ui = open('ui_pkg/skills_ui.py', encoding='utf-8').read()
check('aim_radius' in _ui and 'direct_target' in _ui, '预瞄绘制使用真实半径+拖拽落点')

# ---- 5. 多人 HUD 护甲 ----
_dp = open('renderer_pkg/draw_play.py', encoding='utf-8').read()
_idx = _dp.find('def _draw_hud_split')
_seg = _dp[_idx:_idx + 8200]
check('armor' in _seg.lower(), '分屏/多人 HUD 已绘制护甲信息')
g.player.equip_armor(3)
try:
    r._draw_hud_split(g.player, 'P1', pygame.Rect(0, 0, 640, 720))
    _hud_ok = True
except Exception as _e:
    _hud_ok = False
    print('   hud error:', _e)
check(_hud_ok, '多人分屏 HUD 实际绘制不崩')

# ---- 6. 开发者面板含被动 ----
_mi = open('zombie_pkg/mix_input.py', encoding='utf-8').read()
check('getattr(_pl.skill_tree, "skills"' in _mi, '开发者升级目标遍历全部技能（含被动）')

# ---- 7. 单人扫描权重降低 ----
_st = g.player.skill_tree
_st.solo_mode = True
def _scan_rate(solo):
    _st.solo_mode = solo
    _n = 0
    import random as _rnd
    _rnd.seed(7)
    for _ in range(400):
        for c in _st.get_random_skill_cards(3):
            if getattr(c, 'skill_type', None) == SkillType.SCAN:
                _n += 1
    return _n
_solo_n = _scan_rate(True)
_multi_n = _scan_rate(False)
check(_solo_n < _multi_n * 0.75, f'单人扫描出现率下降（{_solo_n} vs {_multi_n}）')

# ---- 8. 僵尸穿普通掩体，特殊建筑仍阻挡 ----
_w = g.world
_norm = {'rect': pygame.Rect(int(g.player.x) - 400, int(g.player.y) - 400, 80, 80),
         'type': 'sandbag', 'color': (130, 110, 70), 'rotation': 0, 'special': False}
_w.obstacles.append(_norm)
_w.invalidate_obs_grid()
check(_w.check_collision(_norm['rect']), '普通掩体仍挡子弹/玩家')
check(not _w.check_collision_for_enemy(_norm['rect']), '僵尸可穿过普通掩体')
_sp = {'rect': pygame.Rect(int(g.player.x) + 300, int(g.player.y) + 300, 90, 90),
       'type': 'reactor', 'color': (90, 90, 90), 'rotation': 0, 'special': True}
_w.obstacles.append(_sp); _w.invalidate_obs_grid()
check(_w.check_collision_for_enemy(_sp['rect']), '特殊建筑仍阻挡僵尸')

# ---- 9. 冰罐投掷减速（v2.22.8：对齐远程僵尸投掷，范围/控场削弱）----
_mp = open('zombie_pkg/mix_playing.py', encoding='utf-8').read()
check('9.5 +' in _mp and '_tdist / 250.0' in _mp and '"radius": 64.0' in _mp
      and '150.0' in _mp and '450.0' in _mp,
      '冷罐 CD 保留，飞行速度对齐远程僵尸(250)，射程150-450，范围削弱至64')

# ---- 10. 伪神 + 4 使徒 ----
from entities_pkg.enemy import Enemy
from zombie_pkg.mix_falsegod import (spawn_falsegod_encounter, update_falsegod,
                                     draw_falsegod, _sleep_apostle)
_god = Enemy(g.player.x + 900, g.player.y, EnemyType.BOSS_FALSEGOD, 1, g.config.difficulty)
g.enemies.append(_god)
_stt = spawn_falsegod_encounter(g, _god)
check(len(_stt['apostles']) == 4, '刷出 4 位使徒')
check(abs(_god.extra_damage_taken_mult - 0.0) < 1e-6, '4 使徒 → 伪神免疫一切伤害')
_god.hp = _god.max_hp
_god.take_damage(5000)
check(abs(_god.hp - _god.max_hp) < 1e-6, '免疫期伤害不生效')
# v2.22.8：使徒血量归 0 进入「沉睡」而非死亡；沉睡 1 位 → 抗性 -25%，并反噬伪神
_god_hp_before_sleep = _god.hp
for _a in _stt['apostles'][:1]:
    _sleep_apostle(g, _a)
update_falsegod(g, 0.05)
check(abs(_god.extra_damage_taken_mult - 0.25) < 1e-6, '每沉睡一个使徒抗性 -25%')
check(_god.hp < _god_hp_before_sleep, '使徒沉睡对伪神造成反噬伤害')
check(abs(_god.extra_damage_taken_mult - 0.25) < 1e-6, '每少一个使徒抗性 -25%')
# 跑 30 秒模拟：出现领域圈 / 使徒处决圈 / 王车易位
# v2.22.8：本用例只验证「刷圈/刷处决圈」，不验证玩家生存。前面的处决用例可能已把
# 玩家置为死亡/隐藏，而 _players 为空时伪神会跳过刷圈（cast_t 保持 0），因此每帧
# 稳住玩家存活可见，并把首次施法计时清零，避免依赖初始 CD 与随机走位。
_seen_circle = _seen_zone = _seen_fx = False
try:
    g._player_hidden = lambda _p: False
except Exception:
    pass
_stt["cast_t"] = 0.0
for _i in range(300):
    _p = g.player
    _p.alive = True
    _p.hp = _p.max_hp
    _p.permanently_dead = False
    _p.downed = False
    update_falsegod(g, 0.1)
    if g.falsegod is None:
        break
    if g.falsegod['circles']:
        _seen_circle = True
    if g.falsegod['zones']:
        _seen_zone = True
    if any(f['kind'] == 'castling' for f in g.falsegod['fx']):
        _seen_fx = True
check(_seen_circle, '伪神周期刷出领域范围圈')
check(_seen_zone, '使徒刷出处决圈（虚线路径）')
# 使徒全部沉睡 → 处决圈（v2.22.8：沉睡而非死亡，抗性归零）
for _a in g.falsegod['apostles']:
    if not getattr(_a, 'apostle_sleeping', False):
        _sleep_apostle(g, _a)
_p0 = g.player
_p0.alive = True; _p0.hp = _p0.max_hp; _p0.permanently_dead = False
_p0.downed = False; _p0.execution_locked = False
if getattr(g, 'falsegod', None):
    g.falsegod['executions'].clear()
    g.falsegod['cast_t'] = 0.0
g.state = GameState.PLAYING
update_falsegod(g, 0.05)
check(abs(_god.extra_damage_taken_mult - 1.0) < 1e-6, '使徒全灭 → 抗性归零（可被击杀）')
_seen_exec = False
for _ in range(160):
    update_falsegod(g, 0.1)
    if g.falsegod is None:
        break
    if any(c.get('exec') for c in g.falsegod['circles']):
        _seen_exec = True
        break
check(_seen_exec, '无使徒时领域圈转为处决圈')
# 玩家在处决圈内结算 → 定身 + 特殊结算
_p = g.player
g.falsegod['executions'].clear()
p_exec = g.falsegod
from zombie_pkg.mix_falsegod import begin_execution
begin_execution(g, p_exec, _p, '测试处决')
check(getattr(_p, 'execution_locked', False), '处决读条时玩家无法移动')
for _ in range(20):
    update_falsegod(g, 0.1)
check(getattr(g, 'falsegod_executed', False), '处决完成 → 触发特殊游戏结束')

# ---- 11. 绘制不崩 ----
try:
    draw_falsegod(g, r.screen, g.player)
    _draw_ok = True
except Exception as _e:
    _draw_ok = False
    print('   draw error:', _e)
check(_draw_ok, '伪神范围圈/处决演出绘制不崩')

print(f'\n[SMOKE v2.9.33] {PASS} 通过 / {FAIL} 失败')
sys.exit(1 if FAIL else 0)
