#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#Analyzer网页播放器:
#  - 在板栗网页播放器基础上，网页端新增 Web Audio API 的 FFT 频谱分析 + Canvas 绘制
#  - 播放仍使用 HTML <audio> 标签（通过 MediaElementSource 接入 AnalyserNode）
#  - config.txt 新增可配置项：fft_size、bars
#  - 保留板栗网页播放器的全部特性：外部 config.txt 配置目录、ThreadingHTTPServer、
#    Range 流式分片、文件列表 API、封面解析等
#
#config.txt 格式示例（均为可选，绝对路径）：
#    music_dir=/storage/emulated/0/Music
#    fft_size=2048
#    bars=64
#
#注意：music_dir 请使用绝对目录，而非相对目录。
#仅支持Python3.7及以上版本。

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import os
import re
import json
import urllib.parse

CONFIG_FILE = 'config.txt'

MUSIC_DIR = 'my-music'
FFT_SIZE = 2048
BARS = 64


def resolve_music_path(path):
    path = path.strip()
    if re.match(r'^[a-zA-Z]:[/\\]', path):
        return os.path.normpath(path)
    elif path.startswith('/'):
        return os.path.normpath(path)
    else:
        return os.path.normpath(os.path.join(os.getcwd(), path))


def load_config():
    global MUSIC_DIR, FFT_SIZE, BARS
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip().lower()
                        value = value.strip()
                        if key == 'music_dir':
                            MUSIC_DIR = resolve_music_path(value)
                        elif key == 'fft_size':
                            try:
                                v = int(value)
                                v = max(256, min(32768, v))
                                v = 2 ** (v.bit_length() - 1) if (v & (v - 1)) else v
                                FFT_SIZE = v
                            except ValueError:
                                print(f'W: fft_size 值非法，使用默认 {FFT_SIZE}')
                        elif key == 'bars':
                            try:
                                BARS = max(8, min(512, int(value)))
                            except ValueError:
                                print(f'W: bars 值非法，使用默认 {BARS}')
            print(f'CONFIG FILE IS: {CONFIG_FILE}')
            print(f'MUSIC DIR: {MUSIC_DIR}')
            print(f'FFT SIZE : {FFT_SIZE}')
            print(f'BARS     : {BARS}')
        else:
            print(f'Not find {CONFIG_FILE}, Use Default dir: {MUSIC_DIR}')
            MUSIC_DIR = os.path.normpath(os.path.join(os.getcwd(), MUSIC_DIR))
    except Exception as e:
        print(f'E: Read "config.txt" Error: {e}')
        MUSIC_DIR = os.path.normpath(os.path.join(os.getcwd(), 'my-music'))


load_config()

CLIENT_CONFIG = {'fftSize': FFT_SIZE, 'bars': BARS}

print(f'Music dir(Confirmed): {MUSIC_DIR}')

HTML_PAGE = f'''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Analyzer网页播放器</title>
</head>
<body>
<audio id="player" controls style="width:100%;max-width:600px;"></audio>
<br>
<div id="cover"></div>
<div id="filename"></div>
<br>
<canvas id="visualizer" style="width:600px;height:180px;border:1px solid #000;"></canvas>
<br>
<bars>柱状数量
<input type="range" id="barsRange" min="8" max="256" step="1">
<span id="barsVal"></span>
灵敏度
<input type="range" id="sensRange" min="0.5" max="3" step="0.1" value="1.4">
<span id="sensVal">1.4</span>
平滑
<input type="range" id="smoothRange" min="0" max="0.95" step="0.05" value="0.8">
<span id="smoothVal">0.8</span>
</bars>
<br>
<div id="filelist"></div>
<br>
<div id="debug" style="white-space:pre-wrap;font-family:monospace;background:#f4f4f4;padding:8px;"></div>
<script type="module">
import {{ parseBlob }} from 'https://cdn.jsdelivr.net/npm/music-metadata@9/+esm';

const CLIENT_CONFIG = {json.dumps(CLIENT_CONFIG)};

const player = document.getElementById('player');
const coverBox = document.getElementById('cover');
const nameBox = document.getElementById('filename');
const fileListDiv = document.getElementById('filelist');
const debugDiv = document.getElementById('debug');
const canvas = document.getElementById('visualizer');
const canvasCtx = canvas.getContext('2d');
const barsRange = document.getElementById('barsRange');
const barsVal = document.getElementById('barsVal');
const sensRange = document.getElementById('sensRange');
const sensVal = document.getElementById('sensVal');
const smoothRange = document.getElementById('smoothRange');
const smoothVal = document.getElementById('smoothVal');

let debugInfo = [];
let currentAbortController = null;

let audioCtx = null;
let analyser = null;
let sourceNode = null;
let freqData = null;
let visualBars = CLIENT_CONFIG.bars;
let rafId = null;

function showDefaultCover() {{
  coverBox.innerHTML = '<img src="/default/No-Cover.webp" style="max-width:300px;">';
}}
function setCover(pic) {{
  if (pic) {{
    const url = URL.createObjectURL(new Blob([pic.data], {{ type: pic.format }}));
    coverBox.innerHTML = '<img src="' + url + '" style="max-width:300px;">';
  }} else {{
    showDefaultCover();
  }}
}}

function ensureAudioGraph() {{
  if (!audioCtx) {{
    const AC = window.AudioContext || window.webkitAudioContext;
    audioCtx = new AC();
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = CLIENT_CONFIG.fftSize;
    analyser.smoothingTimeConstant = parseFloat(smoothRange.value);
    freqData = new Uint8Array(analyser.frequencyBinCount);
    sourceNode = audioCtx.createMediaElementSource(player);
    sourceNode.connect(analyser);
    analyser.connect(audioCtx.destination);
    debugInfo.push('[音频] Web Audio 图已建立 fftSize=' + analyser.fftSize + ', bins=' + analyser.frequencyBinCount);
  }}
  if (audioCtx.state === 'suspended') {{
    audioCtx.resume();
  }}
}}

// 高分屏缩放：CSS 尺寸保持不变，位图按 devicePixelRatio 放大，再缩放绘图坐标系
function setupCanvas() {{
  const dpr = window.devicePixelRatio || 1;
  const cssW = parseFloat(getComputedStyle(canvas).width) || canvas.clientWidth || 600;
  const cssH = parseFloat(getComputedStyle(canvas).height) || canvas.clientHeight || 180;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);
  canvasCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  debugInfo.push('[画布] CSS ' + cssW + 'x' + cssH + ', DPR ' + dpr +
                 ', 位图 ' + canvas.width + 'x' + canvas.height);
}}

function drawSpectrum() {{
  rafId = requestAnimationFrame(drawSpectrum);
  const w = parseFloat(getComputedStyle(canvas).width);
  const h = parseFloat(getComputedStyle(canvas).height);
  canvasCtx.clearRect(0, 0, w, h);
  if (!analyser) return;
  analyser.getByteFrequencyData(freqData);
  const usableBins = Math.floor(freqData.length * 0.7);
  const sensitivity = parseFloat(sensRange.value);
  const barCount = visualBars;
  const gap = 1;
  const barWidth = (w - gap * (barCount - 1)) / barCount;
  for (let i = 0; i < barCount; i++) {{
    let startBin = Math.floor((i / barCount) * usableBins);
    let endBin = Math.floor(((i + 1) / barCount) * usableBins);
    if (endBin <= startBin) endBin = startBin + 1;
    let max = 0;
    for (let b = startBin; b < endBin && b < usableBins; b++) {{
      if (freqData[b] > max) max = freqData[b];
    }}
    let value = (max / 255) * sensitivity;
    if (value > 1) value = 1;
    const barHeight = value * h;
    canvasCtx.fillStyle = '#000';
    canvasCtx.fillRect(i * (barWidth + gap), h - barHeight, barWidth, barHeight);
  }}
}}

setupCanvas();
window.addEventListener('resize', () => {{ setupCanvas(); }});

function playFile(path) {{
  if (currentAbortController) {{
    currentAbortController.abort();
    currentAbortController = null;
  }}
  player.pause();
  player.removeAttribute('src');
  player.load();
  const fileName = decodeURIComponent(path.substring(path.lastIndexOf('/') + 1));
  nameBox.textContent = fileName;
  showDefaultCover();
  currentAbortController = new AbortController();
  fetch(path, {{ signal: currentAbortController.signal }})
    .then(response => {{
      if (!response.ok) return;
      ensureAudioGraph();
      player.src = path;
      player.load();
      player.play().catch(err => console.warn('播放被浏览器拦截:', err));
      if (!rafId) drawSpectrum();
      response.clone().blob()
        .then(blob => parseBlob(blob))
        .then(meta => setCover(meta.common.picture && meta.common.picture[0]))
        .catch(() => showDefaultCover());
    }})
    .catch(err => {{
      if (err.name !== 'AbortError') {{
        console.warn('加载失败:', err);
        showDefaultCover();
      }}
    }});
  document.querySelectorAll('#filelist a').forEach(a => {{
    a.style.fontWeight = (a.dataset.path === path) ? 'bold' : 'normal';
  }});
}}

player.addEventListener('play', () => {{ ensureAudioGraph(); if (!rafId) drawSpectrum(); }});
player.addEventListener('pause', () => {{ if (rafId) {{ cancelAnimationFrame(rafId); rafId = null; }} }});
player.addEventListener('ended', () => {{ if (rafId) {{ cancelAnimationFrame(rafId); rafId = null; }} }});

async function loadFileList() {{
  try {{
    const res = await fetch('/api/list');
    if (!res.ok) {{ debugInfo.push('[错误] 获取文件列表失败: HTTP ' + res.status); return []; }}
    return await res.json();
  }} catch (err) {{
    debugInfo.push('[错误] 获取文件列表失败: ' + err.message);
    return [];
  }}
}}

barsRange.value = CLIENT_CONFIG.bars;
barsVal.textContent = CLIENT_CONFIG.bars;
visualBars = CLIENT_CONFIG.bars;
barsRange.addEventListener('input', () => {{ visualBars = parseInt(barsRange.value, 10); barsVal.textContent = visualBars; }});
sensRange.addEventListener('input', () => {{ sensVal.textContent = sensRange.value; }});
smoothRange.addEventListener('input', () => {{
  smoothVal.textContent = smoothRange.value;
  if (analyser) analyser.smoothingTimeConstant = parseFloat(smoothRange.value);
}});

(async () => {{
  debugInfo.push('正在通过API获取文件列表...');
  const files = await loadFileList();
  if (files.length === 0) {{
    fileListDiv.textContent = '未找到音频文件';
    debugInfo.push('未找到任何音频文件');
  }} else {{
    fileListDiv.innerHTML = '';
    files.forEach(file => {{
      const link = document.createElement('a');
      link.href = '#';
      link.textContent = file.name;
      link.dataset.path = file.path;
      link.style.display = 'inline-block';
      link.style.marginBottom = '4px';
      link.addEventListener('click', (e) => {{ e.preventDefault(); playFile(file.path); }});
      fileListDiv.appendChild(link);
      fileListDiv.appendChild(document.createElement('br'));
    }});
    debugInfo.push('找到 ' + files.length + ' 个音频文件');
  }}
  let out = '===== 调试输出 =====\\n';
  out += '音频目录: {MUSIC_DIR}\\n';
  out += 'FFT 点数: ' + CLIENT_CONFIG.fftSize + '\\n';
  out += '柱状数量: ' + CLIENT_CONFIG.bars + '\\n';
  out += '音频文件: ' + files.length + ' 个\\n';
  out += '──────────────────────────\\n';
  out += debugInfo.join('\\n');
  debugDiv.textContent = out;
}})();
</script>
</body>
</html>'''


class MusicStreamingHandler(SimpleHTTPRequestHandler):
    AUDIO_EXTS = {'.mp3', '.flac', '.ogg', '.wav', '.m4a', '.aac', '.opus'}

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Range')
        self.end_headers()

    def translate_path(self, path):
        if path.startswith('/api/'):
            return path
        path = path.split('?', 1)[0]
        path = path.split('#', 1)[0]
        path = urllib.parse.unquote(path)
        path = os.path.normpath(path)
        words = [w for w in path.split('/') if w]
        if words and words[0] == 'my-music':
            rel_path = '/'.join(words[1:])
            return os.path.join(MUSIC_DIR, rel_path)
        return os.path.join(os.getcwd(), path.lstrip('/'))

    def scan_directory(self, dir_path, max_depth=5):
        audio_files = []
        if not os.path.exists(dir_path):
            return audio_files

        def _scan(current_path, depth):
            if depth > max_depth:
                return
            try:
                entries = os.listdir(current_path)
            except (PermissionError, OSError):
                return
            for entry in sorted(entries):
                full_path = os.path.join(current_path, entry)
                if os.path.isdir(full_path):
                    _scan(full_path, depth + 1)
                elif os.path.isfile(full_path):
                    _, ext = os.path.splitext(entry.lower())
                    if ext in self.AUDIO_EXTS:
                        rel_path = os.path.relpath(full_path, MUSIC_DIR)
                        rel_path = rel_path.replace('\\', '/')
                        audio_files.append({
                            'name': entry,
                            'path': '/my-music/' + rel_path,
                        })
        _scan(dir_path, 0)
        return audio_files

    def do_GET(self):
        try:
            parsed_path = urllib.parse.urlparse(self.path)
            path = parsed_path.path

            if path in ('/', '/index.html', '/music-player.html'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(HTML_PAGE.encode('utf-8'))
                return

            if path == '/api/list':
                files = self.scan_directory(MUSIC_DIR)
                body = json.dumps(files, ensure_ascii=False).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path.startswith('/default/'):
                file_path = os.path.join(os.getcwd(), path.lstrip('/'))
                if os.path.isfile(file_path):
                    self.send_response(200)
                    self.send_header('Content-Type', self.guess_type(file_path))
                    self.send_header('Content-Length', str(os.path.getsize(file_path)))
                    self.send_header('Cache-Control', 'public, max-age=86400')
                    self.end_headers()
                    with open(file_path, 'rb') as f:
                        self.copyfile(f, self.wfile)
                    return
                self.send_error(404)
                return

            if path == '/favicon.ico':
                self.send_response(302)
                self.send_header('Location', '/default/favicon.ico')
                self.end_headers()
                return

            file_path = self.translate_path(self.path)
            range_header = self.headers.get('Range')

            if os.path.isdir(file_path):
                try:
                    super().do_GET()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
                return

            if os.path.isfile(file_path) and range_header:
                try:
                    file_size = os.path.getsize(file_path)
                    range_match = re.match(r'bytes=(\d+)-(\d*)', range_header)
                    if not range_match:
                        self._send_whole_file(file_path)
                        return
                    start = int(range_match.group(1))
                    end_str = range_match.group(2)
                    chunk_size = max(131072, file_size // 30)
                    end = (min(int(end_str), file_size - 1) if end_str
                           else min(start + chunk_size - 1, file_size - 1))
                    if start >= file_size or end >= file_size or start > end:
                        self.send_response(416)
                        self.send_header('Content-Range', f'bytes */{file_size}')
                        self.end_headers()
                        return
                    content_length = end - start + 1
                    self.send_response(206)
                    self.send_header('Content-Type', self.guess_type(file_path))
                    self.send_header('Content-Range', f'bytes {start}-{end}/{file_size}')
                    self.send_header('Content-Length', str(content_length))
                    self.end_headers()
                    with open(file_path, 'rb') as f:
                        f.seek(start)
                        remaining = content_length
                        while remaining > 0:
                            data = f.read(min(102400, remaining))
                            if not data:
                                break
                            try:
                                self.wfile.write(data)
                            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                                return
                            remaining -= len(data)
                    return
                except Exception as e:
                    print(f'处理 Range 请求出错: {e}')
                    self.send_error(500, f'Server Error: {e}')
                    return

            if os.path.isfile(file_path):
                self._send_whole_file(file_path)
                return

            try:
                super().do_GET()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _send_whole_file(self, file_path):
        try:
            self.send_response(200)
            self.send_header('Content-Type', self.guess_type(file_path))
            self.send_header('Content-Length', str(os.path.getsize(file_path)))
            self.end_headers()
            with open(file_path, 'rb') as f:
                self.copyfile(f, self.wfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


if __name__ == '__main__':
    port = 55556
    server = ThreadingHTTPServer(('0.0.0.0', port), MusicStreamingHandler)
    print('Server Start')
    print(f'http://0.0.0.0:{port}')
    print(f'Server directory: {os.getcwd()}')
    print(f'Music dir : {MUSIC_DIR}')
    print(f'FFT size  : {FFT_SIZE}')
    print(f'Bars      : {BARS}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nSERVER STOP!!')
        server.server_close()
