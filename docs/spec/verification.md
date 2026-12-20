# 工程验收

在仓库根目录执行。运行时版本见 [mise.toml](../../mise.toml)，依赖版本由各模块的锁文件决定。

```sh
mise install
mise run dev
mise run check
```

| 任务 | 验证范围 |
| --- | --- |
| dev | 按锁文件同步三个 Python 项目并安装 Studio 依赖 |
| check-tmp | 临时目录非空或被重定向时停止，不清除已有工作 |
| lint | 三份 Schema、各期分镜、存在的对齐数据、时间轴和形象脚本语法 |
| test | 雷达、音频和分发的 pytest 测试及 Studio TypeScript 类型检查 |
| build | 实际构建三个 wheel、编译 Studio 脚本，结束后移除本轮验证产物 |
| check | 先检查临时目录，顺序执行 lint、test、build，再确认无临时残留 |

[CI](../../.github/workflows/ci.yml) 在 Windows 上调用相同入口。依赖安装需要网络或已有缓存。门禁不触发信源抓取、音频模型下载、出片或发布。

## 需要素材时

原声、录屏视频、`aligned/` 和 `dist/` 被 Git 忽略。新机器要先核实原素材是否可用。查看本地成片用 [EP01 验收](ep01.md)，勿直接重跑渲染覆盖现有结果。

- `mise run radar:dry-run` 仍会访问公开信源，并在临时目录生成简报。
- `mise run audio:align -- --episode ep01-no-need-learn-git` 需要原声和模型，会更新对齐产物。
- `mise run studio:render -- --episode ep01-no-need-learn-git` 需要可用的媒体工具和素材，会重写该期的成片与套图。
- `mise run publish -- --episode ep01-no-need-learn-git --dry-run` 仅用于明确要求的分发演练。执行上传需另行授权。

特定应用的临时产物先确认归属，验收后只清理本次生成的内容。
