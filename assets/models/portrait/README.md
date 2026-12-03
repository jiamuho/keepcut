# 本地主体质检模型

二进制文件不提交到 Git，`manifest.json` 固定文件大小、SHA-256 和下载地址。运行时先校验再加载；缺失、损坏、初始化失败均进入待复核，不把旧缓存当成合格，也不会在分析照片时自动下载。

安装已下载文件：

```powershell
.\.venv\Scripts\python.exe tools\setup_portrait_models.py --source <模型目录>
```

从清单中的上游地址安装：

```powershell
.\.venv\Scripts\python.exe tools\setup_portrait_models.py
```

来源与模型说明：

- [MediaPipe Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker/python)：面部结构、眼睑和朝向。
- [Open Model Zoo open-closed-eye-0001](https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/public/open-closed-eye-0001)：眼部像素分类。当前固定权重的输出第 0 类为 closed、第 1 类为 open；已经用眼部样本及官方演示逻辑交叉核对。分数不能当作校准概率。
- [MediaPipe SelfieMulticlass](https://developers.google.com/edge/mediapipe/solutions/vision/image_segmenter)：头发、面部皮肤、衣物和配饰区域。官方模型卡标明 Apache-2.0；不输出眼睛类别，面部区域得分不代表眼睛睁开。

此前实验的 `face_parsing_resnet18.onnx` 不再加载，也不进入任何测试版发布包；本机已有旧文件予以保留。发布使用的模型来源、许可证和 SHA-256 另见 `packaging/model_sources.json`，上游许可和模型卡随包提供。

模型通过内存字节加载，支持中文路径。没有照片上传接口，也没有启用实验审美线性头。
