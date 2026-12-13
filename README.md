# Live2D VTuber Pro Pipeline & Native `.moc3` Open-Source Models

> 端到端 AI 原生透明底拆层 + 53/54 层商业级装配 + **免开 Cubism Editor 纯 Python 编译原生 `.moc3`（VTube Studio 直导可用）** + 跨 Agent Skill（支持 Antigravity / Factory / Claude Code / Codex）。

所有 `.moc3` 模型均已通过 **官方 Live2D Cubism Core 内核**（9 姿态实时 WebGL2 渲染 + 蒙版/变形器/零倒置校验，`0 errors`）与 **VTube Studio 样例规范参数交叉审核**。

---

## 免费开源模型展示（直接拖入 VTube Studio 即可开播）

### 1. 瑶瑶 · 冰蓝星穹公主（54 层 Pro / 57 原生渲染网格）
- **模型目录**：[`models/yaoyao_vts_model/`](./models/yaoyao_vts_model/)（含 `yaoyao.moc3`、`texture_00.png`、`yaoyao.model3.json`、`yaoyao.physics3.json`、`yaoyao.cdi3.json`、`yaoyao.vtube.json`、10 套表情 `.exp3.json`、`icon.png`）
- **完整包下载**（含 VTS 模型 + 离线单文件 HTML + 54 层 Cubism PSD + 10 秒 MP4）：
  - **百度网盘（永久有效）**：https://pan.baidu.com/s/1h44xslJVrNWdXruwhxyYHQ （提取码：`cmtc`）
  - **GitHub Release**：[v1.0.0](../../releases/latest)
- **官方 Live2D Cubism Core 9 姿态实拍验证**：

![Yaoyao Official Cubism Core 9-Pose Verification](./assets/yaoyao_official_cubism_core_9poses.png)

---

### 2. 墨璃星夜 · 黑长直少女（53 层 Pro / 56 原生渲染网格）
- **模型目录**：[`models/moli_xingye_vts_model/`](./models/moli_xingye_vts_model/)（含 `moli_xingye.moc3`、`texture_00.png`、`moli_xingye.model3.json`、`moli_xingye.physics3.json`、`moli_xingye.cdi3.json`、`moli_xingye.vtube.json`、10 套表情 `.exp3.json`、`icon.png`）
- **完整包下载**（含 VTS 模型 + 离线单文件 HTML + 53 层 Cubism PSD + 10 秒 MP4）：
  - **百度网盘（永久有效）**：https://pan.baidu.com/s/1UaP_PRv7olvfSLhAvUPJvQ （提取码：`xhvn`）
  - **GitHub Release**：[v1.0.0](../../releases/latest)
- **官方 Live2D Cubism Core 9 姿态实拍验证**：

![Moli Xingye Official Cubism Core 9-Pose Verification](./assets/moli_official_cubism_core_9poses.png)

---

## VTube Studio 30 秒快速导入方法

1. 从本仓库 `models/` 或 [Releases](../../releases/latest) 下载对应模型文件夹（`yaoyao_vts_model` 或 `moli_xingye_vts_model`）。
2. 打开 **VTube Studio** → 点击左侧人物图标 → **导入你自己的模型** → **打开文件夹**（路径一般为 `Steam/steamapps/common/VTube Studio/VTube Studio_Data/StreamingAssets/Live2DModels/`）。
3. 将模型文件夹粘贴进去，回到 VTube Studio 点击刷新即可直接加载开播！
4. **内置热键（已绑定在 `.vtube.json`）**：
   - `F1` 默认微笑 · `F2` 开心眯眼笑 · `F3` 俏皮 Wink · `F4` 星星眼 · `F5` 害羞樱桃嘴
   - `F6` 惊讶 O 嘴 · `F7` 傲娇鼓腮 · `F8` 委屈泪眼 · `F9` 歪头喵喵 `:3` · `F10` 高冷模式 · `N0` 清除全部表情

---

## 核心技术亮点

- **Google Gemini Nano Banana 3 原生 RGBA 透明底流水线**：直接输出 4 通道 `alpha=0` 透明立绘与 18 项空间锁定拆层（`3:4` 全身防裁切 + `1:1` 头部 `2.72×` 超分裁切 + 3×3 九款手绘萌系口型）。
- **四拆睫毛 + 解析统一眼睑曲线**：将上睫毛、外眼角垂睫毛、双眼皮褶与下睫毛外科级拆分，实现 `open=1.0 → 0.0` 全程**零贴图切换跳变、零外眼角挤压**的丝滑闭眼与弯月笑眼。
- **±30° 大角度立体转头 & 椭圆眼球校准**：统一眼眶 3D 锚点、3D 透视上唇锚定连续张嘴、重力垂坠长后发与耳坠、防三白眼椭圆眼球凝视（下看上睑自动跟随）、Furinaaa 风格 Q 弹脸颊物理。
- **免开 Cubism Editor 纯 Python 编译原生 `.moc3`**：基于 MIT 开源 `py-moc3`（含 `SECTION_LAYOUT` 修正与 `dilate_color` 4096 防黑边扩色图集），直接编译 Cubism v3.03 原生模型并通过官方 `Live2DCubismCore` 实拍验证。
- **跨 AI Agent 可复用 Skill**：[`skill/live2d-vtuber-rig-pipeline/`](./skill/live2d-vtuber-rig-pipeline/) 可直接复制到 `.claude/skills/`、`.factory/skills/`、`.codex/skills/` 或 `.gemini/config/skills/` 使用。

---

## 开源协议与致谢

- 本仓库代码、文档与 AI 生成模型资产按 **MIT License** 开源，欢迎自由学习、二次创作与直播使用。
- 致谢 MIT 开源项目 [`py-moc3`](https://github.com/MinaRyu/py-moc3) 与 [`bellisji233/live2d-halfbody-skill`](https://github.com/bellisji233/live2d-halfbody-skill) 提供的原生 `.moc3` 序列化结构参考与 `dilate_color` 扩色思路。
