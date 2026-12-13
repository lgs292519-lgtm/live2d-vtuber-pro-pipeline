---
name: live2d-vtuber-rig-pipeline
description: >-
  端到端生成、拆层、装配、测试并交付旗舰级 54 层 Live2D VTuber 2.5D 虚拟主播皮套的完整生产流水线（Google Gemini Nano Banana 3 原生透明底立绘 → 空间锁定 18 项原生 RGBA 拆层与 9 款手绘萌系口型 → 四拆睫毛零跳变闭眼 + 椭圆眼球凝视 + 脸颊 Q 弹物理 + 18 秒自然自动演绎 WebGL2 实时引擎 + 官方 VTS WebSocket 面捕 → Playwright 11 图集与原生 .moc3 二进制反解析自动化验收 + 独立 QA 审查 → 零服务器双击直开单文件 HTML + 免开 Cubism Editor 原生 .moc3 VTube Studio 接入包 + 54 层 PSD + MP4 演示 + 鸿蒙手机双通道同步）。当用户要求制作 Live2D 虚拟主播立绘、调用 Google Banana 3 做原生透明底拆层、参考图片/设定制作同人物 Live2D 皮套、优化转头/闭眼/眼球/口型、免 Cubism 编译 .moc3 接入 VTube Studio (VTS) 或同步手机时使用。
---

# Live2D VTuber 旗舰皮套全流程生产线 (`live2d-vtuber-rig-pipeline`)

本 Skill 沉淀了经多轮独立 QA 验收 **`PASS · 9.6–9.7 / 10`**（闭眼 **`9.9/10`**、人物还原 **`9.8/10`**、9 口型 **`9.6/10`**、大角度 3D 转头/椭圆凝视/原生 `.moc3` **`9.6/10`**）的完整 Live2D 2.5D 皮套端到端生产方法，兼容 **Antigravity / Factory (Droid) / Claude Code / Codex**，所有脚本、引擎与实证记录均在本机可复用。

---

## 一、原始参考对话与黄金模板路径（先读再改，勿从零造轮子）

### 1. 原始开发对话与完整实证日志位置
- **主对话 ID**：`<session-id>`（[Live2D 旗舰皮套全流程开发对话](conversation://<session-id>)）
- **精简日志（推荐优先检索）**：`%USERPROFILE%\.gemini\antigravity\brain\<session-id>\.system_generated\logs\transcript.jsonl`
- **完整日志（需查被截断字段时按行读取）**：`%USERPROFILE%\.gemini\antigravity\brain\<session-id>\.system_generated\logs\transcript_full.jsonl`
- **关键独立 QA 审查子智能体日志**（查看严苛扣分项与验收标准）：
  - 眼球椭圆凝视 + 18 秒自动演绎 + 原生 `.moc3` 终审（`PASS · 9.6/10`）：`%USERPROFILE%\.gemini\antigravity\brain\<qa-session-id>\.system_generated\logs\transcript.jsonl`
  - ±30° 大角度转头 + 3D 透视连续口型 + 表情组合终审（`PASS · 9.6/10`）：`%USERPROFILE%\.gemini\antigravity\brain\<qa-session-id>\.system_generated\logs\transcript.jsonl`
  - 瑶瑶 54 层首轮全维度终审（`PASS · 9.7/10`）：`%USERPROFILE%\.gemini\antigravity\brain\<qa-session-id>\.system_generated\logs\transcript.jsonl`
  - 四拆睫毛零跳变闭眼重构审查（`PASS · 9.7/10`）：`%USERPROFILE%\.gemini\antigravity\brain\<qa-session-id>\.system_generated\logs\transcript.jsonl`
  - 9 款萌系口型重构审查（`PASS · 9.3/10`）：`%USERPROFILE%\.gemini\antigravity\brain\<qa-session-id>\.system_generated\logs\transcript.jsonl`

### 2. 本机黄金参考工程与脚本
工作区根目录：`./workspace\`

| 资产 / 脚本 | 绝对路径 | 用途 |
|---|---|---|
| **最新旗舰成品（瑶瑶 54 层）** | `...\07_yaoyao_live2d\` | 参考图同人物复刻、皇冠+耳环物理、前裙/双腿/后拖尾景深、椭圆眼球凝视、Q 弹脸颊、18 秒自然演绎、原生 `.moc3` 与单文件 HTML |
| **黑长直旗舰成品（墨璃星夜 53 层）** | `...\06_live2d_rig\` | 双层长直发、蝴蝶结发饰与 9 口型+零跳变闭眼原型 |
| **Step 1 主立绘生成脚本** | `...\tools\gen_yaoyao_master.py` | Google Gemini Nano Banana 3 原生 RGBA 透明底主图生成 + 黑白棋盘格自检 |
| **Step 2 并发拆层脚本** | `...\tools\yaoyao_split_runner.py` | `960×1280` 规范画布 + `1:1` 头部超分裁切 + 18 项空间锁定原生 RGBA 并发拆层 + 3×3 九口型表 |
| **Step 3 54 层装配脚本** | `...\tools\build_yaoyao_pro_rig.py` | 预乘 Alpha 缩放、四拆睫毛手术、去耳去鼻素脸、自动锚点与 `rig_data.js` 生成、对照图自检 |
| **WebGL2 2.5D 实时引擎** | `...\07_yaoyao_live2d\studio\engine\` | `physics3.js` / `webgl2_renderer.js` / `expressions.js` / `vts_bridge.js` / `app.js` |
| **Step 4 Playwright 自动化测试** | `...\tools\test_yaoyao_playwright.py` | 真 Chrome WebGL2 渲染 11 张专业测试图集（含大角度转头、4.2× 12 帧闭眼微距、9 向眼球凝视、9 口型连续张嘴、18 秒演绎时间线、桌面+手机响应式与 FPS 监测） |
| **Step 5 原生 `.moc3` 编译器** | `...\tools\compile_yaoyao_moc3.py` | **免开 Cubism Editor 直接编译原生 Cubism v3.03 `.moc3` 二进制**（基于 `tools\vendor\py-moc3`）+ 4096 扩色透明图集 + 反解析实拍校验 |
| **Step 6 终版打包与验证脚本** | `...\tools\package_yaoyao_deliverables.py` | 单文件 `file://` 可直开 HTML + Chrome 零报错实测 + 54 层 Cubism PSD + 调用原生 `.moc3` 编译 + VTS ZIP + 10s MP4 |
| **开源参考仓库（半身皮套 Skill）** | `...\_ref_halfbody_skill\` | `bellisji233/live2d-halfbody-skill`（MIT `py-moc3`、`dilate_color`、脸颊 Q 弹与官方样例转头参数来源） |

---

## 二、6 阶段标准作业流程（SOP）

制作任何新角色的 Live2D 皮套时，复制 `07_yaoyao_live2d` 结构到新子目录（如 `08_<char>_live2d`），按以下 6 步严格执行：

### Phase 0：环境与自动免密鉴权检查
- **Python 依赖**：本机使用 `py -3.12`（已装 `Pillow`, `opencv-python`, `numpy`, `psd-tools`, `playwright`）；录屏用 `ffmpeg`。
- **透明生图 API（已配置好本机自动托管凭据，无需向用户索要密钥）**：
  - 使用 Google Gemini **`gemini-nano-banana-3`** 原生 `background: "TRANSPARENT"` 接口。
  - 本机已将用户的 `GEMINI_API_KEY` 写入 **Windows 用户环境变量（`HKCU\Environment\GEMINI_API_KEY`）** 并加密备份至 **Windows 当前用户 DPAPI 凭据文件（`%USERPROFILE%\.gemini\credentials\gemini_banana3_key.dpapi`）**。
  - **直接调用本 Skill 自带脚本 [scripts/banana3_transparent.py](./scripts/banana3_transparent.py)**（或导入其中的 `get_gemini_api_key()` / `call_banana3_transparent()`），会自动按 `进程环境变量 → HKCU 用户注册表 → DPAPI 加密凭据` 顺序静默读取，**Factory / Claude Code / Codex / Antigravity 开箱即用，严禁再向用户反复索要 Key，也严禁把解密后的明文 Key 打印到日志/回复或写进 Markdown/代码**。
  - 免费连通性自检：`py -3.12 "<skill_dir>/scripts/banana3_transparent.py" --check`
  - **备选透明生图方案**：若 Banana 3 临时限流，也可调用已安装的 `updream-cli` Skill（`--model gpt-image-2-6-sunburst --param output_format=png --param transparent_background=true`）。
- **PowerShell 5.1 规范**：用 `;` 分隔命令（勿用 `&&`）；复杂逻辑写 `.py` 文件执行，勿用多层引号嵌套的 `py -c`。

### Phase 1：原生透明底 Live2D 主立绘生成与防裁切验收
详细 Google Banana 3 调用参数、Prompt 规范与参考代码见 [references/generation-and-splitting.md](./references/generation-and-splitting.md)。
1. 若用户给了参考图，将参考图等比缩放至最长边 ≤1024px JPEG 作为 `inlineData` 传入，确保 100% 人物身份/发型/发饰/瞳色/服装一致性。
2. **必须用 `aspectRatio: "3:4"`**（生成 `864×1152` RGBA，绝不用易裁裙摆的 `2:3`），Prompt 强制要求：
   - 6.2~6.5 头身商业 Live2D 比例（头部清晰利于五官绑定、身形修长绝美）；
   - 严格正面 `0°` 对称站立中立姿态，双手外展 `~25°–28°` 与裙摆保持清晰透明空气缝（零粘连），双腿并立且大腿内侧到鞋跟间留清晰缝隙；
   - 四周留 ≥8% 纯透明安全边距（裙摆/发梢/皇冠/鞋尖零裁切）。
3. **强制人工/视觉自检**：用图片读取工具（如 `read_file` / `Read` / `view_image`）检查生成的 `_preview_dark_and_light.png`（深浅双棋盘格），确认：无背景残留、四边无裁切、手臂与裙摆分离、五官精致对称。不合格立刻重生成，绝不带伤进入拆层！

### Phase 2：规范化画布、头部超分裁切与 18 项空间锁定并发拆层
详细 18 项拆层清单与 Prompt 模板见 [references/generation-and-splitting.md](./references/generation-and-splitting.md)。
1. 将 `864×1152` 居中对称扩边至 **`960×1280`** 规范画布（`cx = 480.0`，`ox=+48, oy=+64`）。
2. 根据角色实际头顶到锁骨范围，定出以 `cx = 480` 为中心的精确 `1:1` 正方形 `FACE_BOX`（如 `(292, 84, 668, 460)`，边长 `376px`），双三次放大到 `832×832` 作为面部与头饰拆层的参考图——从而获得 **`~2.7×` 原生面部像素密度**（眼睫毛与口型极致锐利）。
3. 并发调用 `gemini-nano-banana-3`（建议 `max_workers=3~4`，`curl.exe --http1.1 --compressed --data-binary @req.json`，失败自动重试 4 次）执行 **18 项空间锁定拆层**：
   - `face` 参考（`1:1`）：头饰/耳环、前刘海、贴脸侧发、胸前垂发、眉毛、空心上下睫毛（不含虹膜与眼白）、虹膜瞳孔、纯眼白、无五官素脸头基、3×3 九款萌系口型表、颈饰、延展脖颈；
   - `full` 参考（`3:4`）：**实心无空洞后发**、上衣束腰躯干、前层完整蕾丝裙摆、**实心阴影后层裙拖尾**、双臂/袖子/手套、延展双腿与高跟鞋。
4. 所有拆层必须附加 **`SPATIAL_LOCK`**（禁止缩放/移位/旋转）与按部件定制的 **Occlusion Completion（遮挡补全/出血延展）**。

### Phase 3：54 层外科级装配、四拆睫毛与 WebGL2 2.5D 引擎绑定
详细数学与代码架构见 [references/blink-and-rig-architecture.md](./references/blink-and-rig-architecture.md)。
1. 运行改自 `build_yaoyao_pro_rig.py` 的装配脚本，必须实现：
   - **全部缩放走预乘 Alpha（`premult_resize`）**，杜绝透明边缘黑边/白边；
   - **四拆睫毛手术**（每只眼拆成 `lash_upper` 主弯曲上睫毛 + `lash_side` 外眼角垂睫毛 + `crease` 双眼皮褶 + `lash_lower` 下睫毛），配合解析统一眼睑曲线，实现**零贴图跳变、零外眼角折叠挤压**的丝滑闭眼；
   - **耳脸分离**（素脸切除双耳并平滑羽化，双耳作为独立负视差层，耳环独立挂 Physics3 双摆物理）；
   - **3D 景深三明治**：`前裙摆` > `双腿` > `实心后拖尾` > `后发`，以及独立脖颈插在素脸与上衣之间（点头/抬头不露缝）；
   - **9 款专属手绘口型严格互斥**：`微笑 / 喵喵 :3 / 傲娇 へ / 元音 A / 露齿 I / 歌唱 E / 圆嘴 O / 樱桃 U / 委屈 ﹏` 同一帧只激活唯一口型，零双嘴重影；
   - **导出 `rig_data.js`**：精确写入 `landmarks`（含 `eyeBlink` 左右眼上下睑像素锚点、瞳孔中心、嘴中心、下巴中心）和所有部件逻辑坐标与旋转锚点。
2. 用图片读取工具视觉核查自动生成的 `debug/_assembly_vs_master.png` 与 `debug/_eye_4way_qa.png`，确认 54 层总装配与原主立绘 1:1 像素对齐、睫毛四拆色彩分界干净。
3. 复用 `07_yaoyao_live2d\studio\engine\` 五模块（`physics3.js` / `webgl2_renderer.js` / `expressions.js` / `vts_bridge.js` / `app.js`），更新角色配色主题、部位名、表情动作列表与 VTS 插件名，保留大角度 3D 球面转头、统一眼眶 3D 锚点、椭圆眼球凝视（含下看上睑跟随）、脸颊 Q 弹物理与 18 秒五段式自然自动演绎。

### Phase 4：Playwright 11 图集 + 原生 `.moc3` 实拍测试 + 独立 QA 硬核验收
详细测试集与扣分红线见 [references/qa-and-packaging.md](./references/qa-and-packaging.md)。
1. 运行改自 `test_yaoyao_playwright.py` 的真 Chrome WebGL2 测试脚本，硬性断言 **`console/page errors == 0`**，输出 **11 张高清诊断拼图**：
   - `_test_01_head_body_3d_turns.png`（±30° 转头、±28° 仰俯、±25° 歪头、挥手+强风、54 层网格线框）
   - `_test_02_facial_expressions_closeup.png`（10 套表情面部特写）
   - `_test_03_eyes_mouth_and_hair_closeup.png`（瞳孔凝视 + Stencil 防穿帮 + 发丝飘动）
   - `_test_04_responsive_studio_ui.png`（桌面 `1440×900` + 手机竖屏 `390×844` + FPS 与头顶留白检查）
   - `_test_05_cute_mouths_9grid.png`（3.7× 9 款口型九宫格特写）
   - `_test_06_blink_progression_closeup.png`（4.2× 12 帧闭眼演进微距：`open=1.0→0.0`、`Wink`、`Smile-Blink` 弯月笑眼）
   - `_test_07_extreme_angles_closeup.png`（±30° 极端转头/俯仰/对角极值 + `+28°Z` 重力长发与耳环）
   - `_test_08_angles_expressions_mouths.png`（大角度 × 全表情 × 张嘴防撞下巴/防长下巴组合）
   - `_test_09_mouth_continuous_yaw.png`（`+24°X` 转头下 `openY 0.00→1.00` 连续张嘴微距，验证上唇锚定与零跳变）
   - `_test_10_eyeball_gaze_9dir.png`（4.2× 9 向眼球极限凝视，验证零三白眼、下看上睑跟随、零斗鸡眼）
   - `_test_11_auto_showcase_timeline.png`（18 秒自动演绎 9 时刻时间线，验证灵动自然零僵硬）
2. 运行 `compile_yaoyao_moc3.py` 生成原生 `.moc3` 并通过 `Moc3.from_file()` 反解析渲染 **`debug/_moc3_binary_verify.png`**（6 姿态实拍验证，断言 `flipped_tris == 0`）。
3. **必须召唤独立只读 QA 审查子智能体**（如 Antigravity 的 `invoke_subagent`、Claude Code 的 `Agent`/`Task`、Factory 的 `Task`、Codex 的 `spawn_agent`；严禁自审放水），传入原始参考图 + 主立绘对比图 + 全部 11 张 Playwright 图集 + `_moc3_binary_verify.png`。
4. 任何临界缺陷（闭眼跳变、外眼角折叠、双嘴重影、三白眼/瞳孔穿出眼眶、断颈/露缝、大歪头头发硬翘、头饰裁切、人物偏离参考图、`.moc3` 穿帮）**一律打回修复并复测**，直到独立 QA 给出 **`PASS`（≥9.3/10，0 严重缺陷）**。

### Phase 5：终版打包、真实 `file://` 校验与多端（含手机双通道）交付
详细打包规格见 [references/qa-and-packaging.md](./references/qa-and-packaging.md)。
1. **单文件可直开 HTML**（`exports/<char>_live2d_pro_standalone.html`）：将全部 54 张 PNG 与 `master.png` Base64 内联、全部 5 个 JS 引擎内联，**必须用 Playwright 直接打开 `file:///...` 验证渲染与 `errors == 0`**，并目视检查 `_standalone_file_uri_verify.png`。
2. **完整 VTube Studio (VTS) 可直导原生模型包**（`exports/<char>_vts_package/` + 精简包 `<char>_vts_model_ready.zip` + 含 PSD 完整包 `<char>_vts_full_with_psd.zip`）：
   - **`<char>.moc3` + `texture_00.png` + `<char>.model3.json`**：通过 `tools/compile_yaoyao_moc3.py`（基于 MIT `py-moc3` + `SECTION_LAYOUT` 修正 + `dilate_color` 4096 防黑边图集）**免开 Cubism Editor 直接编译原生 Live2D Cubism v3.03 模型**，反解析校验 `Moc3.from_file()` + `flipped_tris == 0` + 输出 `_moc3_binary_verify.png` 实拍证明！用户可直接复制文件夹进 VTS `StreamingAssets/Live2DModels/` 加载。
   - 配套完整 `<char>.vtube.json`（面捕映射 + `F1–F10` 热键）、`<char>.physics3.json`（头发/耳坠/裙摆/点头弹跳/脸颊 Q 弹）、`<char>.cdi3.json`、10 份 `expressions/*.exp3.json`、`icon.png`、`VTS接入指南.md`，以及可选用于 Cubism Editor 二次精修的 54 层 RGBA PSD。
   - **诚实说明原则**：原生 `.moc3` 可直接进 VTS 直播使用，但不是 Cubism Editor 工程文件（`.cmo3`）；若需在 Cubism Editor 中手工精修网格，使用同目录附带的 54 层 PSD。同时单文件 HTML 也内置官方 VTS WebSocket API v1.0（`ws://127.0.0.1:8001`）与 OBS 透明浏览器源。
3. **10 秒 30FPS 实录演示 MP4**（`exports/<char>_live2d_demo.mp4`）。
4. **鸿蒙手机双通道同步**（如本机连接 USB 手机且存在 `./phone-hub`）：
   - **通道 A（手机「网页查看器」实时交互）**：`py -3.12 "./phone-hub\hub.py" add live2d-<char>-pro "<studio_dir>" --title "..." --desc "..."` 并校验 `http://127.0.0.1:8390/pages/live2d-<char>-pro/index.html` 返回 `HTTP 200`（勿调 `hub.py open` 抢占前台）。
   - **通道 B（手机「文件管理 → 下载 (Download)」直传 VTS 文件）**：用本机 `C:\Program Files\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe file send` 直接推送已解压 `<char>_vts_model/` 文件夹 + `<char>_vts_model_ready.zip` + `<char>_vts_full_with_psd.zip` + 单文件 HTML + MP4 到 `/storage/media/100/local/files/Docs/Download/` 并用 `hdc shell ls -lh` 校验完整性。

---

## 三、深度技术参考手册（按需查阅）

- **Google Nano Banana 3 API 调用、画布数学与 18 项拆层 Prompt 规范**：[references/generation-and-splitting.md](./references/generation-and-splitting.md)
- **54 层架构、四拆睫毛零跳变闭眼、椭圆凝视、大角度 3D 转头与 VTS WebSocket 协议**：[references/blink-and-rig-architecture.md](./references/blink-and-rig-architecture.md)
- **Playwright 11 图集 + `.moc3` 实拍验收、原生 `.moc3` 编译规格、独立 QA 与双通道交付**：[references/qa-and-packaging.md](./references/qa-and-packaging.md)
