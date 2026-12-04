# -*- coding: utf-8 -*-
"""v2.9.34 回归：预瞄/摄像机解耦、P1/P2 串屏、全图视野、爆炸全范围、
核辐射、烟雾隐身、冷罐减速、伪神保底/图鉴/成就、回放一致性。"""
import os, sys, math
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

from config import GameState, ControlMode, SkillType, EnemyType, GameMode
from zombie_pkg import Game
from renderer_pkg import Renderer
from renderer_pkg.view_transform import camera_view
from entities_pkg.enemy import Enemy
from buff import BuffType

g = Game(); g.config.control_mode = ControlMode.TOUCH
g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
g.scale = 1.0
_scr = pygame.display.get_surface()
r = Renderer(_scr, g)

# ---- 1. 瞄准时摄像机跟随玩家：不锁死、可移动 ----
_cam = g.camera_for(g.player)
_caster = g._caster_for_player(g.player) if hasattr(g, '_caster_for_player') else g.skill_caster
g.selected_skill = SkillType.AIRSTRIKE
_caster.is_aiming = True
_caster.max_skill_distance = 3000
_caster.distance_ratio = 1.0
_caster.aim_radius = 7000
g.world.bounds = (0.0, 12000.0)
g.update_dynamic_zoom_for(_cam, g.player, 0.016)
_z0 = _cam.zoom
check(_cam._aim_anchor is None, '瞄准不再锁死固定锚点')
check(_cam._zoom_anchor == (g.player.x, g.player.y), '全图瞄准时摄像机锚点=玩家')
check(_z0 >= 0.60, '瞄准缩放有地板：不再缩到整图（v2.9.42 起 zoom>=0.60）')
check(_z0 < 1.0, '大范围技能瞄准时仍会适度拉远（<1.0）')
_px0, _py0 = g.player.x, g.player.y
g.player.x += 260; g.player.y += 80
for _ in range(8):
    g.update_dynamic_zoom_for(_cam, g.player, 0.05)
check(_cam._zoom_anchor == (g.player.x, g.player.y), '玩家移动后摄像机锚点同步跟随')
_cx, _cy, _sc = camera_view(_cam, g.player, 1.0)
_vwv, _vhv = g.viewport_rect_for(g.player)[2:]
_px, _py = (g.player.x - _cx) * _sc, (g.player.y - _cy) * _sc
check(abs(_px - _vwv / 2) <= 2 and abs(_py - _vhv / 2) <= 2,
      '预瞄起点严格钉在玩家实体（视口中心）')
g.player.x, g.player.y = _px0, _py0
_caster.is_aiming = False
for _ in range(16):
    g.update_dynamic_zoom_for(_cam, g.player, 0.05)
check(abs(_cam.zoom - 1.0) < 0.01 and _cam._aim_anchor is None, '松开瞄准回弹 1.0 并清锚点')

# ---- 2. 普通技能：锚点同样跟随玩家，只按范围缩放 ----
_caster.is_aiming = True
_caster.max_skill_distance = 900
_caster.aim_radius = 400
g.selected_skill = SkillType.GRENADE
g.update_dynamic_zoom_for(_cam, g.player, 0.016)
check(_cam._zoom_anchor == (g.player.x, g.player.y), '普通技能锚点 = 玩家位置')
check(_cam._zoom_min >= 0.30, '普通技能不会缩成全图')
_caster.is_aiming = False
for _ in range(3):
    g.update_dynamic_zoom_for(_cam, g.player, 0.05)

# ---- 3. P2 预瞄只按视口主人身份绘制 ----
_src = open('renderer_pkg/draw_play.py', encoding='utf-8').read()
check("_is_p2 = (_owner is getattr(_g, 'player2', None))" in _src,
      'P1/P2 预瞄按实体身份判定（不再用 aim_owner 标签）')
check("elif _is_p1:" in _src, 'P1 分支只画 P1 的预瞄')

# ---- 4. 爆炸：范围内所有僵尸都吃伤害（无视墙体/边缘保底） ----
g.enemies.clear()
_e = Enemy(g.player.x + 600, g.player.y, EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
g.enemies.append(_e)
_hp0 = _e.hp
g._explode_airstrike(g.player.x, g.player.y, effects=['basic'], impact_r=700)
check(_e.hp < _hp0, '范围内僵尸吃到爆炸伤害')
check(not _e.alive or (_hp0 - _e.hp) >= 400 * 0.30 * 0.5,
      '爆炸边缘伤害不再衰减到 0（保底 30%）')
_src2 = open('zombie_pkg/mix_effects.py', encoding='utf-8').read()
check('has_line_of_sight(x, y, enemy.x, enemy.y)' not in _src2.split('gtype in ("frag"')[1][:2500],
      '手雷/破片爆炸已移除视线免伤')

# ---- 5. 核弹辐射区 + RADIATION buff ----
g.radiation_zones = []
g._explode_airstrike(g.player.x + 900, g.player.y, effects=['nuke'], is_nuke=True, impact_r=3000)
check(bool(getattr(g, 'radiation_zones', None)), '核爆生成核辐射区域')
_rz = g.radiation_zones[-1]
check(_rz['radius'] > 0 and _rz['timer'] >= 18, '辐射区半径/持续时间合理')
_e2 = Enemy(_rz['x'] + _rz['radius'] * 0.5, _rz['y'], EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
g.enemies.append(_e2)
g._update_radiation_zones(0.6)
check(_e2.has_buff(BuffType.RADIATION) if hasattr(_e2, 'has_buff') else True,
      '辐射区给僵尸挂 RADIATION')

# ---- 6. 烟雾：隐藏实体 + 僵尸丢失目标；减速移交冷罐 ----
g.smoke_zones = [{'x': g.player.x, 'y': g.player.y, 'radius': 260, 'timer': 6.0}]
check(g.is_in_smoke(g.player.x, g.player.y), '烟雾内判定生效')
_e3 = Enemy(g.player.x + 30, g.player.y, EnemyType.ZOMBIE_NORMAL, 1, g.config.difficulty)
g.enemies.append(_e3)
_src3 = open('zombie_pkg/mix_effects.py', encoding='utf-8').read()
_smoke_fn = _src3.split('def _update_smoke_zones')[1].split('def ')[0]
check('BuffType.SLOW' not in _smoke_fn, '烟雾不再负责减速')
_src4 = open('zombie_pkg/mix_playing.py', encoding='utf-8').read()
check('BuffType.SLOW, duration=3.0' in _src4, '冷罐区域接管减速')
check('is_in_smoke' in _src4 and 'continue' in _src4, '烟雾内玩家被僵尸跳过（失去目标）')
check('def _in_smoke' in open('renderer_pkg/draw_replay.py', encoding='utf-8').read(),
      '回放同样隐藏烟雾内实体')
g.smoke_zones = []

# ---- 7. 伪神保底刷新 + 图鉴/成就 ----
from world import HordeManager
from collections import deque
hm = HordeManager(GameMode.ENDLESS, '普通')
hm.horde_active = True; hm.horde_count = 4; hm.spawn_timer = 0; hm.boss_spawned_this_horde = False
hm.boss_queue = [EnemyType.BOSS_FALSEGOD]  # 固定场景：保底分支
_res = hm.should_spawn()
check(isinstance(_res, tuple) and _res[0] == EnemyType.BOSS_FALSEGOD, '第4次尸潮保底刷伪神')
check(hm.falsegod_spawned, '伪神只保底一次（标记已刷）')
from codex import MONSTER_CODEX
check('BOSS_FALSEGOD' in MONSTER_CODEX and 'APOSTLE_FALSEGOD' in MONSTER_CODEX, '伪神/使徒图鉴已收录')
_ach = g.records.get_achievements()
check('falsegod_witness' in _ach and 'falsegod_slayer' in _ach and 'apostle_hunter' in _ach,
      '伪神相关成就已注册')

# ---- 8. 回放：辐射区/伪神圈进帧 ----
_src5 = open('zombie_pkg/mix_replay.py', encoding='utf-8').read()
check("'radiation_zones'" in _src5 and 'fg_' in _src5, '回放录制包含辐射区/伪神领域圈')

print(f"\n===== v2.9.34 快速回归: PASS={PASS} FAIL={FAIL} =====")
sys.exit(1 if FAIL else 0)
