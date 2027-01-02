# -*- coding: utf-8 -*-
"""v2.9.35 回归：回放相机类型防御、预瞄世界坐标、核爆低开销、
导弹等级半径、手雷 PvP owner、伪神全模式/开发者入口。"""
import os, sys, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); _scr = pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)
def src(p): return open(p, encoding="utf-8").read()

from config import GameState, ControlMode, GameMode, SkillType, EnemyType
from zombie_pkg import Game
from zombie_pkg.mix_skills import missile_impact_radius
from renderer_pkg.draw_play import draw_blast_fx

print("[1] 回放相机类型防御")
_dr = src("renderer_pkg/draw_replay.py")
check("_czoom = max(0.05, min(8.0, _to_f(getattr(_cam, 'zoom', 1.0), 1.0)))" in _dr,
      "回放 zoom 强制归一化为 float")
check("_to_f(getattr(_cam, 'x', 0.0))" in _dr and "hasattr(_cam, 'x')" in _dr,
      "回放相机非法对象会重建")
check("w2s" in _dr and "_to_f(wx)" in _dr, "w2s 坐标输入同样归一化")

print("[2] 预瞄使用世界坐标")
_su = src("ui_pkg/skills_ui.py"); _dp = src("renderer_pkg/draw_play.py")
check("_txw = _px_world + math.cos(self.angle) * dist" in _su,
      "瞄准终点先在世界坐标计算")
check("world_to_screen(_px_world, _py_world" in _su,
      "玩家起点交给摄像机换算")
check("player=_owner" in _dp and "_owner" in _dp,
      "预瞄实体取视口主人而非循环变量")

print("[3] 导弹等级半径")
# v3.0.0 平衡：普通导弹由 620/900/1250/1650 收窄为 190/230/280/340，
# 避免全屏范围 + 追踪导致必中；Lv5 核弹保留 7000 地图级毁伤。
check(abs(missile_impact_radius(1) - 190.0) < 1e-6, "Lv1 半径 190")
check(abs(missile_impact_radius(5) - 7000.0) < 1e-6, "Lv5 核弹 7000")
check(missile_impact_radius(1) < missile_impact_radius(5) * 0.10,
      "Lv1 < Lv5 核弹的 10%")

print("[4] 核爆低开销绘制")
class _G:
    blast_fx = [
        {"x": 6000, "y": 6000, "t": 0.25, "dur": 1.2, "kind": "ring",
         "r0": 40, "r1": 6200},
        {"x": 6000, "y": 6000, "t": 0.2, "dur": 0.8, "kind": "fireball",
         "r0": 60, "r1": 3200},
        {"x": 6000, "y": 6000, "t": 0.4, "dur": 2.4, "kind": "mushroom",
         "r0": 80, "r1": 2600},
    ]
draw_blast_fx(_scr, _G(), 5400.0, 5400.0, 0.28)
check(True, "大半径核爆绘制不崩")
check("pygame.Surface(" not in src("renderer_pkg/draw_play.py").split("def draw_blast_fx")[1],
      "核爆绘制不再分配大尺寸 Surface")
_me = src("zombie_pkg/mix_effects.py")
check("_pf = 0.45 if getattr(self, \"is_android\", False) else 1.0" in _me,
      "安卓核爆粒子降载")

print("[5] 手雷对敌方玩家伤害（owner）")
_gm = Game()
_gm.multiplayer_mode = "same_screen"
_gm.config.control_mode = ControlMode.TOUCH
_gm.config.game_mode = GameMode.ENDLESS
_gm.config.pvp_enabled = True
_gm.start_game(); _gm.state = GameState.PLAYING
_p1, _p2 = _gm.player, getattr(_gm, "player2", None)
check(_p2 is not None, "双人局 P2 存在")
_p1.x, _p1.y = 600.0, 600.0
_p2.x, _p2.y = 2400.0, 2400.0
_p1.team_id = 0        # PvP 不同阵营
_p2.team_id = 1
_h1, _h2 = _p1.hp, _p2.hp
_gm.grenades_in_flight = [{"type": "frag", "owner": _p2, "x": _p1.x, "y": _p1.y,
                           "vx": 0, "vy": 0, "timer": 0, "target_x": _p1.x, "target_y": _p1.y}]
_gm._detonate_grenade(_gm.grenades_in_flight[0])
check(_p1.hp < _h1, "P2 手雷命中 P1 造成伤害")
check(_p2.hp == _h2, "P2 不被自己的手雷误伤")

print("[6] 伪神全模式/开发者入口")
_wd = src("world.py")
# v2.9.43：伪神改为**固定排在队列末尾**（它是最后一个出场的终局 Boss），
# 不再是随机插队 —— 否则玩家可能在第 2 波就遇上"不刷怪的终局"。
check("EnemyType.BOSS_FALSEGOD" in _wd
      and "self.boss_queue.append(EnemyType.BOSS_FALSEGOD)" in _wd
      and "self.boss_queue.insert(random.randint(1, len(self.boss_queue))" not in _wd,
      "伪神固定排在 Boss 队列末尾（最后一个出场）")
check("len(self.enemies) >= max_enemies" in src("zombie_pkg/mix_playing.py") and
      "boss_queue.insert(0, _bt)" in src("zombie_pkg/mix_playing.py"),
      "敌人满员时 Boss 回队，不再永久丢失")
_mi = src("zombie_pkg/mix_input.py")
check("召唤伪神" in _mi and "spawn_falsegod" in _mi, "开发面板改为召唤伪神")
check("生成双子Boss" not in _mi, "开发面板不再显示生成双子Boss")
check("_ET.BOSS_FALSEGOD" in _mi, "生成Boss 池包含伪神")
from zombie_pkg.mix_falsegod import summon_falsegod, clear_falsegod
clear_falsegod(_gm)
_prev_n = len(_gm.enemies)
_fg = summon_falsegod(_gm)
check(_fg is not None and len(_gm.enemies) >= _prev_n + 5,
      "召唤伪神立即生成 1 伪神 + 4 使徒")
check(_fg is not None and len(_fg.get("apostles", [])) == 4, "使徒数量为 4")

print("\n===== v2.9.35 快速回归: PASS=%d FAIL=%d =====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)
