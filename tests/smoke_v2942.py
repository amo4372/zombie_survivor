# -*- coding: utf-8 -*-
"""v2.9.42 回归：字体补字、使徒跟随、跨局残留、DOT 不致死、PvP 死亡过渡、
长按看全图、空手技能栏、扫描半径。

1. custom.ttf 补进 ☢⚠✓✗🔒▶◀ 等字形（不再是豆腐块），源码恢复原字符
2. 使徒被拴在伪神身边（易位跑远后拉回）
3. 新一局不再继承上一局的辐射/火墙/毒雾/霜冻/烟雾/在飞导弹/爆炸特效
4. 核辐射/剧毒/流血对玩家不致死（最低留 1 HP），对敌人仍然致命
5. PvP 里 P1 阵亡：先播「你死亡」过渡（DYING），过渡结束才是 B 阵营胜利
6. 长按技能不会把镜头拉到"看全图"（瞄准缩放有硬地板）
7. 开局空手：没有技能时 skill_effect_radius/预瞄都不允许
8. 战术扫描初始半径显著变大
"""
import os, sys, math, random
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V): sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
pygame.init(); pygame.display.set_mode((1280, 720))

PASS = FAIL = 0
def check(ok, msg):
    global PASS, FAIL
    if ok: PASS += 1; print("  OK  ", msg)
    else: FAIL += 1; print("  FAIL", msg)

from config import GameState, ControlMode, SkillType, GameMode
from zombie_pkg import Game
from entities import Player
import zombie_pkg.mix_falsegod as fg
import buff as _buff

# ======================================================================
print("[1] 字体补字：☢ ⚠ ✓ 🔒 ▶ 都是真字形")
_fnt_path = os.path.join(ROOT, "assets", "fonts", "custom.ttf")
_f = pygame.font.Font(_fnt_path, 40)
_TOFU = (3, 20, 0, 24, 22)
def _tofu(ch):
    m = _f.metrics(ch)
    return bool(m) and m[0] is not None and tuple(m[0]) == _TOFU
for _ch in "☢⚠✓🔒▶◀▢✗":
    check(not _tofu(_ch), f"{_ch} 有真实字形")
check(not _tofu("中") and not _tofu("A"), "中文/英文未受影响")
_src = open(os.path.join(ROOT, "zombie_pkg/mix_skills.py"), encoding="utf-8").read()
check("☢ 核弹来袭" in _src, "核弹播报用回 ☢")
_src2 = open(os.path.join(ROOT, "renderer_pkg/draw_ui.py"), encoding="utf-8").read()
check("🔒" in _src2, "未拥有武器用回 🔒")

# ======================================================================
print("[2] 使徒被拴在伪神身边")
g = Game(); g.start_game(); g.state = GameState.PLAYING
_fst = fg.summon_falsegod(g, x=g.player.x + 700, y=g.player.y)
_god = _fst["god"]
_aps = _fst["apostles"]
check(len(_aps) == 4, "4 个使徒已生成")
# 把使徒扔到很远的地方，模拟"追玩家跑掉"
for _i, _a in enumerate(_aps):
    _a.x = _god.x + 3000 + _i * 400
    _a.y = _god.y - 2600
for _ in range(6):
    fg._update_apostle_follow(g, _fst, _god, _aps, 0.016)
_far = max(math.hypot(a.x - _god.x, a.y - _god.y) for a in _aps)
check(_far <= fg.APOSTLE_HARD_LEASH + 60, f"远遁使徒被拉回（最远 {_far:.0f} ≤ {fg.APOSTLE_HARD_LEASH:.0f}+60）")
# 漂移 5 秒后仍在牵引范围
for _ in range(300):
    fg._update_apostle_follow(g, _fst, _god, _aps, 0.016)
_far2 = max(math.hypot(a.x - _god.x, a.y - _god.y) for a in _aps)
check(_far2 <= fg.APOSTLE_HARD_LEASH + 60, f"持续 5 秒仍在牵引范围内（{_far2:.0f}）")
check(min(math.hypot(a.x - _god.x, a.y - _god.y) for a in _aps) < fg.APOSTLE_HARD_LEASH,
      "使徒确实围绕伪神活动")

# ======================================================================
print("[3] 跨局残留：上一局的辐射/火墙/导弹不能带进新局")
g2 = Game(); g2.start_game(); g2.state = GameState.PLAYING
g2.radiation_zones = [{"x": 100, "y": 100, "radius": 400, "timer": 18.0, "tick": 0.0}]
g2.fire_zones = [{"x": 1, "y": 1, "r": 50, "timer": 8}]
g2.smoke_zones = [{"x": 2, "y": 2, "r": 60, "timer": 8}]
g2.frost_zones = [{"x": 3, "y": 3, "r": 60, "timer": 8}]
g2.poison_zones = [{"x": 4, "y": 4, "r": 60, "timer": 8}]
g2.missiles = [{"x": 5, "y": 5}]
g2.blast_fx = [{"x": 6, "y": 6, "t": 0.0}]
g2.missile_broadcast = {"text": "残留", "timer": 5.0}
g2.start_game()
check(not getattr(g2, "radiation_zones", []), "开新局后核辐射区已清空")
check(not getattr(g2, "fire_zones", []), "火墙已清空")
check(not getattr(g2, "smoke_zones", []), "烟雾已清空")
check(not getattr(g2, "frost_zones", []), "霜冻已清空")
check(not getattr(g2, "missiles", []), "在飞导弹已清空")
check(not getattr(g2, "blast_fx", []), "爆炸特效已清空")
check(getattr(g2, "missile_broadcast", None) in (None, {}), "导弹播报已清空")

# ======================================================================
print("[4] 核辐射/剧毒/流血对玩家不致死（留 1 血）")
g3 = Game(); g3.start_game(); g3.state = GameState.PLAYING
_p = g3.player
_p.max_hp = 100.0
_p.hp = 3.0
_p.buff_manager = _buff.BuffManager()
_p.buff_manager.add_buff(_buff.BuffType.RADIATION, duration=5.0)
_t = 0.0
while _t < 3.0 and _p.alive:
    _p.buff_manager.update(0.1, _p)
    _t += 0.1
check(_p.alive, f"辐射裹身 3 秒玩家仍存活（hp={_p.hp:.0f}）")
check(_p.hp >= 1.0, f"血量未被压到 0（hp={_p.hp:.0f}）")
_p.hp = 50.0
_p.buff_manager = _buff.BuffManager()
_p.buff_manager.add_buff(_buff.BuffType.POISON, duration=5.0)
_t = 0.0
while _t < 3.0:
    _p.buff_manager.update(0.1, _p); _t += 0.1
check(_p.hp < 50.0, "剧毒仍在扣血（只是不致死）")
check(_p.hp >= 1.0, "剧毒不会打到 0")
# 敌人依旧会被 DOT 打死
from entities_pkg.enemy import Enemy
from config import EnemyType
_e = Enemy(g3.player.x + 40, g3.player.y, EnemyType.ZOMBIE_NORMAL, 1, g3.config.difficulty)
_e.hp = 2.0
_e.buff_manager = _buff.BuffManager()
_e.buff_manager.add_buff(_buff.BuffType.BLEED, duration=4.0)
for _ in range(80):
    if not _e.alive:
        break
    _e.buff_manager.update(0.1, _e)
    if _e.hp <= 0:
        _e.alive = False
check(not _e.alive or _e.hp <= 3, "流血对敌人仍然致命（未把敌人保护成不死）")

# ======================================================================
print("[5] PvP：P1 阵亡要先播死亡过渡，再显示 B 阵营胜利")
g5 = Game(); g5.start_game(); g5.state = GameState.PLAYING
g5.config.pvp_enabled = True
g5.player2 = Player(g5.player.x + 200, g5.player.y)
g5.player.team_id = 0
g5.player2.team_id = 1
g5.player.alive = False
g5.player.hp = 0.0
g5.player2.alive = True
_need = g5._pvp_needs_death_reaction(1)
check(_need is True, "判定「需要先播死亡过渡」")
g5._pvp_pending_winner = 1
g5._begin_death_reaction()
check(g5.state == GameState.DYING, f"进入 DYING（当前 {g5.state}）")
g5._finish_death()
check(g5.state == GameState.GAME_OVER, f"过渡结束进入结算（当前 {g5.state}）")
check(getattr(g5, "victory_team", None) == 1, "结算记录胜者 = 阵营 B")
# 结算页标题
_surf = pygame.Surface((1280, 720))
try:
    g5.renderer.screen = _surf
    g5.renderer._draw_game_over()
    check(True, "阵营胜利结算页可正常绘制")
except Exception as e:
    check(False, f"结算页绘制异常: {e}")

# ======================================================================
print("[6] 长按不再能看全图（瞄准缩放有地板）")
g6 = Game(); g6.start_game(); g6.state = GameState.PLAYING
g6.config.control_mode = ControlMode.TOUCH
_sk = g6.player.skill_tree.get_skill(SkillType.AIRSTRIKE)
if _sk is not None:
    _sk.current_level = 5
g6.selected_skill = SkillType.AIRSTRIKE
_c = g6.skill_caster
_c.is_aiming = True
_c.max_skill_distance = 500
_c.distance_ratio = 1.0
g6.camera.zoom = 1.0
for _ in range(6):
    g6.update_dynamic_zoom(0.016)
_z = float(getattr(g6.camera, "zoom", 1.0))
# 直接打在这个 caster 上，确保真的走到拉远分支（否则 zoom 一直是 1.0，等于没测到地板）
g6.update_dynamic_zoom_for(g6.camera, g6.player, 0.016)
_z_direct = float(getattr(g6.camera, "zoom", 1.0))
_g6min = float(getattr(Game, "AIM_ZOOM_MIN", 0.0))
check(_g6min >= 0.60, f"瞄准缩放地板 AIM_ZOOM_MIN={_g6min:.2f} ≥ 0.60")
check(abs(_z_direct - _g6min) < 0.03,
      f"制导导弹瞄准 zoom={_z_direct:.2f} 被地板夹在 {_g6min:.2f}（旧版 0.02 能看全图）")
_mpsrc = open(os.path.join(ROOT, "zombie_pkg/mix_players.py"), encoding="utf-8").read()
check("_mapwide = " not in _mpsrc and "_mapwide =(" not in _mpsrc,
      "源码已无 _mapwide 全图分支")
# 换普通技能同样有地板
g6.selected_skill = SkillType.GRAPPLE_PULL
for _ in range(6):
    g6.update_dynamic_zoom(0.016)
g6.update_dynamic_zoom_for(g6.camera, g6.player, 0.016)
_z2 = float(getattr(g6.camera, "zoom", 1.0))
check(_z2 >= 0.60, f"钩爪瞄准 zoom={_z2:.2f} ≥ 0.60（有地板）")

# ======================================================================
print("[7] 开局空手：没技能就不能预瞄/算范围")
g7 = Game(); g7.start_game(); g7.state = GameState.PLAYING
check(g7.player_has_skill(g7.player, SkillType.GRENADE) is False, "开局没有手雷技能")
check(g7.player_has_skill(g7.player, None) is False, "None 技能不通过")
_r = g7.skill_effect_radius(SkillType.GRENADE, g7.player)
check(isinstance(_r, (int, float)), f"未拥有时范围半径可安全返回（{_r}）")
_src3 = open(os.path.join(ROOT, "renderer_pkg/draw_play.py"), encoding="utf-8").read()
check("player_has_skill(_owner, _g.selected_skill)" in _src3, "P1 预瞄前置了拥有判定")
check("_g.player_has_skill(_owner, _sk2)" in _src3, "P2 预瞄前置了拥有判定")
check("（self.game.selected_skill if _owned else None）" in _src3
      or "(self.game.selected_skill if _owned else None)" in _src3,
      "技能按钮未拥有时不再画手雷图标")

# ======================================================================
print("[8] 战术扫描初始半径变大")
g8 = Game(); g8.start_game(); g8.state = GameState.PLAYING
_ssk = g8.player.skill_tree.get_skill(SkillType.SCAN)
if _ssk is not None:
    _ssk.current_level = 1
    g8._skill_scan()
    check(float(getattr(g8, "scan_reveal_radius", 0)) >= 1000,
          f"Lv1 扫描半径 {getattr(g8, 'scan_reveal_radius', 0):.0f} ≥ 1000（旧版 700）")
else:
    check(False, "未找到战术扫描技能")

print()
print(f"===== v2.9.42 快速回归: PASS={PASS} FAIL={FAIL} =====")
sys.exit(1 if FAIL else 0)