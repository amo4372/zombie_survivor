# v2.9.36 更新日志

## Android 实机崩溃修复
- 修复 `entities_pkg/enemy.py` 几何体绘制 `ValueError: invalid color argument`：敌人颜色/透明度强制归一化为 0~255 的整数 RGB，list、`pygame.Color`、字符串、越界通道值都能安全回退。
- 半透明幻影改为先画 RGB 再用 `Surface.set_alpha`，不再把 RGBA 元组直接交给 `pygame.draw.circle`（pygame 2.5.0/部分 Android 构建会拒绝）。

## P2 近战修复
- 修复多人模式 P2 拿刀/球棒/镰刀无法攻击：近战武器 `weapon.fire()` 只设置 `melee_attack_triggered` 并返回空投射物，P2 分支此前从不消费该标记，等于完全没有伤害。
- 新增 P2 独立近战扇形结算 `_p2_melee_strike`：按 P2 自己的伤害倍率、近战技能、狂暴、连击、匕首暴击、球棒击退结算僵尸，并支持 PvP 砍敌方玩家且不误伤自己。
- 复用剑气视觉系统，`owner=P2`，不抢占 P1 的全局挥砍状态。

## 验证
- 新增 `tests/smoke_v2936.py`（9 项）：越界/字符串颜色绘制、半透明幻影、P2 近战对僵尸/PvP/自身、近战触发消费。
- 既有 v2.9.35 22/22、v2.9.34 26/26、v2.9.33 32/32、v2.9.32 33/33、v2.9.22 45/45、v2.8.0 44/44、v252 42/42、v255 35/35。
- 主冒烟通过。
