# 图片生成与图片理解 Skill

为缺少多模态能力的 AI Agent 提供图像工具工作流。它通过外部 OpenAI-compatible API 完成图片生成、图片编辑、多图合成和图片理解，让 Agent 能处理生图、改图、参考图组合、电商设计分析、网站设计分析和反推提示词等任务。

## 能力

- 文生图，默认将结果下载到本地 `outputs/images/`
- 单图编辑与最多 16 张图片的多图合成
- 图片来源支持本地路径、URL、Data URI 与 Base64
- 使用 OpenAI 或 Qwen 视觉模型进行图片理解
- 提供电商设计、网站设计、反推提示词和通用视觉分析任务模板

## 安装

将 [`skills/work-with-images`](skills/work-with-images) 复制到目标项目：

```text
你的项目/.agents/skills/work-with-images/
```

Codex 会自动发现该目录中的 Skill；其他支持 Agent Skills 的工具请放到各自的项目级 Skill 目录。

## 配置

生图和编辑需要设置网关密钥：

```powershell
$env:IMAGE_GEN_API_KEY = "your-api-key"
```

图片理解需另外配置 OpenAI 或 Qwen 的视觉模型密钥和模型名。完整变量说明见 [`providers.md`](skills/work-with-images/references/providers.md)。不要将任何真实密钥写入仓库。

## 使用

配置完成后，直接向 Agent 描述任务即可，例如：

- “生成一张卡通风格的割草游戏背景图”
- “参考图片 1 的人物和图片 2 的场景合成一张图”
- “分析这张电商主图的视觉层级，并给出优化建议”
- “反推这张图片的生图提示词”

首次生图时，Skill 会读取实时模型列表并让用户选择模型；同一对话会沿用该选择，直到用户要求更换。
