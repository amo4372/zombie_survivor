"""A-150「猎钩」——敌国 150 号特种变异体的行为决策（v2.16.2）

设定：铁砧公约第 150 号人体强化实验体，人类出身，被注入过变异血清，
保留了士兵的战术素养（会点射、会拉开距离），又获得了变异体的爆发力
（钩爪牵引 + 贴脸连招）。远近通吃，是真正意义上的"人形 Boss"。

设计原则：
* 所有招式都有可读前摇/预警，不用"必中不可躲"的伤害；
* 近战（连招/处决）与远程（点射/钩爪）都按距离+玩家状态打分，
  玩家贴脸会被连招惩罚，拉开距离会被钩爪抓回来，中距离会被点射；
* 二阶段（血量 40% 以下）提速、缩 CD，钩爪变成"双钩"。

本模块只做「决策」，具体伤害/表演由 zombie_pkg/mix_a150.py 结算。
"""
import math
import random

# ---- 招式冷却（秒）----
CD_GRAPPLE = 8.2
CD_COMBO = 4.0
CD_DASH = 5.4
CD_SHOT = 1.85
CD_EXEC = 13.0

# 二阶段倍率
P2_SPEED = 1.18
P2_CD = 0.78


def _st(enemy, name, default):
    v = getattr(enemy, name, None)
    if v is None:
        setattr(enemy, name, default)
        return default
    return v


def _cd(enemy, name, dt):
    v = float(getattr(enemy, name, 0.0) or 0.0) - float(dt)
    if v < 0:
        v = 0.0
    setattr(enemy, name, v)
    return v


def a150_behavior(enemy, dt, player_x, player_y, dist, player, hp_ratio, can_execution):
    """返回 None / "a150_grapple" / "a150_combo" / "a150_shot" / "a150_execution"

    冲刺直接写 enemy.is_dashing（由 Enemy.update 的通用冲刺分支推进）。
    """
    _st(enemy, "a150_grapple_cd", 2.2)
    _st(enemy, "a150_combo_cd", 1.0)
    _st(enemy, "a150_dash_cd", 2.4)
    _st(enemy, "a150_shot_cd", 1.2)
    _st(enemy, "a150_exec_cd", CD_EXEC * 0.5)
    _st(enemy, "a150_strafe", 1.0)
    _st(enemy, "a150_strafe_dir", 1.0)

    _cd(enemy, "a150_grapple_cd", dt)
    _cd(enemy, "a150_combo_cd", dt)
    _cd(enemy, "a150_dash_cd", dt)
    _cd(enemy, "a150_shot_cd", dt)
    _cd(enemy, "a150_exec_cd", dt)

    phase2 = hp_ratio <= 0.40
    enemy.a150_phase2 = phase2
    _cdm = P2_CD if phase2 else 1.0

    def _s(v):
        return float(v) * (P2_SPEED if phase2 else 1.0)

    # ---- 冲刺中：交给通用冲刺分支 ----
    if getattr(enemy, "is_dashing", False):
        return None

    pick, _score = enemy._utility_pick([
        # 贴脸连招：距离近、冷却好
        ("combo", lambda: (74 if (dist < 150 and enemy.a150_combo_cd <= 0) else 0)),
        # 钩爪：中远距离把人拽回来（二阶段更容易触发）
        # v2.16.4：钩爪射程大幅拉远（680 → 1080），边缘玩家也会被勾回来
        ("grapple", lambda: (72 if (dist > 185 and dist < 1080 and enemy.a150_grapple_cd <= 0) else 0)),
        # 处决：残血玩家 + 距离合适
        ("execution", lambda: (70 if (can_execution and dist < 210 and enemy.a150_exec_cd <= 0) else 0)),
        # 突进：中距离切入
        ("dash", lambda: (60 if (dist > 165 and dist < 520 and enemy.a150_dash_cd <= 0) else 0)),
        # 点射：拉开距离时的压制
        ("shot", lambda: (48 if (dist > 210 and enemy.a150_shot_cd <= 0) else 0)),
        ("move", lambda: 26),
    ])

    if pick == "combo":
        enemy.a150_combo_cd = CD_COMBO * _cdm
        enemy.skill_windup = 0.30
        return "a150_combo"

    if pick == "grapple":
        enemy.a150_grapple_cd = CD_GRAPPLE * _cdm
        enemy.skill_windup = 0.36
        return "a150_grapple"

    if pick == "execution":
        enemy.a150_exec_cd = CD_EXEC
        enemy.skill_windup = 0.55
        return "a150_execution"

    if pick == "dash":
        enemy.a150_dash_cd = CD_DASH * _cdm
        enemy.is_dashing = True
        enemy.dash_target_x = player_x
        enemy.dash_target_y = player_y
        enemy.dash_speed = _s(11.0)
        enemy.dash_timer = 0.36
        return None

    if pick == "shot":
        enemy.a150_shot_cd = CD_SHOT * _cdm
        enemy.skill_windup = 0.18
        return "a150_shot"

    # ---- 无招式：走位。保持 170~260 的中距离，并沿切向横移躲弹 ----
    _spd = _s(float(getattr(enemy, "speed", 1.7) or 1.7)) * float(getattr(enemy, "_buff_speed_mult", 1.0) or 1.0)
    _pref = 205.0 if not phase2 else 150.0
    _rad = math.atan2(player_y - enemy.y, player_x - enemy.x)
    if dist > _pref + 40:
        _mx, _my = math.cos(_rad), math.sin(_rad)
    elif dist < _pref - 40:
        _mx, _my = -math.cos(_rad), -math.sin(_rad)
    else:
        _mx, _my = 0.0, 0.0
    enemy.a150_strafe = float(enemy.a150_strafe) - float(dt)
    if enemy.a150_strafe <= 0:
        enemy.a150_strafe = random.uniform(0.9, 2.1)
        enemy.a150_strafe_dir = 1.0 if random.random() < 0.5 else -1.0
    _tang = _rad + math.pi / 2 * float(enemy.a150_strafe_dir)
    _mx += math.cos(_tang) * 0.75
    _my += math.sin(_tang) * 0.75
    _m = math.hypot(_mx, _my)
    if _m > 0.01:
        enemy.x += (_mx / _m) * _spd * dt * 60
        enemy.y += (_my / _m) * _spd * dt * 60
    return None
