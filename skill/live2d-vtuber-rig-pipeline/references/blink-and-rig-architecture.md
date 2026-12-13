# 54 层 Live2D 装配架构、四拆睫毛零跳变闭眼引擎与 VTS 直连规范

参考实作代码：
- 装配脚本：`./workspace\tools\build_yaoyao_pro_rig.py`
- 引擎源码：`./workspace\07_yaoyao_live2d\studio\engine\`
  - `webgl2_renderer.js`、`physics3.js`、`expressions.js`、`vts_bridge.js`、`app.js`

---

## 1. 54 层深度排序架构（从最前层到最底层）

| 层级区间 | 关键部件 | 绑定 / 物理 / 渲染特性 |
|---|---|---|
| **前景饰品与前发** | `01_tiara_crown`、`02_hair_bangs_C/L/R`、`03_hair_side_L/R`、`04_hair_chest_L/R` | 皇冠跟随头顶正视差；刘海/侧发/胸前发各自挂 `Physics3` 双摆物理 + 3D 转头视差与曲面网格弯折 |
| **眉毛与眼部特效** | `08_brow_L/R`、`12_eye_star_L/R`、`12b_eye_tears_L/R` | 眉毛支持上下/角度/形变；星星眼/泪光叠加模式并随瞳孔微动 |
| **四拆眼睫毛（核心）** | `10/11_lash_upper`、`10f/11f_lash_side`、`10c/11c_crease`、`10b/11b_lash_lower` | 见第 2 节外科级四拆架构，彻底消除闭眼外眼角挤压与贴图跳变 |
| **眼球与 Stencil 遮罩** | `14/15_iris_L/R` + `14h/15h_eye_hi_L/R` + `16/17_sclera_L/R` | WebGL2 **Stencil Buffer** 实时用眼白动态网格裁切虹膜与高光，凝视任何角度绝不穿出眼眶 |
| **9 款互斥萌系口型** | `19_mouth_smile` / `cat` / `pout` / `open_a` / `open_i` / `open_e` / `open_o` / `open_u` / `wavy` | 同一帧仅渲染 1 个最匹配口型（严格互斥），`mouthOpenY`/`mouthForm` 与表情参数平滑驱动 |
| **素脸、五官与耳饰** | `18b_nose`、`18c_blush_L/R`、`18_face_base`（无耳素脸）、`18d_ear_L/R`、`18e/18f_earring_L/R` | 素脸带 3D 侧脸弧度网格 + 动态腮红/脸红；双耳采用**负视差**（左转露右耳、右转露左耳）；水滴耳环挂独立 `Physics3` 晃动链 |
| **颈部与饰品** | `20_necklace`、`21_neck` | 脖颈置入素脸与上衣之间并带颈部投影，转头/低头零断层 |
| **身体与裙摆三明治** | `22_torso_bodice`、`23/24_arm_L/R`、`25_skirt_front`、`26/27_leg_L/R`、`28_skirt_back_train` | 手臂绕肩关节独立旋转摆手；**前裙摆 > 双腿 > 实心后拖尾**三明治景深，风吹裙摆时双腿层次真实 |
| **后发大底层** | `29_hair_back_L/R`、`30_hair_back_C` | 左右后发侧翼 + 实心大后发主层，带负视差与宽幅星风波浪网格变形 |

---

## 2. 外科级「四拆睫毛 + 解析统一眼睑曲线」零跳变闭眼方案（QA 9.9/10）

### 为什么传统闭眼很怪？
1. 直接把整张上睫毛垂直压缩会导致**外眼角垂下的侧睫毛被压成一团难看折痕（Accordion Crush）**；
2. 闭眼到阈值（如 `open < 0.25`）时突然切换另一张 `closed_eye` 贴图会产生肉眼可见的**双睫毛闪现/形状跳变（Sprite-Swap Pop）**；
3. 闭眼与睁眼共用同一套慢速 `11.5` lerp 弹簧，导致眨眼发飘拖沓；
4. 笑眼弯月曲线如果不单调，在中途会出现先下沉再弹起的 **Yo-Yo 回弹**。

### 必用的彻底解法
1. **四拆睫毛手术**（在 `build_*_pro_rig.py` 中对高分 `p06_eyelashes` 按几何骨架精确切分）：
   - `lash_upper`：只保留**主弯曲上眼睫毛弧带**（随统一眼睑曲线完整变形）；
   - `lash_side`：分离出**外眼角向下垂坠的纤长侧睫毛尾羽**（闭眼时随外眼角平顺下移并轻微收短旋转，绝不被垂直拍扁）；
   - `crease`：独立双眼皮褶线（按眼睑闭合度平滑跟降并渐隐）；
   - `lash_lower`：独立下睫毛（笑眼/闭眼时微微上托迎合上睑，形成甜美弯月/平弧）。
2. **统一解析眼睑曲线（Unified Analytical Eyelid Curve）**：
   - 在 `rig_data.js` 的 `landmarks.eyeBlink` 中写入左右眼精确像素锚点（`topY`, `botY`, `innerX`, `outerX`, `closeY`）。
   - `webgl2_renderer.js` 中用同一个解析函数 `_eyelidArchY(t, open, smile)` 同时驱动：
     - **眼白（Sclera）网格上边界**（进而通过 Stencil 精确遮罩虹膜）；
     - **实绘上睫毛（`lash_upper`）网格的中心线与弧度**（随着 `open: 1.0 → 0.0` 从睁眼上拱连续过渡到微微笑弯月/优雅闭眼弧，**`showClosed = 0`，彻底零贴图切换跳变**）。
   - 配合 GLSL 片元着色器在闭眼上睑区域施加极柔和的**上眼睑淡影（Upper-Lid Soft Shadow）**，增强立体睫毛厚度感。
3. **三阶段真动画眨眼时序（Decoupled 3-Phase Blink）**：
   - 眨眼动作**独立于慢速参数 lerp**，按真实日系动画节奏运行：**`68ms` 快速闭合 → `48ms` 极短全闭停顿 → `148ms` 轻盈回睁**。
4. **单调笑眼曲线**：
   - 保证 `smile > 0` 时随着 `open` 递减，闭眼高度严格单调平滑到达弯月目标高度，杜绝中途回弹。
5. **测试态防竞争锁（关键 Bug 防护）**：
   - 在 `app.js` 中维护 `appState.testFrozen` 标志，并在 `setPose` / `stepContinuousFrame` / `setMode` / `resetAllParams` 时同步更新 `eyeBaseVL/VR`，防止后台自动眨眼定时器覆盖 Playwright 测试指定姿态。

---

## 3. 官方 VTube Studio Public WebSocket API v1.0 直连桥 (`vts_bridge.js`)

单文件 HTML 与 Studio 均内建 `VTSBridge` 类（直连 `ws://127.0.0.1:8001`）：
1. **自动鉴权持久化**：
   - 首次连接发 `AuthenticationTokenRequest`（弹窗提示用户在 VTS 点「允许」），拿到 Token 后存入 `localStorage` 并立刻发 `AuthenticationRequest`；后续重连自动复用 Token（失效时自动清空并重请一次）。
2. **60FPS 低延迟流式轮询**：
   - 认证通过后在 `requestAnimationFrame` 循环中按 `inFlight` 单飞锁发送 `InputParameterListRequest`，将 VTS 实时摄像头/iPhone 面捕参数映射到 Live2D Pro 引擎：
     - `FaceAngleX/Y/Z` → `angleX/Y/Z` + 联动 `bodyAngleX/Y/Z`
     - `EyeOpenLeft/Right` → `eyeLOpen/eyeROpen`
     - `EyeLeftX/Y` → `eyeBallX/Y`
     - `MouthOpen` & `MouthSmile` → `mouthOpenY` & `mouthForm`（自动切换 9 款手绘口型）
     - `Brows` / `CheekPuff` → 眉毛与鼓腮
3. **URL 参数一键推流**：
   - `?vts=1`：打开页面自动连接本机 VTS；
   - `?overlay=1&bg=transparent&vts=1`：隐藏全部 UI 面板 + 透明背景 + 自动连 VTS，直接作为 **OBS Studio 浏览器源** 推流！

---

## 4. 大角度 2.5D 立体转头、3D 透视口型与重力发丝/耳饰铁律（±30° 零失真）

1. **正确 3D 球面俯仰曲率符号 + 紧凑五官深度带**：
   - 画布坐标系（`+y` 向下）中，抬头（`ay > 0`）脸部外侧应向**下**弯（`curveY = +pow(normX, 2) * ay * 3.6` 呈 ⌒ 弧），低头（`ay < 0`）呈 ◡ 弧，**切勿写反符号**。
   - `headScaleY = 1 + ay * 0.055`（避免 `+0.11` 造成抬头“长颈鹿脖”或低头下巴砸入颈链）。
   - `head_base` 4×4 Bezier FFD 必须保证**单调无折叠**：转头时远侧脸颊柔和内收、下巴尖随嘴部同向平移（零歪脸）；抬头时下巴适度上提（零长下巴）；低头时下巴与张嘴同步下沉（`-28°Y + Open A` 绝不撞下巴）；鼓腮按转角抑制远侧避免畸形外凸。
2. **统一眼眶 3D 光学锚点（`applyEyeSocket3D`）**：
   - 每只眼的全部 10 个子部件（眼白、虹膜、高光×2、星星眼、四拆睫毛、双眼皮、泪光）及眉毛必须共用**同一眼中心 `exVL/exVR`** 与统一远侧水平透视压缩（`1 - farFactor * 0.19`），彻底杜绝 `±30°` 转头时外侧睫毛脱落或眼白漏边。
3. **3D 透视嘴型 + 上唇锚定连续开合（零 500% 跳变）**：
   - 所有 9 款口型统一加水平转角透视压缩（`1 - |ax|*0.21`）与远近半嘴不对称透视（`1 - ax*(u-0.5)*0.44`），彻底告别“平面贴纸嘴”。
   - 张嘴（`mouth_open_e`）锚定在上唇线上，从 `openY=0.08` 处极秀气的 `sy=0.16` 连续平滑张开至 `1.00`，在 `0.58..0.63` 与同宽同高的 `mouth_open_a` 极窄微溶过渡，实现 `0.00→1.00` 全程丝滑无跳变。
4. **重力垂坠长后发、重力耳坠与 3D 柱面皇冠**：
   - 后发 `v > 0.14` 随高度平滑将 `totalHeadRot` 过渡为身体角度（`90%` 重力垂坠），防止 `+28°` 大歪头时长发像硬纸板横翘；水滴耳环锚定变形后的耳垂点并反旋转抵消头部倾斜实现真实重力下垂；贴脸侧发远侧按 `farF` 收窄贴脸（勿弄反 `nearSign` 符号）；皇冠按 `u` 做 3D 柱面透视。
5. **解剖级椭圆眼球运动范围（防三白眼 & 下看眼睑跟随）**：
   - 先对 `(eyeBallX, eyeBallY)` 做**单位椭圆归一化**（`r > 1` 时归一化，防止斜角 `1.414×` 冲出眼角）；
   - 按 `face_width` 等比标定真实行程（`104px` 脸宽下：外看 `2.85px`、内看 `2.30px` 防斗鸡眼、上看严格上限 `1.18px` 杜绝仰视露下眼白/三白眼、下看 `1.48px`）；
   - 下看（`normGazeY < 0`）时上眼睑自然下垂 `1.25px` 贴合虹膜上沿，杜绝俯视露上眼白；主副高光与星星眼共享同一 `evalEyeGaze` 基坐标，零高光漂移。
6. **Furinaaa 风格 Q 弹脸颊 + 点头弹发 + 18 秒自然灵动自动演绎**：
   - `physics.js` 增加 `cheekSwayX/Y`（带 `softKnee` 软饱和）驱动 `head_base` 下脸颊微弹，以及 `hairPitch` 驱动点头时发丝上下轻弹；
   - `mode === 'auto'` 使用 5 段式 18 秒生活化编舞（对视反跟视线 + 偶发自然轻瞥 + 俏皮 Wink/:3 + 单臂优雅挥手 + 星星眼欢笑），严禁用机械 `sin` 摆臂或 `sin(1.9t)` 飘移眼神。
7. **Follow 跟随模式防角度叠加溢出 & 移动端留白**：
   - `app.js` 叠加 `poseBias + 鼠标偏移` 时必须缩放 `poseBias` 并硬钳位 `angleX ∈ [-30, 30]`、`angleY/Z ∈ [-28, 28]`、`eyeBallX/Y ∈ [-1, 1]`；
   - `webgl2_renderer.js` 中为带高皇冠/高头饰的角色预留充分头顶留白（如手机竖屏 `fitMargin = 0.84`、`mobileLiftY = -0.015`）。
