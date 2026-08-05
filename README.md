# 图片生成与图片理解 Skill

为缺少多模态能力的 AI Agent 提供图像工具工作流。它通过外部 OpenAI-compatible API 完成图片生成、图片编辑、多图合成和图片理解，让 Agent 能处理生图、改图、参考图组合、电商设计分析、网站设计分析和反推提示词等任务。

## 能力

- 文生图，默认将结果下载到本地 `outputs/images/`
- 单图编辑与最多 16 张图片的多图合成，支持基于上一次输出的连续修改
- 图片来源支持本地路径、URL、Data URI 与 Base64
- 使用任意 OpenAI-compatible 视觉模型进行图片理解（内置 OpenAI / Qwen / 复用生图网关三种预设）
- 提供电商设计、网站设计、反推提示词和通用视觉分析任务模板
- `doctor` 自检命令，`--extra` 透传网关私有参数，本地体积上限拦截超大图片

## 安装

将 [`skills/work-with-images`](skills/work-with-images) 复制到目标项目的 Skill 目录：

```text
你的项目/.claude/skills/work-with-images/     # Claude Code
你的项目/.agents/skills/work-with-images/     # Codex
```

Skill 内的命令使用 `SKILL_DIR` 表示安装位置，不绑定任何固定目录，放在上述任一路径都能正常工作。

## 配置

生图和编辑需要设置网关密钥：

```powershell
$env:IMAGE_GEN_API_KEY = "your-api-key"
```

图片理解需要一个视觉模型。如果生图网关本身提供视觉模型，直接复用同一把密钥：

```powershell
$env:IMAGE_VISION_PROVIDER = "gateway"
$env:IMAGE_VISION_MODEL = "your-vision-model"
```

也可以指向独立的 OpenAI / Qwen / 自建端点，完整变量说明见 [`providers.md`](skills/work-with-images/references/providers.md)。配置是否生效可以随时自检：

```powershell
python skills/work-with-images/scripts/image_tool.py doctor
```

该命令只输出变量是否已设置，不会打印任何密钥值。不要将真实密钥写入仓库。

## 使用

配置完成后，直接向 Agent 描述任务即可，例如：

- “生成一张卡通风格的割草游戏背景图”
- “参考图片 1 的人物和图片 2 的场景合成一张图”
- “刚才那张再把光线调暖一点”
- “分析这张电商主图的视觉层级，并给出优化建议”
- “反推这张图片的生图提示词”

首次生图时，Skill 会读取实时模型列表并让用户选择模型；同一对话会沿用该选择，直到用户要求更换。图片理解默认以纯文本返回分析结果，并跟随请求语言作答。
