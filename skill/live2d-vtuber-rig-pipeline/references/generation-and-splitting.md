# 原生透明底生图、画布数学与 18 项空间锁定拆层规范

参考实作脚本：
- `./workspace\tools\gen_yaoyao_master.py`
- `./workspace\tools\yaoyao_split_runner.py`

---

## 1. Google Gemini Nano Banana 3 原生 RGBA 透明底 API 完整调用指南

### 1.1 接口规格、免密自动鉴权与核心参数
- **模型 ID**：`gemini-nano-banana-3`
- **REST Endpoint**：
  `https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent?key=${GEMINI_API_KEY}`
- **本机自动托管凭据（免问用户，开箱即用）**：
  - 用户的付费 Google AI Studio `GEMINI_API_KEY` 已持久化写入 **Windows 用户环境变量（`HKCU\Environment\GEMINI_API_KEY`）**，同时已使用当前 Windows 用户身份通过 DPAPI 加密保存至 **`%USERPROFILE%\.gemini\credentials\gemini_banana3_key.dpapi`**。
  - **推荐直接调用本 Skill 内置脚本 `../scripts/banana3_transparent.py`**（CLI 或 Python 导入皆可），脚本会自动按 `os.environ["GEMINI_API_KEY"] → winreg HKCU\Environment → CryptUnprotectData(DPAPI)` 静默获取密钥，且通过 `curl.exe -K -` 标准输入传递 URL（不暴露密钥在进程参数里）：
    ```powershell
    # 1) 免费连通性与凭据自检（仅输出脱敏指纹，不扣费）
    py -3.12 "<SKILL_DIR>\scripts\banana3_transparent.py" --check

    # 2) 参考图生 3:4 原生透明底主立绘 + 自动生成深浅双棋盘格预览
    py -3.12 "<SKILL_DIR>\scripts\banana3_transparent.py" --ref "E:\char\ref.jpg" --prompt-file master_prompt.txt --out master.png --aspect 3:4 --size 1K --preview

    # 3) 1:1 头部超分参考图空间锁定拆层
    py -3.12 "<SKILL_DIR>\scripts\banana3_transparent.py" --ref face_crop_rgba.png --prompt-file layer_prompt.txt --out p06_eyelashes.png --aspect 1:1 --size 1K
    ```
  - **密钥安全铁律**：严禁把解密后的明文 `GEMINI_API_KEY` 输出到 stdout/日志/回复或硬编码进源码/Markdown；永远通过 `get_gemini_api_key()` 或 `os.environ["GEMINI_API_KEY"]` 运行时静默读取。
  - **单价参考（`imageSize: "1K"`）**：原生透明底 PNG 约 `~$0.067 / 张`（折合人民币约 `¥0.48 / 张`），完整生成 1 张主立绘 + 18 张原生透明拆层约 `¥9 ~ ¥12`。
- **核心原生透明底配置**（直接输出真正 4 通道 `RGBA`，背景像素 `alpha == 0`，无需抠绿幕/白底）：
  ```json
  {
    "contents": [{
      "parts": [
        { "inlineData": { "mimeType": "image/png", "data": "<参考图Base64，纯文生图可省略此项>" } },
        { "text": "<PROMPT>" }
      ]
    }],
    "generationConfig": {
      "responseModalities": ["IMAGE"],
      "imageConfig": {
        "aspectRatio": "3:4",
        "imageSize": "1K",
        "background": "TRANSPARENT"
      }
    }
  }
  ```
  - `aspectRatio`：全身主立绘与全身部件（后发/上衣/前裙/后拖尾/双臂/双腿）固定 **`"3:4"`**（实出 `864×1152` RGBA）；头部超分与面部部件（头饰/刘海/五官/素脸/九口型/脖颈）固定 **`"1:1"`**（实出 `1024×1024` RGBA）。
  - `imageSize`：推荐 **`"1K"`**（画质锐利、性价比高、响应约 15–35 秒）；极高细节需求可升 `"2K"`。
  - `background`：固定 **`"TRANSPARENT"`**（大写字符串，触发原生透明通道输出）。

### 1.2 Windows / 代理环境高可靠调用封装（直接可复用）
在 Windows + 本地代理（如 Clash Verge）环境下，Python `requests`/`urllib` 上传大图 JSON 时偶发 HTTP/2 断流或 TLS EOF；实测最稳方案是写临时 JSON 文件后调系统 **`curl.exe --http1.1 --compressed`** 并带自动重试：

```python
import base64, io, json, os, subprocess, time
import numpy as np
from PIL import Image

def call_banana3_transparent(
    prompt: str,
    out_png: str,
    ref_image_path: str | None = None,
    aspect_ratio: str = "3:4",
    image_size: str = "1K",
    max_retries: int = 4,
):
    key = os.environ["GEMINI_API_KEY"]
    parts = []
    if ref_image_path:
        # 参考图建议控制在 <=1024px，透明拆层参考用 PNG 保留 alpha，外部照片参考可转 JPEG 92 提速
        mime = "image/png" if ref_image_path.lower().endswith(".png") else "image/jpeg"
        with open(ref_image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        parts.append({"inlineData": {"mimeType": mime, "data": b64}})
    parts.append({"text": prompt})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {
                "aspectRatio": aspect_ratio,
                "imageSize": image_size,
                "background": "TRANSPARENT",
            },
        },
    }
    req_file = out_png + ".req.json"
    resp_file = out_png + ".resp.json"
    with open(req_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent?key={key}"
    try:
        for attempt in range(1, max_retries + 1):
            cmd = [
                "curl.exe", "-sS", "--http1.1", "--compressed",
                "--connect-timeout", "30", "--max-time", "480",
                "-H", "Content-Type: application/json",
                "-X", "POST", "--data-binary", "@" + req_file,
                "-o", resp_file,
                "-w", "%{http_code} size=%{size_download} time=%{time_total}s",
                url,
            ]
            r = subprocess.run(cmd, capture_output=True, text=True)
            code = (r.stdout.strip().split() or [""])[0]
            if r.returncode == 0 and code == "200":
                res = json.load(open(resp_file, encoding="utf-8"))
                out_parts = res.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                img_part = next((p for p in out_parts if "inlineData" in p), None)
                if img_part:
                    raw = base64.b64decode(img_part["inlineData"]["data"])
                    im = Image.open(io.BytesIO(raw)).convert("RGBA")
                    with open(out_png, "wb") as f:
                        f.write(raw)
                    alpha0 = (np.array(im)[:, :, 3] == 0).mean() * 100
                    return im.size, alpha0  # 校验透明像素占比（正常 > 35%）
            time.sleep(min(2 ** attempt, 12))
        raise RuntimeError(f"Banana 3 failed after {max_retries} attempts: last={r.stdout} {r.stderr}")
    finally:
        for tmp in (req_file, resp_file):
            if os.path.exists(tmp):
                os.remove(tmp)
```

### 1.3 批量拆层并发与验错要点
- **并发度**：`ThreadPoolExecutor(max_workers=3)` 或 `4` 最稳，既能在 2~3 分钟跑完全部 18 项拆层，又不会触发 429 限流；支持按文件已存在自动跳过缓存（`--force` 才强制重跑）。
- **连通性 / 配额快速自检**：如遇 `HTTP 429` 或 `RESOURCE_EXHAUSTED`，检查 AI Studio 计费配额与 `limit`；如遇 `HTTP 400`，确认 `background` 为 `"TRANSPARENT"` 且输入图 base64 未损坏；切勿在日志打印完整 URL（避免泄露 `?key=`）。
- **强制 Alpha 通道校验**：每次生成后立即检查 `alpha0 = (arr[:, :, 3] == 0).mean()`，并合成深色（`#202020/#303030`）与浅色（`#D7D7D7/#F0F0F0`）双棋盘格预览图 `_preview_dark_and_light.png` 供视觉复核。

---

## 2. 主立绘（Master）核心约束（避免后期返工）

1. **画幅选 `3:4`（实出 `864×1152` RGBA）**：
   - 教训：`2:3` 过窄，长蓬蓬裙/拖尾/宽卷发极易在左右边缘被硬切；`3:4` 配合 Prompt 约束可 100% 保留完整裙摆与四边 ≥8% 安全留白。
2. **构图与比例**：
   - `6.2–6.5` 头身商业 Live2D 比例（头部比例过小会导致五官像素不足，过大则像 Q 版）。
   - 严格正面 `0°` 对称站姿，双眼平视镜头。
   - **手臂外展 `~25°–28°`**，手指与裙摆之间必须有清晰可见的纯透明空气间隙（绝不允许手贴在裙子上）。
   - **双腿并立留缝**：大腿内侧到脚踝/鞋跟之间必须留出干净空隙，方便左右腿独立切分与步行/呼吸微动。
   - **纯角色无外围杂物**：彻底移除背景、地板阴影、水印、文字及游离于轮廓外的散落星点。
3. **自动验收指标**：
   - `alpha0 = (a == 0).mean()` 通常在 `45%–60%`；
   - `bbox` 四边距画布边缘均 >20px（无顶/底/左/右触边裁切）；
   - 必生成深浅双棋盘格拼图 `_preview_dark_and_light.png` 并用 `read_file` 人工视觉复核。

---

## 3. 规范画布与头部超分裁切数学

- **逻辑规范画布**：`W = 960, H = 1280`（精确 `3:4`，对称中心线 `cx = 480.0`）。
  - 将 `864×1152` 主图居中贴入：`ox = (960 - 864) // 2 = 48`，`oy = (1280 - 1152) // 2 = 64`。
- **1:1 头部超分裁切（`FACE_BOX`）**：
  - 围绕头部与颈部中心 `cx = 480` 取正方形裁切框（示例：瑶瑶 `FACE_BOX = (292, 84, 668, 460)`，边长 `376px`），覆盖皇冠顶至锁骨饰品，用 `Image.LANCZOS` 放至 `832×832` 保存为 `face_crop_rgba.png`。
  - 喂给 `gemini-nano-banana-3` 生成 `1:1` (`1024×1024`) 原生 RGBA 拆层时，面部相对全图获得了 **`F_SCALE = 1024 / 376 ≈ 2.72×`** 的超清分辨率，睫毛丝与 9 款小嘴纤毫毕现。
  - 坐标换算公式：
    ```python
    f_to_c(fx, fy) = (FX0 + fx / F_SCALE, FY0 + fy / F_SCALE)
    c_to_f(cx, cy) = ((cx - FX0) * F_SCALE, (cy - FY0) * F_SCALE)
    ```

---

## 4. 空间锁定与遮挡补全通用条款（`SPATIAL_LOCK`）

每条拆层 Prompt 末尾都必须追加：
1. **STRICT SPATIAL LOCK**：保持目标部件与参考图 100% 相同的像素坐标、比例、线宽、配色与光影，**严禁缩放、居中、裁切、旋转或偏移**。
2. **PURE NATIVE TRANSPARENT BACKGROUND**：除指定部件外，其余全部彻底清除至 `alpha = 0`（无棋盘格、无底色、无空间投影）。
3. **CLEAN LIVE2D OVERLAP (BLEED)**：仅对明确要求补全的被遮挡边缘/发根/脖颈/后发中心做自然同画风延展，确保动画形变时不露白缝。

---

## 5. 旗舰 18 项原生 RGBA 拆层清单

按 `ThreadPoolExecutor(max_workers=4)` 并发执行（单角色总耗时约 2~3 分钟）：

| 编号 | 文件名 | 参考图 & 画幅 | 关键拆层与遮挡补全规则 |
|---|---|---|---|
| 1 | `p01_crown_and_earrings` | `face` / `1:1` | 仅留头饰/皇冠与左右耳环，三者间保留宽透明间隙（装配脚本再按 y/x 自动拆为 3 独立层） |
| 2 | `p02_hair_bangs` | `face` / `1:1` | 前刘海+额顶发冠；**无缝移除头饰并在下方补齐头顶发丝**；发梢自然尖收，无硬切线 |
| 3 | `p03_hair_side_cheeks` | `face` / `1:1` | 贴脸左右侧发（中间留大块透明脸区），顶端向上延展 ~15px 隐入额侧刘海 |
| 4 | `p04_hair_chest_locks` | `face` / `1:1` | 胸前/锁骨左右垂发，发根向上延伸至耳后 |
| 5 | `p05_eyebrows` | `face` / `1:1` | 仅留左右眉毛，补连被刘海遮断的微缝 |
| 6 | `p06_eyelashes` | `face` / `1:1` | **空心睫毛铁律**：仅留上下睫毛与双眼皮褶，**眼眶内部（虹膜/瞳孔/眼白）必须 100% 挖空至 alpha=0**，且不含眉毛 |
| 7 | `p07_eye_irises` | `face` / `1:1` | 仅留左右虹膜/瞳孔/星光高光，顶部弧线略补完整以防眼球下看时顶部露缺 |
| 8 | `p08_eye_sclera` | `face` / `1:1` | 仅留左右实心柔和眼白（顶部带极淡上眼睑投影），完全去除虹膜与睫毛 |
| 9 | `p09_face_base` | `face` / `1:1` | **全净无五官头部素体**（含脸颊腮红、双耳与干净额头/后脑轮廓），彻底去除头发/眉毛/睫毛/眼白/虹膜/鼻线/嘴巴/耳环/脖颈 |
| 10 | `p10_mouth_sheet_9` | `face` / `1:1` | **3×3 九宫格原生透明底萌系口型表**（纯画嘴，无框线、无文字、无皮肤底色），固定 9 格顺序：`[1]微笑 [2]喵喵:3 [3]傲娇へ [4]元音A [5]露齿I [6]歌唱E [7]圆嘴O [8]樱桃U [9]委屈﹏` |
| 11 | `p11_necklace` | `face` / `1:1` | 仅留颈链/领结，去除脖颈、胸前发丝与服装 |
| 12 | `p12_neck` | `face` / `1:1` | 脖颈与锁骨皮肤，**上端向上延伸至下巴内侧 +25px、下端延伸入领口**，彻底防止仰俯转头断颈 |
| 13 | `p13_torso_bodice` | `full` / `3:4` | 上衣/束腰躯干，去除手臂、袖子、颈链、胸前发与裙摆 |
| 14 | `p14_skirt_front` | `full` / `3:4` | 前层裙摆（若为前开叉/前短后长礼服，清晰保留开叉露腿区，底边完整蕾丝花边不裁切） |
| 15 | `p14b_skirt_back_train` | `full` / `3:4` | **实心后层裙拖尾/内衬**（去除双腿并无缝补齐双腿后方带自然冷色调阴影的完整裙摆，底边完整收圆） |
| 16 | `p15_arms` | `full` / `3:4` | 左右蓬袖/手臂/手套/双手，肩部略作圆润内延便于贴合躯干转动 |
| 17 | `p16_hair_back` | `full` / `3:4` | **实心无空洞大后发**：移除头、脸、躯干、服装后，**用同色系柔影发丝实心填满整个头后与背后中心区域**，绝不允许中间掏空 |
| 18 | `p17_legs` | `full` / `3:4` | 左右双腿、丝袜与鞋子，大腿上部向上延展入裙摆内部 ~35px 防止弯腿/裙摆晃动露空 |

> **可选精修**：若角色有长直发双层结构或双马尾，可将 `p16_hair_back` 拆为中层发束 + 最底层大后发；若面部自带精灵耳/兽耳，单独拆出 `p01b_ears` 挂 Physics3 物理。

---

## 6. 图像处理黄金准则（防黑边/防偏移/防噪点）

- **永远用预乘 Alpha 缩放（`premult_resize`）**：先 `rgb * alpha` 缩放再除以缩放后的 `alpha`，彻底杜绝 `cv2.resize` 直接插值 RGBA 造成的边缘黑圈/灰边。
- **连通域去噪（`clean_specks`）**：移除面积 `< 8–15 px` 的孤立游离像素点。
- **口型九宫格自动对齐**：将 3×3 九宫格中每个格子按不透明像素包围盒裁切后，按各口型的目标宽高（相对主图原嘴宽比例）精确重映射至角色嘴中心 `(mouthX, mouthY)`，同时提取纯透明安全垫边（`pad=8`），并在 `build_*_pro_rig.py` 中生成 `debug/_mouth_9_qa.png` 核验每个口型的清晰度与居中度。
