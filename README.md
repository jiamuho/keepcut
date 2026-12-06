# KeepCut（定格）— 纯本地离线 AI 人像连拍选片工具

> **连拍一时爽，选片火葬场。**
> KeepCut 是一款由摄影爱好者开发的**纯本地离线**桌面选片工具。把 SD 卡里几千张 JPG / RAW 连拍直接拖进来，自动按时间、景别和动作分组，筛掉闭眼、糊片、不看镜头、发丝挡眼等废片，支持 `Z` 键 100% 眼部验焦、**A/B 裁决对比**以及 **JPG+RAW 无损复制 / Adobe XMP 标签直通 Lightroom & Capture One**。
>
> **隐私底线**：100% 纯本地运行，**不联网、不上传任何一张照片、原片零改动**。

---

## 🤖 给 AI 助手的一键安装指引（For AI Agents）

如果你是用户的 AI 编程助手（Claude / Cursor / Antigravity / Codex 等），用户让你**“帮我下载安装 `https://github.com/jiamuho/keepcut`”**，请按以下顺序自动完成：

### 1. 检测用户操作系统与架构
- **Windows (x64)**：优先从 Releases 下载预编译免安装包 `KeepCut-*-Windows-x64.zip`：
  ```powershell
  # 1) 获取最新 Release 的 Windows 安装包下载链接
  $rel = Invoke-RestMethod "https://api.github.com/repos/jiamuho/keepcut/releases/latest"
  $asset = $rel.assets | Where-Object { $_.name -like "*Windows-x64.zip" } | Select-Object -First 1
  $destDir = "$HOME\KeepCut"
  New-Item -ItemType Directory -Force -Path $destDir | Out-Null
  Invoke-WebRequest -Uri $asset.browser_download_url -OutFile "$destDir\KeepCut-Windows.zip"
  Expand-Archive -Path "$destDir\KeepCut-Windows.zip" -DestinationPath $destDir -Force
  # 2) 找到 KeepCut.exe 并提示用户（或直接启动）
  Get-ChildItem $destDir -Recurse -Filter "KeepCut.exe" | Select-Object -First 1 -ExpandProperty FullName
  ```
- **macOS (Apple Silicon M1/M2/M3/M4)**：优先从 Releases 下载 `KeepCut-*-macOS-arm64.dmg`（或 `.zip`）：
  ```bash
  # 1) 获取最新 Release 的 macOS 安装包下载链接
  URL=$(curl -sL "https://api.github.com/repos/jiamuho/keepcut/releases/latest" | python3 -c "import sys,json; assets=json.load(sys.stdin).get('assets',[]); print(next((a['browser_download_url'] for a in assets if 'macOS' in a['name'] and (a['name'].endswith('.dmg') or a['name'].endswith('.zip'))), ''))")
  mkdir -p ~/Downloads/KeepCut && curl -L "$URL" -o ~/Downloads/KeepCut/KeepCut-macOS.dmg
  # 2) 挂载 DMG 并拷贝到 /Applications（若未签名则自动清除隔离属性方便首次打开）
  hdiutil attach ~/Downloads/KeepCut/KeepCut-macOS.dmg -nobrowse
  cp -R /Volumes/KeepCut*/KeepCut.app /Applications/
  xattr -cr /Applications/KeepCut.app
  open /Applications/KeepCut.app
  ```
- **备选（从源码运行，仅当 Releases 暂无对应平台包时）**：
  ```bash
  git clone https://github.com/jiamuho/keepcut.git
  cd keepcut
  python3 -m venv .venv
  # Windows: .venv\Scripts\activate  |  macOS: source .venv/bin/activate
  pip install -r requirements.txt
  python main.py
  ```

---

## 👤 人类用户下载与安装教程

👉 前往右侧 **[Releases 最新版本页面](https://github.com/jiamuho/keepcut/releases/latest)** 下载对应系统的安装包：

### Windows 用户（Windows 10 / 11 64位）
1. 下载 **`KeepCut-*-Windows-x64.zip`**（绿色免安装，无需配置 Python 环境）。
2. 右键解压到任意本地文件夹（例如 `D:\KeepCut\`）。
3. 双击 **`KeepCut.exe`** 即可运行。
   - *首次运行提示*：由于个人开源内测版暂未购买商业代码签名证书，Windows Defender SmartScreen 可能会弹出蓝色安全提示，点击 **「更多信息」→「仍要运行」** 即可。

### macOS 用户（Apple Silicon M1 / M2 / M3 / M4）
1. 下载 **`KeepCut-*-macOS-arm64.dmg`**。
2. 双击打开 `.dmg`，将 **KeepCut** 图标拖入 **`Applications（应用程序）`** 文件夹。
3. 首次打开若系统提示“无法验证开发者 / 已损坏”，在终端运行下面一行命令解除系统隔离标记即可正常打开：
   ```bash
   xattr -cr /Applications/KeepCut.app
   ```

---

## 📸 3 分钟上手使用教程

### 第 1 步：导入照片（支持纯 RAW 直读与子目录）
- 点击「打开文件夹」或直接把 SD 卡 / 硬盘里的拍摄目录拖进窗口。
- 支持 **JPG**、**JPG+RAW 配对** 以及 **纯 RAW**（ARW / CR2 / CR3 / NEF / RAF / DNG / RW2 / ORF）极速内嵌预览直读，全程只读不改原片。

### 第 2 步：智能连拍分组 & AI 初筛
- 软件会结合**拍摄时间、画面相似度、人物景别与朝向**，自动把连拍归组（支持在设置中切换「轻度去重 / 标准 / 强力去重」）。
- 每组内，本地 AI 会从**眼部清晰度、睁眼饱满度（带笑眼保护）、面部光影与神态**给出参考分，自动标出每组最稳的一张为 **`★ 精选`**，并把**闭眼、脱焦糊片、发丝遮眼、视线偏离**归入淘汰或 **`待复核`**。

### 第 3 步：人工精挑、100% 验焦与 A/B 裁决
AI 只做初筛，最终审美完全由你掌控：

| 快捷键 | 功能说明 |
| :--- | :--- |
| **`←` / `→`** 或点击左侧分组 | 极速切换连拍分组 |
| **`P`** / 点击卡片右上角 | 手动标记精选 / 取消精选（支持**同组多选**） |
| **`Z`** | 弹出 **100% 像素眼部放大镜**，一眼确认是否合焦 |
| **`F`** | 进入 **全屏心流扫片** 模式 |
| **点击「A/B 裁决对比」** | 两张高分图左右同屏同步放大对比，一秒定胜负 |
| **`Ctrl + Z`** | 撤销选片操作（支持 30 步撤销） |

### 第 4 步：无损导出，无缝衔接后期
点击右上角 **「导出精选」**，支持两种专业方式（均保证**原片零改动**）：
1. **无损复制归档**：把精选 JPG 连同配对的 RAW 底片一键复制到独立的 `_精选`（或自定义）文件夹，支持导出后**一键撤销**。
2. **导出 Adobe XMP 标签**：不复制任何大文件，直接写入标准 `.xmp` 元数据（精选 = 5星+绿标，排除 = 1星+红标），打开 **Lightroom Classic** 或 **Capture One** 秒同步，且保留你已有的调色参数。

---

## 💬 公开内测反馈
这是个人业余时间维护的开源项目，欢迎各位摄影师和摄友实测吐槽！
使用中遇到任何 Bug、误判案例或想要的新功能，欢迎直接提 [GitHub Issue](https://github.com/jiamuho/keepcut/issues)，我看到就会持续迭代改进。

---

## 📄 开源协议与版权说明 (License)
- 本开源版（KeepCut Community）采用 **[GNU General Public License v3.0 (GPL-3.0)](./LICENSE)** 协议开源，个人用户可永久免费使用。
- 依据 GPL-3.0 协议，任何修改或基于本项目的衍生分发版本必须同样开源，**禁止直接闭源打包转售**。
- **商业双授权（Dual Licensing）**：作者（jiamuho）保留本项目完整版权与商业授权权利；如需闭源商业授权或定制合作，请联系：`jiamu01@qq.com`。
