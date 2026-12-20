# 模块边界与数据契约

## 从选题到回看

| 阶段 | 输入与输出 | 代码入口 |
| --- | --- | --- |
| 雷达 | 读取 [信源配置](../../apps/radar/sources.yaml)，采集、去重、评估信息差，输出 JSON 候选与 Markdown 简报 | [radar/cli.py](../../apps/radar/src/radar/cli.py) |
| 选题与分镜 | 人工确定选题，每期独立维护标题、平台文案、节拍和竖版取舍 | [首期分镜](../../episodes/ep01-no-need-learn-git/storyboard.json) |
| 音频 | 读取分镜与原始干声，通过识别、废片筛除和静音压缩生成清理后音频、词级时间及节拍区间 | [audio_align/cli.py](../../apps/audio-align/src/audio_align/cli.py) |
| 制作 | 组合页载入时间数据和品牌资源，时间轴驱动动效。按横竖视口导出视频，单独排版图文，并写入本期 dist/meta.json | [render-all.ts](../../apps/studio/scripts/render-all.ts)、[图文渲染器](../../apps/studio/scripts/render-xhs-cards.ts) |
| 分发与复盘 | 从成品清单构建 B 站配置与其他平台的草稿计划。指标录入 SQLite 后再聚合 | [publisher.py](../../apps/distributor/src/distributor/publisher.py)、[analytics.py](../../apps/distributor/src/distributor/analytics.py) |

选题到分镜之间需要编辑判断。生成投递计划不会证明草稿已送达，成片导出也不代表已发布。

## 改动边界

- 结构字段以 [选题](../../schemas/topic_brief.schema.json)、[分镜](../../schemas/storyboard.schema.json)、[对齐](../../schemas/alignment.schema.json) 三份 Schema 为准。更改前核对上下游和现有期数。
- 每期的 `storyboard.json`、`composition.html`、`timeline.js` 与录屏脚本属于可版本化输入。共享形象控制和样式在 [brand](../../apps/studio/brand/)。
- 动效按音频时间定位。保持暂停态主时间轴注册，避免系统时钟、随机值、自行播放和 CSS 关键帧导致逐帧渲染不一致。参考 [确定性校验](../../apps/studio/scripts/lint-composition.ts)。
- 画面方案以[最新创作决策](../../.agents/notes/ep01-direction.md)为准。调整文案、配音或节拍后，重新核对分镜、对齐和两个平台的裁切点。
