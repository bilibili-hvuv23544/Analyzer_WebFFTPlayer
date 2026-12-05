# Analyzer_WebFFTPlayer

## 概述

基于 Python HTTP 服务器与 Web Audio API 的本地音乐播放与频谱可视化工具。用户在手机或电脑浏览器中打开网页，即可浏览指定目录下的音乐文件并在线播放，同时获得实时 FFT 频谱柱状图。

## 核心特性

- 本地音乐目录浏览与播放，无需安装额外客户端
- 基于 HTML5 Audio 标签播放音乐，兼容主流浏览器
- 基于 Web Audio API 的 AnalyserNode 进行 FFT 频谱分析
- Canvas 绘制实时频谱柱状图，支持高分屏缩放
- 支持 Range 请求分片流式传输，大文件快速拖动定位
- 通过外部 config.txt 配置文件设定音乐目录、FFT 参数等

## 依赖

- Python 3.7+
- 现代浏览器（Chrome / Firefox / Safari / Edge）

## 配置文件 config.txt

在程序同目录下创建 config.txt，格式如下：

music_dir=/storage/emulated/0/Music

fft_size=2048

bars=64


参数说明：

- music_dir：音乐文件夹的绝对路径，必填
- fft_size：FFT 采样点数，有效范围 256 ~ 32768，必须为 2 的幂，默认 2048
- bars：频谱柱数量，有效范围 8 ~ 512，默认 48

## 启动方法

在命令行中运行：

python3 Analyzer_WebFFTPlayer.py

启动后，服务默认监听 0.0.0.0:55556。在浏览器中访问 http://设备IP:55556 即可进入播放界面。

## 使用方法

1. 页面加载后，自动显示音乐目录下的所有 mp3 / flac / wav / ogg / m4a 文件
2. 点击任意文件名开始播放，当前播放项以粗体标识
3. 频谱画布下方提供三个调节滑块：
   - 柱状数量：动态调整显示的频谱柱数量（8 ~ 256）
   - 灵敏度：放大或缩小频谱振幅（0.5 ~ 3.0）
   - 平滑度：控制频谱动画的过渡平滑程度（0 ~ 0.95）
4. 点击播放中的文件可暂停 / 继续
5. 播放停止后频谱动画自动暂停以节省性能

## 技术架构

后端：

- Python http.server 模块构建 ThreadingHTTPServer
- 多线程处理并发请求，断连时抑制 BrokenPipeError
- 静态资源内嵌于 Python 源码，单文件部署
- 文件列表接口 /api/list 扫描 music_dir 下所有音频文件
- Range 分片：按文件总大小动态切分为 30 段，每段最小 128KB，响应 206 Partial Content
- (人写的)封面图提取: 通过npm包:https://cdn.jsdelivr.net/npm/music-metadata@9/+esm
- 默认封面图 /default/ 在内存中缓存一天

前端：

- HTML5 Audio 标签负责解码与播放
- Web Audio API 的 AudioContext.createMediaElementSource 将音频流接入分析器
- AnalyserNode 以 getByteFrequencyData 获取频域数据
- Canvas 2D API 绘制柱状频谱，使用 requestAnimationFrame 驱动动画
- window.devicePixelRatio 适配 Retina 屏幕，CSS 尺寸与物理像素分离

## 注意事项

- 浏览器自动播放策略要求 AudioContext 在用户手势中创建，首次点击文件时会建立音频链路
- 如果页面无法访问，检查防火墙是否放行 55556 端口
- 音乐文件路径中请勿包含中文或特殊字符，部分系统下可能导致扫描失败
- 程序默认绑定 0.0.0.0，局域网内其他设备也可访问

文档由AI编写。程序协议MIT License