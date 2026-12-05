# 小肥猴 H3-tela Studio

给 [tela](https://github.com/sfumato-ai/tela)（MiniMax-H3 推理引擎）做的本地工作台：一个窗口里做多图参考生视频、首尾帧、人物替换、生图，带素材管理、历史记录和在线更新。Windows 10/11 64 位，NVIDIA 显卡。

免费，仅限非商业使用。

## 下载

到 [Releases](https://github.com/FX-FeiHou/H3-tela-Studio/releases/latest) 下载 `H3-tela-Studio-Win-<版本>-full.zip`，解压后双击 `小肥猴H3-tela Studio.exe`。

模型不在包里：

- 把模型包解压到程序文件夹里的 `models`（结构和 ComfyUI 的 `models` 一样），或者
- 在 设置 → 模型目录 里填已有的 ComfyUI `models` 文件夹。

需要的模型：

| 位置 | 文件 |
| --- | --- |
| `text_encoders/` | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` |
| `vae/` | `minimax_h3_video_vae_int8_convrot.safetensors`、`minimax_h3_audio_vae_fp32.safetensors`，生图另需 `minimax_h3_image_vae_fp16.safetensors` |
| `diffusion_models/` | 剪枝版（pruned）主模型，如 `minimax_h3_ref2va_pruned_int8_convrot`、`minimax_h3_fl2va_pruned_int8_convrot`、`minimax_h3_image_pruned_bf16` |
| `loras/` | 加速 LoRA 等，按需 |

文本编码器和 VAE 的文件名不完全一样（比如 uncensored 版、放在子文件夹里）也能认。

## 更新

设置 → 软件更新 → 检查更新。只换程序文件，`models`、素材、成片、设置不动；装到一半出错会自动回滚。没有网络时可以「从本地更新包安装」（Releases 里的 `H3-tela-Studio-<版本>-update.zip`）。

## 源码

- `webui/`：后台（`server.py`，只用 Python 标准库）和页面（`static/`）
- `tools/launcher/`：启动器（C# WinForms + WebView2，用系统自带的 `csc.exe` 编译）
- `tools/make_release.py`、`tools/build_update.py`：打完整包和更新包，见 [tools/发布说明.md](tools/发布说明.md)

直接跑源码：把 tela 的 Windows 发行包解压到仓库根目录（得到 `bin/`、`assets/` 等），然后 `python webui/server.py`。

更新包带 RSA 签名，私钥不在仓库里。自己改了再分发的话，`python tools/launcher/build.py` 会生成你自己的密钥，并且要把 `webui/update-sources.json` 换成你自己的地址。

## 第三方组件

见 [third_party/NOTICE.md](third_party/NOTICE.md)。tela 按 Sfumato Source-Available Community License，FFmpeg 按 GPLv3。
