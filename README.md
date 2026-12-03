# ImageView 1.2.1

[![build-windows](https://github.com/Oreo0614/ImageView/actions/workflows/build-windows.yml/badge.svg)](https://github.com/Oreo0614/ImageView/actions/workflows/build-windows.yml)

面向 Windows 10 的本地 RAW / 图片快速选片器。为“拍完马上挑片”设计：打开文件夹后，照片先以相机内嵌预览秒开，随后在后台换成高质量 RAW 解码；方向键翻片，1–5 星级，P/X 留用或淘汰，C 双图对比，Delete 直接进回收站。

- GitHub：https://github.com/Oreo0614/ImageView
- 下载：https://github.com/Oreo0614/ImageView/releases

![ImageView 界面](docs/screenshot.jpg)

## 已实现

### RAW 与图片

- 使用 LibRaw（rawpy 0.28 / LibRaw 0.22.2）解码。
- 支持 `.ARW` `.SR2` `.SRF` `.CR2` `.CR3` `.CRW` `.NEF` `.NRW` `.RAF` `.ORF` `.RW2` `.PEF` `.DNG` `.3FR` `.IIQ` `.X3F` 等 30 种 RAW 后缀。
- 两级加载：先显示相机内嵌 JPEG（通常 10–75 ms），再在后台以 AHD 去马赛克 + 相机白平衡 + 高光 Blend 生成全分辨率图像。
- 放大到 100% 会自动请求全分辨率 RAW；默认“高质量 RAW 解码”开启。
- 普通图片：JPG / JPEG / PNG / WebP / BMP / TIFF / GIF / HEIC / HEIF / AVIF。
- 深色 Camera Raw 风格窗口：中央画布、右侧 EXIF / 直方图 / 评级、底部胶片栏。

### A. 星级、旗标与筛选（XMP 非破坏性）

- `1`–`5` 星级，`0` 清除；`P` 留用，`X` 淘汰，`U` 取消旗标。
- 鼠标可直接点画面左下的星级/旗标条。
- 星级写入标准 `xmp:Rating`；旗标写入 ImageView 自定义的 `imageview:Flag`，**不会覆盖** Lightroom/Camera Raw 的 `xmp:Label` 颜色标签。
- 侧车文件：与照片同 basename 的 `.xmp`，例如 `DSC_0001.ARW` → `DSC_0001.xmp`；RAW+JPEG 对共用同一个侧车。
- 写入前读取并保留已有 XMP 字段；原图、JPEG 本身都不被修改。
- 顶部漏斗菜单可以筛选：
  - 星级：全部星级、`★≥1` 到 `★≥5`
  - 旗标：全部旗标、**仅留用**、**仅淘汰**、**未标记**
  - 两组条件可以叠加，例如“留用 + ★≥3”
  - “清除全部筛选”一键恢复
- 筛选状态会记住；改星级或旗标后不再符合筛选时，自动跳到下一张。

### B. RAW+JPEG 配对与连拍分组

- 同目录同名的 RAW + JPEG（如 `DSC_0001.ARW` + `DSC_0001.JPG`）在胶片栏合并为一张，RAW 作为主图，JPEG 作为伴随文件。
- 删除配对时两个文件一起进回收站；打开方式从 JPEG 进入也会定位到这一对。
- 可在“更多”菜单关闭自动配对。
- 连拍分组：后台读取 EXIF `DateTimeOriginal`，相邻 1.8 秒内、至少 3 张的照片标成一组（最多分析 6000 张）。胶片栏显示 `B3`/`B5` 徽标，`Ctrl+←/→` 跳到上一组/下一组。
- 可在“更多”菜单关闭连拍分析；该过程只读 EXIF，不修改文件。

### C. 双图对比

- 按 `C` 或点顶部对比按钮进入；有 2 张选中时对比选中的两张，否则对比当前与下一张。
- **拖拽对比**：从胶片栏把一张照片拖到画面左半边或右半边，松手即进入双图对比。
  - 当前只有一张图：拖到左边时新照片做 A、当前照片做 B；拖到右边则相反。
  - 已经处于对比：拖到左半边替换 A，拖到右半边替换 B；拖到另一侧的照片上会交换 A/B。
- 左右两个画布共享缩放与平移：一边滚轮缩放/拖动，另一边同步。
- `←` / `→` 更换右侧候选；`Enter` 交换 A/B；`Esc` 或 `C` 退出。
- 对比模式下 `Delete` 会提示先退出，避免误删。

![拖拽到左/右半边组建对比](docs/drag-compare.jpg)

### D. 大文件夹性能

- **磁盘缩略图缓存**：`%LOCALAPPDATA%\ImageView\cache\thumbs`，键包含路径/修改时间/大小，默认上限约 420 MB。
- **邻片预解码**：方向键切换时预取前后各 4 张预览；当前 RAW 全解码完成后，空闲 1.8 秒会后台预解码下一张 RAW。
- **内存分级**：根据物理内存自动设置全分辨率缓存（8 GB 320 MB / 16 GB 520 MB / 32 GB 900 MB / 48 GB 1.4 GB），并按字节 LRU 淘汰。
- 文件夹扫描、缩略图、RAW 解码、连拍分析都在后台线程；UI 不阻塞。
- “更多 → 清理缩略图缓存”可随时清理。

### 其他

- **删除**：`Delete` 直接移入 Windows 回收站，无二次确认；支持单选、批量、RAW+JPEG 对。删除失败会提示原因，不会静默永久删除。
- **切换**：`←` `→` 切换；胶片栏单击、Ctrl 多选、Shift 连选。
- **缩放 / 平移**：鼠标滚轮以指针为中心缩放；放大后左键拖动平移；`Space` 或双击切换“适应 / 100%”；`Ctrl+1` 到 1:1。
- **打开方式**：首次运行打包版会自动注册到当前用户的右键“打开方式”（仅 HKCU，不需要管理员，不抢默认关联），并添加文件夹右键“用 ImageView 打开”。移动程序位置后重新运行一次即可修复路径。
- **拖放**：可拖入单张、多选文件或整个文件夹；文件夹会递归扫描（最多 4 层，跳过系统/隐藏目录）。
- **单实例**：多次“打开方式”会把文件转发到已打开的窗口，不重复开进程。
- **隐私**：全部本地处理，不上传照片，不修改原图或 JPEG；只在用户评分/旗标时写入 `.xmp` 侧车。

## 直接使用

从 Releases 下载 `ImageView-1.2.1-Setup.exe`：

1. 双击安装包，选择安装目录。
2. 可选创建桌面快捷方式、加入图片右键“打开方式”。
3. 安装完成后可直接从桌面或开始菜单启动，也可以直接拖照片/文件夹进窗口。
4. 卸载：**设置 → 应用 → 应用和功能**（Win11 为“已安装的应用”）→ ImageView → 卸载，或使用安装目录里的 `unins000.exe`。

便携版：解压 `ImageView-1.2.1-win64.zip`，双击 `安装 ImageView.cmd`，或直接运行 `ImageView.exe`。

安装版默认路径：`%LOCALAPPDATA%\Programs\ImageView\ImageView.exe`。在开发机上如果存在 `D:\Code\Tools\ImageView`，安装器默认使用 `D:\Code\Tools\ImageView\App`，安装目录可在向导中修改。

> **请保留整个 `ImageView` 文件夹**（`ImageView.exe` 与 `_internal` 必须在一起）。只复制 exe 会缺少 Qt / LibRaw 运行库。
>
> 第一次运行会写入 `HKCU\Software\Classes` 下的打开方式注册项。卸载脚本会移除它们，照片和 XMP 不会被删除。
>
> 发布包未做代码签名，Windows SmartScreen 若提示“未知发布者”，选择“更多信息 → 仍要运行”即可。程序只在本机运行，不联网上传照片。

## 快捷键

| 按键 | 功能 |
| --- | --- |
| `←` / `→` | 上一张 / 下一张；对比模式换右侧候选 |
| `1`–`5` | 设置 1–5 星 |
| `0` | 清除星级 |
| `P` / `X` / `U` | 留用 / 淘汰 / 取消旗标 |
| `C` | 进入 / 退出双图对比 |
| 从胶片栏拖到画面左/右 | 进入对比或替换 A/B |
| `Enter` | 对比模式交换 A/B |
| `Ctrl+←` / `Ctrl+→` | 上一组 / 下一组连拍 |
| `Delete` | 删除选中照片；无确认，进入回收站 |
| 鼠标滚轮 | 以指针位置缩放 |
| 放大后左键拖动 | 平移 |
| `Space` / 双击 | 适应窗口 ↔ 100% |
| `Ctrl+1` | 实际像素 1:1 |
| `I` | 显示 / 隐藏信息面板 |
| `F11` | 全屏 |
| `Esc` | 退出对比 / 全屏 / 清除批量选择 |
| `Ctrl+O` | 打开照片 |
| `Ctrl+Shift+O` | 打开文件夹 |
| `F5` | 刷新文件夹 |

## 从源码运行 / 构建

环境：Windows 10 x64、Python 3.11、已安装 Visual C++ 运行库（PyQt5 / rawpy 轮子自带所需 DLL）。

```powershell
python -m pip install PyQt5 rawpy pillow pillow-heif exifread send2trash pyinstaller
python app.py
```

打包：

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

构建脚本会自动创建干净的 `.venv`（避免 Anaconda 里旧 `pathlib` 等包干扰 PyInstaller），并把 README、安装/卸载脚本和截图复制进发布目录。

输出：`dist\ImageView\ImageView.exe`（onedir，启动快；整目录即为便携版）。

## 设计取舍

- **不做目录导入 / 相册数据库**：打开即看，关闭即走，符合快速选片。
- **先预览后全解码**：RAW 的相机 JPEG 足够判断构图和表情，避免每按一次方向键都等 1–2 秒去马赛克。
- **全分辨率解码读取到内存后再解**：避免解码期间占用源文件句柄，保证随时可以 Delete 进回收站。
- **不做默认文件关联**：只加入“打开方式”，不劫持用户的默认看图程序。
- **XMP 只增不改**：只写 `xmp:Rating` 和 `imageview:Flag`，保留已有 XMP 字段；删除照片不会删除侧车，避免误删其他软件的元数据。
- **连拍分组只读 EXIF**：不生成数据库，不需要导入，关掉开关即恢复平铺。

## 调研参考

实现前对比了这些同类项目 / 产品，主要借鉴它们的交互与加载策略，没有直接复制代码：

- [RAWviewer](https://github.com/markyip/RAWviewer)：Python + Qt，内嵌 JPEG 优先、后台全分辨率、胶片栏、回收站删除。
- [Facet](https://github.com/ncoevoet/facet)：Web 端 AI 辅助选片，胶片栏与快速筛选思路。
- [LUMEN RAW](https://github.com/hety0211/lumen-raw)：轻量 RAW 浏览。
- [Shadow](https://github.com/glenzli/shadow)：本地优先的图库 / 选片工作区。
- FastRawViewer、Photo Mechanic、Adobe Camera Raw：专业选片器的信息层级与深色界面参考。

## 已知边界

- RAW 支持范围跟随 LibRaw 版本；非常新的机身或特殊压缩 RAW 可能只能显示内嵌预览，遇到时程序会保留预览而不是变成灰块。
- 某些网络盘 / 非 NTFS 盘没有回收站，`send2trash` 可能失败；程序会提示，不会静默删除。
- GIF 只显示第一帧。
- 文件夹递归最多 4 层、单次最多约 4 万张，避免误拖整个磁盘造成卡死。
- 连拍分析最多读取 6000 张的 EXIF；更大的文件夹会跳过并提示。

## 测试

```powershell
python tests\test_ui.py
python tests\test_features.py
```

`test_ui.py` 验证方向键、滚轮缩放、拖动、单片/批量删除、RAW 全分辨率加载；`test_features.py` 验证 XMP 星级/旗标/筛选、RAW+JPEG 配对、连拍分组、双图对比同步缩放、拖拽对比、磁盘缩略图缓存和配对删除。

## 许可证

本项目以 **GNU GPL v3** 发布：见 [LICENSE](LICENSE)。

原因是本项目使用 PyQt5，PyQt5 的 GPLv3 版本要求衍生作品同样以 GPLv3 分发。若你希望闭源商业分发，需要购买 PyQt 商业许可证，或迁移到 PySide6（LGPL）等方案。第三方组件许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

安装包由 Inno Setup 生成；Inno Setup 对非商业使用免费，商业分发需按其要求购买许可证。

