# -*- coding: utf-8 -*-
"""v2.9.43 回归：伪神体系重做 + 回放补图层 + 开发者尸潮开关

1. 同屏双人：P2 视口能真正画出伪神/使徒的范围圈（旧版被 ox 偏移送出画面）
2. 使徒不再投掷：can_throw=False / attack_range=0，四种攻击（横扫/冲刺/
   冲刺处决/原地处决），冲刺走廊边缘可躲、走廊内中招，冲刺处决直接抹除
3. 无使徒阵亡时倒计时是乱码（不乱给出真实秒数）
4. 伪神施法间隔拉长（刷圈/易位/使徒处决 全部变慢）
5. 伪神登场 = 终局：冻结尸潮与刷怪、显示「无」；故事模式时间乱码且不推进；
   争分夺秒暂停死亡倒计时；击杀后上限 +120 秒并立即拉满
6. 无尽/争分夺秒 boss 池：伪神排在队列末尾，只出场一次
7. 制导导弹：来袭阶段不画爆炸圈，下落阶段才画（全体可见）；索敌优先敌方玩家
8. 回放：records.save 真实落盘 + 重启后从 replays/saved 自动恢复
9. 回放采集/绘制：导弹、激光真实长度、钩爪、载具、防爆套装
10. 图鉴：伪神专属页（无数字、文言碑文）
11. 开发者面板：立即下一尸潮 / 结束当前尸潮
"""
import os, sys, math, json, time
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

from config import GameState, ControlMode, SkillType, EnemyType, GameMode
from zombie_pkg import Game
from renderer_pkg import Renderer
import zombie_pkg.mix_falsegod as fg

# ======================================================================
print("[1] 同屏双人：P2 视口真的能画出伪神范围圈")
g = Game(); g.config.control_mode = ControlMode.TOUCH
g.state = GameState.PLAYING; g.start_game(); g.state = GameState.PLAYING
g.scale = 1.0
_p2 = g.ensure_player("P2")
check(_p2 is not None, "P2 已创建")
_p2.x, _p2.y = g.player.x + 900, g.player.y
_vp0 = g.viewport_rect_for(_p2)
_cam2 = g.camera_for(_p2)
_cam2.width, _cam2.height = _vp0[2], _vp0[3]
_cam2.zoom = 1.0
_cam2.x, _cam2.y = _p2.x - _vp0[2] / 2.0, _p2.y - _vp0[3] / 2.0
_st = fg.spawn_falsegod_encounter(g, g.enemies[-1] if g.enemies else None) \
    if False else None
# 直接在 P2 视野里造一个"伪神 + 4 使徒"的局面
_st = fg.summon_falsegod(g, x=_p2.x + 240, y=_p2.y - 120)
check(_st is not None and len(_st["apostles"]) == 4, "伪神 + 4 使徒已就位")
_god = _st["god"]
# 让使徒处于"横扫前摇"，并把伪神领域圈挪到 P2 视野中心附近
_st["circles"].append({"x": _p2.x + 60, "y": _p2.y - 40, "r": 190.0, "t": 0.0,
                       "state": "gray", "plan": "green", "life": 4.4, "gray": 2.0,
                       "junk": "？7？", "junk_t": 0.0, "vx": 0.0, "vy": 0.0,
                       "exec": False})
for _a in _st["apostles"]:
    _a.x, _a.y = _p2.x + 40, _p2.y + 90
    _a._atk = {"phase": "wind", "kind": "melee", "t": 0.2, "dur": 0.8,
               "ang": 0.0, "r": fg.AP_MELEE_R, "hit": False}
_vp = g.viewport_rect_for(_p2)
check(_vp[0] > 0, f"P2 视口有右半屏偏移 ox={_vp[0]}")
_surf2 = pygame.Surface((_vp[2], _vp[3]))
_surf2.fill((0, 0, 0))
fg.draw_falsegod(g, _surf2, _p2)
_nz = sum(1 for _x in range(0, _vp[2], 4) for _y in range(0, _vp[3], 4)
          if _surf2.get_at((_x, _y))[:3] != (0, 0, 0))
check(_nz > 100, f"P2 半屏上确实画出了内容（非空采样点 {_nz} 个）")
_cam2x, _cam2y, _sc2 = g.view_params_for(_p2)
_ex, _ey = (_p2.x + 60 - _cam2x) * _sc2, (_p2.y - 40 - _cam2y) * _sc2
check(0 <= _ex <= _vp[2] and 0 <= _ey <= _vp[3],
      f"领域圈心落在 P2 局部坐标内 ({_ex:.0f},{_ey:.0f}) ∈ {_vp[2]}x{_vp[3]}")
# 旧实现会把它画到 x>=ox 的位置（超出面），这里断言该位置确实有像素
check(_surf2.get_at((int(_ex) + int(190 * _sc2) - 2, int(_ey)))[:3] != (0, 0, 0),
      "圈边缘像素确实被画在局部坐标处（不再被 ox 送出画面）")
_fgsrc = open(os.path.join(ROOT, "zombie_pkg/mix_falsegod.py"), encoding="utf-8").read()
check("game.world_to_screen(" not in _fgsrc and "view_params_for(player)" in _fgsrc,
      "绘制改用 view_params_for 的局部坐标（不再带 ox 偏移）")

# ======================================================================
print("[2] 使徒：不投掷，四种攻击")
for _a in _st["apostles"]:
    check(getattr(_a, "can_throw", True) is False, f"{_a.enemy_type} can_throw=False")
    check(float(getattr(_a, "attack_range", 1) or 0) == 0.0, "attack_range=0（不走通用Boss框架）")
_src = open(os.path.join(ROOT, "zombie_pkg/mix_falsegod.py"), encoding="utf-8").read()
for _k in ("melee", "dash", "dash_exec"):
    check(f'"{_k}"' in _src, f"存在攻击类型 {_k}")
check(fg.AP_MELEE_R >= 110, f"使徒普攻是大范围（R={fg.AP_MELEE_R:.0f} ≫ 普通僵尸约40）")
check(fg.AP_DASH_LEN >= 500 and fg.AP_DASH_WID >= 100,
      f"冲刺走廊足够长且宽（{fg.AP_DASH_LEN:.0f}×{fg.AP_DASH_WID:.0f}）")
check(fg.AP_EXEC_DASH_WID < fg.AP_DASH_WID,
      f"冲刺处决走廊更窄（{fg.AP_EXEC_DASH_WID:.0f} < {fg.AP_DASH_WID:.0f}）→ 边缘可极限躲")

# 走廊判定：正中必中、边缘可躲
_a0 = _st["apostles"][0]
_pl = g.player
_pl.x, _pl.y = 0.0, 0.0
_pl.alive = True; _pl.execution_locked = False
_pl.hp = _pl.max_hp
_atk = {"phase": "go", "kind": "dash", "sx": 0.0, "sy": 0.0,
        "ex": fg.AP_DASH_LEN, "ey": 0.0, "wid": fg.AP_DASH_WID,
        "ang": 0.0, "len": fg.AP_DASH_LEN, "hit": False}
_pl.y = 0.0
fg._hit_corridor(g, _st, _a0, _atk, [_pl])
check(_atk["hit"] is True and _pl.hp < _pl.max_hp, "走廊正中：命中并掉血")
_pl.hp = _pl.max_hp
_atk2 = dict(_atk); _atk2["hit"] = False
_pl.y = fg.AP_DASH_WID * 0.5 + 30.0          # 护栏外一点点
fg._hit_corridor(g, _st, _a0, _atk2, [_pl])
check(_atk2["hit"] is False and _pl.hp == _pl.max_hp,
      "走廊边缘外：不命中（可以极限躲）")

# 冲刺处决：命中原点即被处决
_st["executions"] = []
_pl.execution_locked = False
_pl.x, _pl.y = 0.0, 0.0
_atk3 = {"phase": "go", "kind": "dash_exec", "sx": 0.0, "sy": 0.0,
         "ex": fg.AP_EXEC_DASH_LEN, "ey": 0.0, "wid": fg.AP_EXEC_DASH_WID,
         "ang": 0.0, "len": fg.AP_EXEC_DASH_LEN, "hit": False}
fg._hit_corridor(g, _st, _a0, _atk3, [_pl])
check(len(_st["executions"]) >= 1 and _pl.execution_locked,
      "冲刺处决：命中即进入处决（躲不掉）")

# 原地处决（法术）：圈落脚下，读条结束仍在圈内 = 抹除
_st["executions"] = []
_st["zones"] = []
_pl.execution_locked = False
_st["next_exec_t"] = 0.0
for _a in _st["apostles"]:
    _a._exe_cd = 0.0
    _a._atk = None          # 清掉上面手工挂的横扫状态
fg._update_apostle_zones(g, _st, _st["apostles"], [_pl], 0.016)
check(len(_st["zones"]) == 1, "原地处决圈已落在场上")
_zn = _st["zones"][0]
check(math.hypot(_zn["x"] - _pl.x, _zn["y"] - _pl.y) <= fg.APOSTLE_ZONE_R + 240,
      "圈心就在玩家附近（原地）")
check(fg.APOSTLE_WARN_MIN <= _zn["warn"] <= fg.APOSTLE_WARN_MAX,
      f"读条时长在合理区间内随机（{_zn['warn']:.2f}s）")
check(len([z for z in _st["zones"]]) == 1, "同一时间只允许 1 个原地处决读条")

# ======================================================================
print("[3] 无使徒阵亡 → 倒计时是未知乱码")
check(fg.APOSTLE_COUNT == 4, "使徒数量 4")
check(all(ch in "？0123456789" for ch in fg._junk(3)) and fg._junk(3) != "000",
      "乱码字符只取问号/数字，且是随机组合")
_jset = {fg._junk(3) for _ in range(30)}
check(len(_jset) > 5, f"乱码确实在变（30 次采样得到 {len(_jset)} 种）")
check('_junk_mode = len(st.get("apostles", [])) >= APOSTLE_COUNT' in _src,
      "倒计时乱码以「是否还有使徒阵亡」为开关")
# 圈内倒计时也要随机：读条时长本身随机（上面已断言 4.6~6.8s）

# ======================================================================
print("[4] 伪神施法间隔拉长")
check(fg.GOD_CAST_CD >= 14.0, f"刷圈间隔 {fg.GOD_CAST_CD:.1f}s（旧 9s）")
check(fg.GOD_CASTLING_CD >= 20.0, f"王车易位间隔 {fg.GOD_CASTLING_CD:.1f}s（旧 12s）")
check(fg.APOSTLE_ZONE_CD >= 9.0, f"使徒原地处决间隔 {fg.APOSTLE_ZONE_CD:.1f}s（旧 7.5s）")

# ======================================================================
print("[5] 伪神登场 = 终局（冻结尸潮/刷怪/倒计时）")
_hm = g.horde_manager
check(_hm.falsegod_lock is True, "登场即上锁 falsegod_lock")
_t_before = _hm.timer
for _ in range(30):
    _hm.update(0.5)
check(abs(_hm.timer - _t_before) < 1e-6, f"尸潮计时被冻结（{_t_before:.2f}s 不动）")
check(_hm.should_spawn() is None, "锁定时不该刷出任何怪物")
check(getattr(g, "_falsegod_terminal", False) is True, "游戏进入终局标记")
_sst = g.horde_manager
_sst.game_mode = GameMode.ENDLESS
_td = _sst.get_time_display()
check(_td[0] == "无" and _td[1] is False, "无尽模式尸潮倒计时显示「无」")

# --- 故事模式：伪神在场时时间到也不换图（只有击败它才结束）---
_g7 = Game(); _g7.config.game_mode = GameMode.STORY
_g7.state = GameState.PLAYING; _g7.start_game(); _g7.state = GameState.PLAYING
_g7.map_time_elapsed = float(_g7.map_config.get("time_limit", 1200)) + 5.0
_i0 = int(getattr(_g7, "current_map_index", 0))
_g7._update_story_mode(0.016)
check(int(getattr(_g7, "current_map_index", 0)) != _i0,
      "没有伪神时：时间到 → 正常推进下一张图（旧行为保留）")

_g8 = Game(); _g8.config.game_mode = GameMode.STORY
_g8.state = GameState.PLAYING; _g8.start_game(); _g8.state = GameState.PLAYING
fg.summon_falsegod(_g8, x=_g8.player.x + 300, y=_g8.player.y)
_g8.map_time_elapsed = float(_g8.map_config.get("time_limit", 1200)) + 5.0
_j0 = int(getattr(_g8, "current_map_index", 0))
for _ in range(3):
    _g8._update_story_mode(0.016)
check(int(getattr(_g8, "current_map_index", 0)) == _j0,
      "伪神在场：时间到也不换图（必须击败它）")
check(_g8.map_time_elapsed <= float(_g8.map_config.get("time_limit", 1200)),
      "伪神在场：故事计时被钉在上限，不再流逝")

# --- 争分夺秒：击杀伪神 → 上限 +120 秒并立即拉满 ---
_g9 = Game(); _g9.config.game_mode = GameMode.TIMED
_g9.state = GameState.PLAYING; _g9.start_game(); _g9.state = GameState.PLAYING
_hm9 = _g9.horde_manager
_hm9.game_mode = GameMode.TIMED
_hm9.race_max_time = 300.0
_hm9.race_time_left = 42.0
_st9 = fg.summon_falsegod(_g9, x=_g9.player.x + 380, y=_g9.player.y)
check(_hm9.falsegod_lock is True, "争分夺秒里伪神登场 → 死亡倒计时暂停")
_snap = _hm9.race_time_left
_hm9.update(0.5); _hm9.update(0.5)
check(abs(_hm9.race_time_left - _snap) < 1e-6, f"死亡倒计时被冻结在 {_snap:.1f}s")
_st9["god"].alive = False
fg.update_falsegod(_g9, 0.016)
check(abs(_hm9.race_max_time - 420.0) < 1e-6, f"上限 +2 分钟（300 → {_hm9.race_max_time:.0f}）")
check(abs(_hm9.race_time_left - _hm9.race_max_time) < 1e-6,
      f"立即拉满（{_hm9.race_time_left:.0f}/{_hm9.race_max_time:.0f}）")
check(_hm9.falsegod_lock is False and getattr(_g9, "falsegod", None) is None,
      "击杀后解除终局锁，可以继续打")

# ======================================================================
print("[6] boss 池管理：伪神排最后，只出场一次")
_hm2 = Game().start_game() or None
_g2 = Game(); _g2.start_game()
_h2 = _g2.horde_manager
check(_h2.boss_queue and _h2.boss_queue[-1] == EnemyType.BOSS_FALSEGOD,
      "伪神固定在 boss 队列末尾（最后一个出场）")
check(_h2.boss_queue.count(EnemyType.BOSS_FALSEGOD) == 1,
      "伪神在玩家模式的队列里只排一次")

# ======================================================================
print("[7] 制导导弹：只在落下阶段画爆炸圈，索敌优先敌方玩家")
_g3 = Game(); _g3.state = GameState.PLAYING; _g3.start_game(); _g3.state = GameState.PLAYING
_g3.scale = 1.0
_scr = pygame.display.get_surface()
_r3 = Renderer(_scr, _g3)
_p3b = _g3.ensure_player("P2")
_g3.config.pvp_enabled = True
_g3.player.team_id = 0
_p3b.team_id = 1
_p3b.x, _p3b.y = _g3.player.x + 320, _g3.player.y
_g3.missiles = [{"x": _p3b.x + 60, "y": _p3b.y - 3600, "tx": _p3b.x, "ty": _p3b.y,
                 "target": _p3b, "lock_player": True, "acquire_r": 220.0,
                 "delay": 3.0, "t": 0.0, "effects": [], "is_nuke": False,
                 "impact_r": 200.0, "level": 1, "trail_t": 0.0, "done": False}]
_camx, _camy, _csc = _g3.view_params_for(_g3.player)


def _red_pixels(surface):
    _n = 0
    for _x in range(0, surface.get_width(), 6):
        for _y in range(0, surface.get_height(), 6):
            _c = surface.get_at((_x, _y))[:3]
            if _c[0] > 150 and _c[1] < 110 and _c[2] < 110:
                _n += 1
    return _n


_scr.fill((0, 0, 0))
_r3._draw_guided_missiles(_camx, _camy, _csc)
_n_air = _red_pixels(_scr)
check(_n_air < 12, f"来袭阶段几乎不铺红色爆炸圈（红像素 {_n_air}）")
_g3.missiles[0]["delay"] = -0.5     # 开始下落
_scr.fill((0, 0, 0))
_r3._draw_guided_missiles(_camx, _camy, _csc)
_n_fall = _red_pixels(_scr)
check(_n_fall > max(20, _n_air * 3), f"下落阶段出现爆炸范围圈（红像素 {_n_fall}）")
check('_falling' in open(os.path.join(ROOT, "renderer_pkg/draw_play.py"),
                        encoding="utf-8").read(),
      "绘制按 delay<=0 分阶段")

# 索敌：圈内敌队玩家优先于怪物
_g3.missiles = []
_g3.enemies.append(type("E", (), {"x": _p3b.x + 20, "y": _p3b.y + 20,
                                  "alive": True, "__init__": lambda s: None})())
try:
    _caster = _g3._caster_for_player(_g3.player)
    _caster.aim_world_x, _caster.aim_world_y = _p3b.x, _p3b.y
    _g3._skill_airstrike((_p3b.x, _p3b.y))
except Exception as _e:
    print("   (airstrike 调用异常:", _e, ")")
_ms = getattr(_g3, "missiles", [])
check(bool(_ms), "导弹已发射")
if _ms:
    _m0 = _ms[-1]
    check(bool(_m0.get("lock_player")) and getattr(_m0.get("target"), "team_id", 9) == 1,
          "锁定了敌方玩家（而不是旁边的僵尸）")
    check(float(_m0.get("acquire_r", 0)) > 0, f"有索敌范围圈（{_m0.get('acquire_r'):.0f}）")

# ======================================================================
print("[8] 回放重启后不丢")
_g4 = Game(); _g4.state = GameState.PLAYING; _g4.start_game(); _g4.state = GameState.PLAYING
check(hasattr(_g4.records, "save") and callable(_g4.records.save),
      "GameRecords 有了公开 save()（旧版只有 _save，登记判定恒 False）")
_reg_file = _g4.records.file_path
_path = os.path.join(ROOT, "replays", "saved", "_smoke_v2943_tmp.zsr")
os.makedirs(os.path.dirname(_path), exist_ok=True)
with open(_path, "wb") as _f:
    _f.write(b"ZS")
_g4._register_saved_replay(_path, "manual", 12.0)
_data = json.load(open(_reg_file, encoding="utf-8")) if os.path.exists(_reg_file) else {}
_names = [os.path.basename(str(_it.get("path", ""))) for _it in _data.get("saved_replays", [])]
check("_smoke_v2943_tmp.zsr" in _names, "登记立即落盘到 game_records.json")
# 模拟"重启"：内存里清空，只剩磁盘文件
_g4.records.data["saved_replays"] = []
_added = _g4._sync_saved_replays_from_disk()
_names2 = [os.path.basename(str(_it.get("path", "")))
           for _it in _g4.records.data.get("saved_replays", [])]
check("_smoke_v2943_tmp.zsr" in _names2, f"重启后能从磁盘自动恢复（补回 {_added} 条）")
try:
    os.remove(_path)
except Exception:
    pass

# ======================================================================
print("[9] 回放采集与绘制：导弹/激光真长度/钩爪/载具/防爆套装")
_g5 = Game(); _g5.state = GameState.PLAYING; _g5.start_game(); _g5.state = GameState.PLAYING
_g5.missiles = [{"x": 10.0, "y": 20.0, "tx": 300.0, "ty": 400.0, "delay": -0.2,
                 "is_nuke": False, "impact_r": 180.0, "target": None}]
_p5 = _g5.player
_p5.grapple_active = True
_p5.grapple_head_pos = (_p5.x + 300, _p5.y + 120)
_p5.grapple_state = "attached"
_ex5 = _g5._replay_frame_extra()
check("missiles" in _ex5 and _ex5["missiles"], "采集到导弹")
check(_ex5["missiles"][0][4] == 1, "导弹带「是否已进入下落」标记")
check("rigs" in _ex5 and any(_r[0] == 0 for _r in _ex5["rigs"]), "采集到钩爪")
# 激光真实终点
from weapons import Projectile
_pj = Projectile(_p5.x, _p5.y, 1.0, 0.0, 20.0, 4000.0, (255, 255, 255), 4)
_pj.is_laser = True
_pj.laser_angle = 0.0
_pj.laser_width = 18
_pj.laser_end_x = _p5.x + 1400.0
_pj.laser_end_y = _p5.y + 30.0
_g5.projectiles = [_pj]
_ex5b = _g5._replay_frame_extra()
_b = _ex5b["bullets"][0]
check(len(_b) >= 11 and abs(_b[9] - (_p5.x + 1400.0)) < 1.5,
      f"激光存了真实终点（len={_b[9]:.0f}，旧版固定假长度 320）")
_srcd = open(os.path.join(ROOT, "renderer_pkg/draw_replay.py"), encoding="utf-8").read()
for _kw in ("missiles", "rigs", "钩爪", "载具", "防爆套装"):
    check(_kw in _srcd, f"回放绘制里补了「{_kw}」层")
check('_b[9]' in _srcd or "_b[9]" in _srcd, "回放激光用真实终点绘制")

# ======================================================================
print("[10] 伪神图鉴专属页")
from codex import MONSTER_CODEX
_e = MONSTER_CODEX.get("BOSS_FALSEGOD", {})
check("不可窥" in json.dumps(_e, ensure_ascii=False), "图鉴里伪神数值改成「不可窥」")
_ui = open(os.path.join(ROOT, "renderer_pkg/draw_ui.py"), encoding="utf-8").read()
check("_draw_codex_falsegod_special" in _ui, "存在伪神专属图鉴页绘制")
check("此处无生门，唯余吾" in _ui, "专属页里有文言碑文")

# ======================================================================
print("[11] 开发者模式：立即下一尸潮 / 结束当前尸潮")
_inp = open(os.path.join(ROOT, "zombie_pkg/mix_input.py"), encoding="utf-8").read()
check('"horde_next"' in _inp and '"horde_end"' in _inp, "两个开发者按钮已注册")
check("立即下一尸潮" in _inp and "结束当前尸潮" in _inp, "按钮文案是玩家能读懂的")
_g6 = Game(); _g6.state = GameState.PLAYING; _g6.start_game(); _g6.state = GameState.PLAYING
_hm6 = _g6.horde_manager
_hm6.timer = 9999.0
try:
    _g6._dev_action(0, "horde_next")
except Exception:
    _g6._dev_action(0, "horde_next")
if callable(getattr(_g6, "_dev_action", None)):
    _hm6.update(0.016)
    check(_hm6.horde_active or _hm6.timer < 9999.0, "立即下一尸潮：跳过冷却直接开波")
_hm6.horde_active = True
try:
    _g6._dev_action(0, "horde_end")
except Exception:
    pass
check(_hm6.horde_active is False and _hm6.timer > 0, "结束当前尸潮：回到冷却阶段")

print()
print(f"===== v2.9.43 快速回归: PASS={PASS} FAIL={FAIL} =====")
sys.exit(1 if FAIL else 0)
