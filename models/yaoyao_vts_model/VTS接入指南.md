# 「瑶瑶 · 冰蓝星穹公主」VTube Studio (VTS) 完整接入指南

本目录已包含**直接编译完成的原生 Live2D Cubism v3.03 `.moc3` 模型**（免开 Cubism Editor、免手动绑网格）以及可选的 Cubism 54 层精修源 PSD！

---

## 方式一：原生直导 VTube Studio（推荐，30 秒直接开播！）

1. 将整个 `yaoyao_vts_package` 文件夹复制到 VTube Studio 的模型目录：
   - Windows Steam 默认路径：`C:\Program Files (x86)\Steam\steamapps\common\VTube Studio\VTube Studio_Data\StreamingAssets\Live2DModels\yaoyao_vts_package`
   - 或在 VTS 中点击左侧人物图标 → **「导入你自己的模型」** → **「打开文件夹」**，将本文件夹粘贴进去。
2. 回到 VTS 点刷新，即可直接看到 **「瑶瑶 · 冰蓝星穹公主 (54层Pro)」** 并一键加载！
3. 本包已原生内建：
   - `yaoyao.moc3`：原生 Cubism v3.03 二进制模型（57 个网格含动态腮红与透刘海眉、18 组 3D 分部件变形器、四拆睫毛零跳变闭眼、9 款手绘萌系口型、防三白眼校准眼球、原生眼白/刘海/颈影蒙版）
   - `texture_00.png`：4096×4096 全高清防黑边 RGB 扩色透明贴图图集
   - `yaoyao.model3.json` & `yaoyao.cdi3.json`：Cubism 3 清单与中文参数名
   - `yaoyao.physics3.json`：前发/侧发/胸发/后发/点头弹跳/耳坠/裙摆/脸颊 Q 弹物理
   - `yaoyao.vtube.json` + `expressions/*.exp3.json`：18 组面捕参数绑定 + `F1–F10` 全部 10 套表情快捷键（`N0` 一键清除）

---

## 方式二：零安装直开单文件 HTML + VTS WebSocket 实时面捕 / OBS 透明推流

双击上一级目录的 `yaoyao_live2d_pro_standalone.html`（无需服务器），点击右上角 **「直连 VTS」**（VTS 设置开启 API 插件开关 `ws://127.0.0.1:8001`）即可 60FPS 同步 VTS 摄像头/iPhone 面捕；加参数 `?overlay=1&bg=transparent&vts=1` 可直接作为 OBS 透明浏览器源使用。

---

## 方式三：导入 Live2D Cubism Editor 深度二次精修

若希望继续在 Cubism Editor 中手工微调网格、新增换装或动作，直接将本目录内 54 层规范分组的 `yaoyao_live2d_cubism_pro.psd`（`960×1280` RGBA）拖入 Live2D Cubism Editor 即可编辑。
