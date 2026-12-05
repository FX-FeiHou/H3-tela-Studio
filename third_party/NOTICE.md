# 第三方组件

完整包里带了下面这些别人的东西，各按各的许可：

| 组件 | 在包里的位置 | 许可 | 来源 |
| --- | --- | --- | --- |
| tela（MiniMax-H3 推理引擎） | `bin/`、`assets/`、`presets/`、`lib/`、`include/` | Sfumato Source-Available Community License v1.0（`bin/LICENSE-tela.txt`）。个人和非商业可用；商业主体有营收和融资上限，详见许可原文 | https://github.com/sfumato-ai/tela |
| FFmpeg（gyan.dev full build） | `ffmpeg/` | GPLv3（`ffmpeg/LICENSE.txt`），源码和构建信息见 `ffmpeg/README.txt` | https://www.gyan.dev/ffmpeg/builds/ |
| Python 3.10 embeddable | `python/` | PSF License（`python/LICENSE.txt`） | https://www.python.org |
| Microsoft WebView2 SDK | `desktop/lib/` | 见 `desktop/lib/WebView2-LICENSE.txt` | https://www.nuget.org/packages/Microsoft.Web.WebView2 |
| Inter、JetBrains Mono、Space Grotesk 字体 | `webui/static/fonts/` | SIL Open Font License 1.1 | 各字体官方仓库 |

模型不在包里，模型的许可以各自发布页为准。
