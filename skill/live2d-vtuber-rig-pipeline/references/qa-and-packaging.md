# Playwright 自动化测试、独立 QA 验收与终版交付规范

参考实作脚本：
- 自动化测试：`./workspace\tools\test_yaoyao_playwright.py`
- 原生 `.moc3` 编译器：`./workspace\tools\compile_yaoyao_moc3.py`（依赖 `tools\vendor\py-moc3`）
- 终版打包：`./workspace\tools\package_yaoyao_deliverables.py`

---

## 1. Playwright 11 图集 + `.moc3` 实拍自动化测试协议

引擎通过 `window.__live2dTest` 暴露确定性测试接口：
- `isReady()`：确认全部 54 张 WebGL2 纹理与网格初始化完毕；
- `setBg(cls)`：切换暗色棋盘格/星夜/透明底；
- `setPose(params, opts, cam, settleFrames)`：冻结自动眨眼干扰（`testFrozen=true`）、步进指定帧数让 `Physics3` 稳定并精准渲染；
- `setExpression(name)` / `setMouthOverride(id)`。

用真实 Chrome WebGL2 启动（`channel="chrome", headless=True, args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=angle"]`），监听所有 `pageerror` 与 `console.error`（要求 **0 errors**），产出 **11 张验收图集 + 1 张 `.moc3` 反解析实拍**：

| 图集 | 文件名 | 相机倍率 | 核心检查项 |
|---|---|---|---|
| **Sheet 1** | `_test_01_head_body_3d_turns.png` | `1.0×` 全身 | 正面中立、左/右大转头（`±30°`）、仰/俯（`±28°`）、大歪头（`+25°`）+ 耳环发丝物理、挥手+强风、54 层 WebGL2 网格线框 |
| **Sheet 2** | `_test_02_facial_expressions_closeup.png` | `2.95×` 面部 | 10 套表情逐一特写（微笑/开心眯眼/Wink/星星眼/害羞/惊讶/傲娇鼓腮/委屈泪眼/歪头喵喵/高冷） |
| **Sheet 3** | `_test_03_eyes_mouth_and_hair_closeup.png` | `2.95×` 面部 | 眼球极限凝视 Stencil 防穿帮、眨眼与嘴型联动、头发大风物理分层 |
| **Sheet 4** | `_test_04_responsive_studio_ui.png` | 桌面 `1440×900` + 手机 `390×844` | 完整 UI 布局、头饰/鞋跟留白防裁切、实时 FPS 性能（目标 ≥60FPS，Chrome 实测可达 200+ FPS） |
| **Sheet 5** | `_test_05_cute_mouths_9grid.png` | `3.70×` 嘴部 | 9 款手绘萌系口型九宫格微距特写，确认清晰度、嘴位对齐与**严格零双嘴重影** |
| **Sheet 6** | `_test_06_blink_progression_closeup.png` | `4.20×` 眼部超微距 | **12 帧闭眼连续演进**：`open=1.00 / 0.80 / 0.60 / 0.45 / 0.30 / 0.20 / 0.10 / 0.00`、`Wink`、`Smile-Blink (0.50 / 0.20 / 0.00)` |
| **Sheet 7** | `_test_07_extreme_angles_closeup.png` | `2.95×` 面部 + `2.15×` 半身 | **±30° 大角度特写必查**：`±30°X`、`±30°Y`、对角极值（`-30X/+25Y/+10Z`、`+30X/-25Y/-10Z`）、`+28°Z` 重力发丝与耳环 |
| **Sheet 8** | `_test_08_angles_expressions_mouths.png` | `2.95×` 面部 | **大角度 × 全表情 × 口型组合必查**：`-30X+开心A`、`+30X+惊讶O`、`-28Y+张嘴A防撞下巴`、`+28Y+O防长下巴`、`+28X+鼓腮嘟嘴`、`害羞樱桃嘴`、`委屈泪眼`、`星星眼喵嘴` |
| **Sheet 9** | `_test_09_mouth_continuous_yaw.png` | `3.70×` 嘴部 | **大转头（+24°X）下口型 `0.00 → 1.00` 九步连续张嘴微距**，验证上唇锚定、3D 远侧透视收窄与零突变 |
| **Sheet 10** | `_test_10_eyeball_gaze_9dir.png` | `4.20×` 眼部超微距 | **9 向眼球极限凝视必查**：验证仰视零三白眼、俯视上睑跟随零露上白、左右零斗鸡眼与高光锁死 |
| **Sheet 11** | `_test_11_auto_showcase_timeline.png` | `2.05×` 半身 | **18 秒自动演绎 9 时刻时间线**：验证对视反跟目光、Wink、单臂自然挥手与星星眼欢笑零畸变 |
| **MOC3 实拍** | `_moc3_binary_verify.png` | `Moc3.from_file()` 反解析 | **直接从编译出的 `.moc3` 二进制与 `texture_00.png` 渲染 6 姿态**，验证无倒置、无黑边、蒙版与 3D 变形器正常 |

---

## 2. 独立 QA 审查子智能体规范（必做，不可自审放水）

召唤只读型独立 QA 审查子智能体（Antigravity 用 `invoke_subagent`、Claude Code 用 `Agent`/`Task`、Factory 用 `Task`、Codex 用 `spawn_agent`），传入以下全部实证图片路径让其逐图目视审查：
1. 原始用户参考图（如有）
2. `debug/_assembly_vs_master.png`（54 层装配 vs 原主立绘 1:1 对比）
3. `debug/_eye_4way_qa.png`（四拆睫毛色彩校验图）
4. `_test_01` ~ `_test_11` 全部 **11 张** Playwright 诊断图集
5. `debug/_moc3_binary_verify.png`（原生 `.moc3` 二进制反解析渲染 6 姿态实拍）

### 硬性打回红线（命中任一项即为 `FAIL`，必须修复重测）
- **人物跑偏**：发型、发色、饰品、瞳色、服装与参考图明显不符；
- **闭眼缺陷**：任意闭眼帧出现双睫毛重影、贴图跳变、外眼角折皱挤压、眼白漏边或笑眼回弹；
- **眼部与凝视穿帮**：仰视露下眼白（三白眼）、俯视上眼睑未跟随露上眼白、左右看斗鸡眼、虹膜溢出眼眶或高光漂移；
- **大角度与口型缺陷**：`±30°` 转头长下巴/歪脸/下巴撞嘴、双嘴叠影、张嘴突兀跳变、嘴位偏移或平面贴纸嘴；
- **结构断层与物理失真**：转头/仰俯出现断颈、肩膀穿帮、后发中心透空、大歪头长发硬翘、裙摆与双腿景深颠倒；
- **原生 `.moc3` 异常**：`Moc3.from_file()` 反解析失败、`flipped_tris > 0`、贴图黑边或蒙版倒置；
- **裁切或报错**：皇冠/裙摆/鞋跟在桌面或手机端被截断，或控制台存在任何 JS/WebGL 错误。

验收通过标准：**`PASS` 且总分 ≥ 9.3 / 10，关键子项（闭眼、人物还原、口型、大角度与凝视）≥ 9.2 / 10，0 严重缺陷**。

---

## 3. 终版四合一交付打包规格

参考 `package_yaoyao_deliverables.py` 与 `compile_yaoyao_moc3.py`，一次跑完以下 4 项交付并自动校验：

### 交付 1：双击可直开的单文件 HTML (`exports/<char>_live2d_pro_standalone.html`)
- 将 `studio/model/parts/*.png`（54 张）与 `master.png` 全部转 Base64 DataURI 注入 `window.__INLINE_ASSETS__`；
- 将 `rig_data.js`、`physics3.js`、`webgl2_renderer.js`、`expressions.js`、`vts_bridge.js`、`app.js` 按顺序内联进 `<script>`；
- `webgl2_renderer.js` 优先从 `window.__INLINE_ASSETS__[relPath]` 加载纹理（无 `fetch`/`file://` CORS 报错）；
- **强制自动实测**：Playwright 直接 `page.goto("file:///" + abs_path)` 加载该单文件 HTML，等待 `isReady()` 并渲染 20 帧，断言 `errors == 0`，保存 `debug/_standalone_file_uri_verify.png` 并目视确认画面与面板零破损！

### 交付 2：免开 Cubism Editor 原生 `.moc3` VTube Studio 接入包 (`exports/<char>_vts_package/`)
通过纯 Python `tools/compile_yaoyao_moc3.py`（使用 MIT 开源 `tools/vendor/py-moc3`，**必须保留 `SECTION_LAYOUT` 第 41↔44 与 82↔83 交换修正**以对齐官方 Cubism Core）直接编译出原生 Cubism v3.03 模型，并在 `pack_atlas` 中对每张 RGBA 图先执行 **`dilate_color` RGB 扩色**（防止双线性/Mipmap 黑边）再拼入 4096×4096 图集：

| 文件 | 说明 |
|---|---|
| `<char>.moc3` | **原生 Live2D Cubism v3.03 二进制模型**（如 18 warp deformers、57 drawables、2214 keyforms），必须通过 `Moc3.from_file()` 反解析、`flipped_tris == 0` 校验及 `debug/_moc3_binary_verify.png` 6 姿态实拍验证 |
| `texture_00.png` | `4096×4096` 扩色防黑边 RGBA 透明图集（`dilate_color` + `ATLAS_PAD=6` 边缘复制） |
| `<char>.model3.json` | 官方 Cubism 3 主清单（关联 `.moc3`、`texture_00.png`、`physics3`、`cdi3`、10 份 `exp3` 以及 `EyeBlink` / `LipSync` 参数组） |
| `<char>.vtube.json` | 完整 VTS 模型配置，含 18+ 组标准 VTS 面捕输入输出参数绑定与 `F1–F10` 表情热键 |
| `<char>.physics3.json` | Live2D Cubism 3 物理配置（前发/侧发/胸前发/后发/点头弹跳 `HairPitch`/耳环/裙摆/脸颊 Q 弹 `CheekSway`） |
| `<char>.cdi3.json` | Live2D Cubism 3 参数与部件显示名元数据 |
| `expressions/*.exp3.json` | 全套 10 份 Cubism 3 表情 JSON（映射到精准编译后的 `Param*` ID） |
| `icon.png` | `512×512` 角色高光特写头像 |
| `<char>_live2d_cubism_pro.psd` | `960×1280` RGBA 54 层分层 PSD（供用户在 Cubism Editor 中做深度二次手工精修） |
| `VTS接入指南.md` | 清晰说明：**直接将文件夹复制进 VTS `StreamingAssets/Live2DModels/` 即可加载原生 `.moc3`**；同时提供单文件 HTML + VTS WebSocket + OBS 透明源方案，以及 54 层 PSD 二次精修路径 |

同时额外打包两份便捷归档：
- `exports/<char>_vts_model_ready.zip`（仅含 VTS 运行必需文件、不含大体积 PSD，约 3 MB，适合直接手机/VTS 导入）
- `exports/<char>_vts_full_with_psd.zip`（包含上述全部文件 + 54 层 PSD，约 6.5 MB）

> **诚实说明铁律**：编译出的 `.moc3` 为经过 `Moc3.from_file()` 与渲染验证的真实原生 Cubism v3.03 二进制，可直接导入 VTS 直播；但它不是 Cubism Editor 工程文件（`.cmo3`），若需在 Cubism Editor 中手工调整网格，使用同包附带的 54 层 `.psd`。

### 交付 3：10 秒 30FPS 实录演示视频 (`exports/<char>_live2d_demo.mp4`)
- Playwright 逐帧步进 `300` 帧（展示正面呼吸 → 左右转身 → 歪头眨眼 → 9 口型切换 → 挥手与星风飘发 → 星星眼/笑眼特写），通过本机 `ffmpeg.exe` 编码 `libx264 -pix_fmt yuv420p -crf 19`。

### 交付 4：鸿蒙手机双通道同步（若本机连接 USB 手机 / 存在 `./phone-hub`）
1. **通道 A：手机「网页查看器」实时交互卡片**
```powershell
py -3.12 "./phone-hub\hub.py" add live2d-<char>-pro "<STUDIO_DIR>" --title "<角色名> 54层PRO" --desc "<简短亮点说明>"
# 校验 HTTP 200（注意路由是 /pages/ 而非 /apps/）
curl.exe -s -o NUL -w "%{http_code}\n" "http://127.0.0.1:8390/pages/live2d-<char>-pro/index.html"
curl.exe -s -o NUL -w "%{http_code}\n" "http://127.0.0.1:8390/pages/live2d-<char>-pro/model/parts/01_tiara_crown.png"
```
- 除非用户明确要求，**不要**执行 `hub.py open` 抢占用户正在使用的手机前台界面，仅发布为置顶卡片并确认 `HTTP 200` 即可。

2. **通道 B：手机「文件管理 → 下载 (Download)」直传 VTS 模型与导出包**
- 本机 HDC 绝对路径：`C:\Program Files\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe`
- 鸿蒙用户可见「下载 (Download)」底层目录：`/storage/media/100/local/files/Docs/Download`
- **关键坑点**：不要用 `hdc shell mkdir` 在 `Docs/Download` 下手动建目录（易受权限/引号干扰）；**直接用 `hdc file send <本地已清理文件夹> /storage/media/100/local/files/Docs/Download`** 即可由 `file_manager` 权限一次完整传文件夹和单文件：
```powershell
$hdc = 'C:\Program Files\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
$dst = '/storage/media/100/local/files/Docs/Download'
& $hdc file send "<EXPORTS_DIR>\<char>_vts_model_ready.zip" "$dst/<char>_vts_model_ready.zip"
& $hdc file send "<EXPORTS_DIR>\<char>_vts_full_with_psd.zip" "$dst/<char>_vts_full_with_psd.zip"
& $hdc file send "<EXPORTS_DIR>\<char>_live2d_pro_standalone.html" "$dst/<char>_live2d_pro_standalone.html"
& $hdc file send "<EXPORTS_DIR>\<char>_live2d_demo.mp4" "$dst/<char>_live2d_demo.mp4"
& $hdc file send "<STAGED_UNPACKED_VTS_DIR>" "$dst"
# 校验手机端文件完整性
& $hdc shell "ls -lh $dst/<char>*"
```
