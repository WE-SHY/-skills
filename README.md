# 潜力分镜导演 3.0

潜力分镜导演（`qianli`）是一套 Codex Skill。它把小说片段、剧本、短剧文案或参考图转成可逐段复制的中文视频分镜，默认采用即梦 2.0 提示词格式。你可以直接在对话里贴素材，也可以用仓库里的 Python 脚本校验和导出已有分镜工程。

## 能做什么

| 功能 | 交付内容 |
| --- | --- |
| 剧本转分镜 | 每段给出场景、景别、机位或运镜、镜长及可见表演。根据台词、动作和反应定时，按镜号在段末标注打斗与音效。 |
| 保留原话与核对对白 | 按原文保留说话人、对白、内心独白（OS）和旁白。长句可跨镜衔接。提供独立原文后，可用脚本复核台词文字与顺序。 |
| 连载场记与局部返修 | 接续上一场的人物、服装、站位、道具归属和已知信息。可保存 `场记.json`，供下一场复用。 |
| 45 秒直出 | 明确提出「45 秒直出」时，交付一条从 0.0 到 45.0 秒的完整多镜提示词。只指定总长 45 秒时，沿用普通分段。 |
| 导出与生成计划 | 可交付完整分镜 TXT、逐段可复制的 HTML 分镜台，以及按本地平台时长预设编排的生成计划。也支持静帧描述、导演执行表和特定平台分轨。 |

普通分镜每段最多 15 秒，发声原文合计最多 30 个发音字。Skill 产出提示词、分镜文件和生成计划，视频生成在对应平台单独完成。

## 安装到 Codex

### 1. 获取稳定版

```bash
git clone --branch v3.0.0 https://github.com/WE-SHY/-skills.git qianli-skills
```

也可[下载 v3.0.0 ZIP](https://github.com/WE-SHY/-skills/archive/refs/tags/v3.0.0.zip)，解压后将目录重命名为 `qianli-skills`。

### 2. 复制整个 `qianli` 目录

从 `qianli-skills` 的上一级目录执行。以下命令安装到用户级目录，供不同项目共用。只在某个项目启用时，把 `qianli` 复制到该项目的 `.agents/skills/` 目录。目标目录里已有 `qianli` 时，先按下方步骤备份旧版。

**Windows（PowerShell）**

```powershell
$skillRoot = Join-Path $HOME '.agents/skills'
New-Item -ItemType Directory -Path $skillRoot -Force | Out-Null
Copy-Item -LiteralPath './qianli-skills/qianli' -Destination $skillRoot -Recurse
```

**macOS / Linux**

```bash
mkdir -p "$HOME/.agents/skills"
cp -R ./qianli-skills/qianli "$HOME/.agents/skills/"
```

安装后应能找到 `~/.agents/skills/qianli/SKILL.md`，同级保留 `references/`、`scripts/` 和 `assets/`。在 Codex 的 Skill 选择器中选择 `qianli`。在 CLI 或 IDE 扩展中，也可用 `$qianli` 显式调用。如果列表没有更新，重启 Codex 后再查找。[Codex 官方 Skill 安装说明](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

### 升级与回滚

1. 从[版本发布页](https://github.com/WE-SHY/-skills/releases)下载要安装的版本，解压到新目录。确认其中有 `qianli/SKILL.md`。如果用 Git 管理本地副本，先获取标签，再切换到选定的版本。例如在 `qianli-skills` 目录内运行 `git fetch --tags` 和 `git switch --detach v3.0.0`。
2. 把已安装的 `qianli` 整个目录移到 `~/.qianli-backups/` 下的一个新备份目录中。用户级安装可以使用下方命令。若安装在项目里，移动该项目 `.agents/skills/` 内的副本。
3. 按上面的安装步骤复制新版 `qianli`。然后在 Codex 里用 `$qianli` 试跑一个示例。

**Windows（PowerShell）**

```powershell
$installed = Join-Path $HOME '.agents/skills/qianli'
$backup = Join-Path $HOME ('.qianli-backups/' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $backup -Force -ErrorAction Stop | Out-Null
Move-Item -LiteralPath $installed -Destination $backup -ErrorAction Stop
```

**macOS / Linux**

```bash
mkdir -p "$HOME/.qianli-backups" &&
backup="$(mktemp -d "$HOME/.qianli-backups/qianli-XXXXXXXX")" &&
mv "$HOME/.agents/skills/qianli" "$backup/"
```

需要回滚时，把当前的 `qianli` 移到另一个备份目录，再把旧备份里的 `qianli` 整个目录移回原安装位置。

## 使用示例

### 把一场戏转成竖屏分镜

```text
$qianli 把下面这场戏转成 9:16 真人短剧的即梦 2.0 分镜。
逐字保留对白。按表演定镜长，把钥匙落地的响声标在对应分镜末尾。

夜，楼梯间。林岚从门缝下看见一把钥匙滑落到台阶上。
门内的人说：“先别开灯。”
她的手停在开关前。
```

### 查看一段实际输出

下面是用 `board.py` 导出[《半步》示例工程](qianli/assets/duel.json)得到的第 1 段。全稿共 5 段、20.4 秒。

```text
分镜1：（共3.8秒）
场景：傍晚，旧武馆。西窗的斜光横过木地板。阿遥在画左，师父在画右，两人各用右手持一柄木剑。
镜号1：【双人中景·侧拍｜1.2秒】师父把右脚往前一送，鞋尖恰好抵住地板上的白线；
镜号2：【近景·轻抬｜2.6秒】阿遥握紧剑柄，目光从鞋尖移到师父脸上。阿遥试探着问：“师父，我能下山了吗？”
音效：镜号1 布鞋在木地板上轻擦一下，停在线边。
```

### 做一条 45 秒直出稿

```text
$qianli 根据我附上的剧本做 45 秒直出。
交一条从 0.0 秒到 45.0 秒的多镜提示词，保留原话和各小节的音效定位。
```

### 续做下一集

```text
$qianli 根据附件中的第二集剧本继续做 9:16 分镜。
以第一集的场记.json 为准，接上末镜的站位和道具归属。
导出完整分镜 TXT、分镜台 HTML 和更新后的场记。
```

## 本地校验和导出

在克隆后的 `qianli-skills/qianli` 目录运行。`board.py` 读取仓库里同样结构的 JSON 分镜工程，Python 3.9 或以上即可运行，无需安装第三方包。macOS / Linux 可将 `python` 换成 `python3`。

```bash
python -B scripts/board.py assets/duel.json --out ../out-duel
python -B scripts/board.py assets/station.json --source assets/station.txt --group "Seedance 2.0" --review --out ../out-station
python -B scripts/board.py assets/direct45.json --out ../out-direct45
```

| 示例 | 生成的主要文件 |
| --- | --- |
| [《半步》](qianli/assets/duel.json) | `完整分镜.txt`、`分镜台.html` 和逐段 TXT。 |
| [候车室](qianli/assets/station.json) | 常规分镜文件、`复核.md`、`生成计划.md`、分组后的提示词及 `场记.json`。 |
| [45 秒直出《收拳》](qianli/assets/direct45.json) | `45秒直出.txt`、`分镜台.html`。 |

双击 `分镜台.html` 可在浏览器查看和复制提示词。`--out` 需要一个尚未存在的输出目录。省略 `--out` 可只做校验或试算。本地生成计划使用仓库内置时长预设，提交前以视频平台入口显示的限制为准。

## 自动测试

推送到 `main` 或向 `main` 发起拉取请求时，GitHub Actions 会在 Windows 和 Linux 上运行 12 项自测，覆盖普通分镜、45 秒直出、原文核对、跨集场记和文件导出。[查看测试记录](https://github.com/WE-SHY/-skills/actions/workflows/self-test.yml)

在 `qianli` 目录运行同一套测试。

```bash
python -B scripts/selftest.py
```

## 仓库导览

- [Skill 入口](qianli/SKILL.md)
- [文件格式与导出参数](qianli/references/files.md)
- [生成分段与原文复核](qianli/references/delivery.md)
- [跨集场记与多图参考](qianli/references/continuity.md)
- [45 秒直出规则](qianli/references/direct45.md)
