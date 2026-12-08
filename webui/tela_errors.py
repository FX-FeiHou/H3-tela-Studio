# -*- coding: utf-8 -*-
"""把 tela 和系统的英文报错翻成一句中文：出了什么事 + 怎么办。

对照表里的英文片段是从 tela 程序里实际会报的文字整理的。认不出的报错原样保留并说明去哪里看日志，不瞎猜。
explain(text) -> (中文, 原文)；已经是中文的报错原样返回，原文为空。
"""
import re

_WHAT = {"audio": "音频参考", "first frame": "首帧图", "last frame": "尾帧图", "guide": "参考视频", "reference image": "参考图"}
_VRAM = ("关掉其他占显存的程序（ComfyUI、别的 AI 软件、游戏），点右上角状态条里的释放按钮再试；"
         "还不行就降低分辨率或时长，长视频打开「分窗口」。")


def _oom(m, t):
    n = re.search(r"([\d.]+)\s*/\s*([\d.]+)\s*GiB free", t)
    have = f"（现在空闲 {n.group(1)} GB，共 {n.group(2)} GB）" if n else ""
    return f"显存不够{have}。" + _VRAM


def _nofile(m, t):
    name = re.split(r"[\\/]", m.group(2).strip().strip("'\""))[-1] if m.group(2) else ""
    return f"找不到{_WHAT.get(m.group(1).lower(), '素材')}文件{('：' + name) if name else ''}。它可能被移走或清理了，把素材重新放一次。"


def _ext(m, t):
    return f"不支持这种格式的素材（{m.group(1) or '未知格式'}）。图片请用 png / jpg，视频请用 mp4，换一下格式再放进来。"


def _win32(m, t):
    return {"2": "找不到文件：路径不对，或者文件被移走了。", "3": "找不到文件夹：路径不对，或者文件夹被移走了。",
            "5": "没有权限读这个文件：换一个文件夹放模型，或者检查杀毒软件有没有拦。",
            "32": "文件正被别的程序占用：关掉正在用它的程序（比如 ComfyUI、下载工具）再试。",
            "8": "系统内存不够，打不开模型文件：关掉占内存的程序，或把 Windows 虚拟内存调大。",
            "1455": "系统虚拟内存（页面文件）太小，装不下模型：把 Windows 虚拟内存调大（建议 64 GB 以上）后重启。",
            "112": "磁盘空间满了：清出一些空间再试。"}.get(m.group(1), f"模型或素材文件打不开（系统错误码 {m.group(1)}）：检查文件是不是还在、有没有被别的程序占用。")


# (英文片段的正则, 中文说明 或 生成说明的函数)。从上到下第一个匹配的生效，具体的放前面。
_TABLE = [
    # ---- 声音
    (r"needs the clip's sound \(forced audio\)",
     "声音选的是「原片声音」，但这次没有参考视频，或者参考视频本身没有声音。把「更多设置 → 声音」改成「生成」或「无声」，或者放一段带声音的参考视频。"),
    (r"render_windowed audio_forced requires populated clean_audio",
     "分窗口生成时选了「原片声音」，但参考视频没有声音。把声音改成「生成」或「无声」。"),
    (r"image-only checkpoint has no audio stream",
     "现在选的是生图模型，它出不了视频和声音。做视频请换成视频主模型；出图请到「生图」页。"),
    (r"unsupported audio channel count|the sound needs (a sample rate and )?one or two channels|resample",
     "这段声音的格式 tela 处理不了（只支持单声道和立体声）。把音频转成普通的立体声 mp3 / wav 再放进来。"),
    # ---- 素材
    (r"(?:first_frame|--first-frame)\S* (?:and|/) ?\S*(?:last_frame|--last-frame)? ?cannot be combined with",
     "首帧、尾帧不能和参考图、参考视频一起用。做首尾帧视频请到「首尾帧」页；做人物替换就不要指定首帧。"),
    (r"cannot be combined with (--)?ref images",
     "首帧、尾帧不能和参考图、参考视频一起用。做首尾帧视频请到「首尾帧」页；做人物替换就不要指定首帧。"),
    (r"first_frame\S* (and last_frame )?require video generation",
     "首尾帧只能用来做视频，时长太短了（至少 5 帧）。把时长调长一点。"),
    (r"the guide needs at least 5 frames",
     "参考视频太短了（不到 5 帧）。换一段长一点的，或者把截取范围拉长。"),
    (r"no such (audio|first frame|last frame|guide|reference image)\s*(.*)", _nofile),
    (r"ref_mask not found|ref_mask: invalid", "遮罩文件找不到或者尺寸不对。重新放一次遮罩。"),
    (r"unsupported (?:--ref|image) extension '([^']*)", _ext),
    (r"ImageDecoder::decode|cannot read the file|picture dimensions must be positive|needs RGB pixels",
     "有一张图片读不出来：文件可能坏了，或者是特殊格式。用看图软件另存为 png 或 jpg 再放进来。"),
    (r"inputs: the (guide|sheet) is missing or empty",
     "参考视频或参考图是空的、读不出来。把素材重新放一次；视频请用普通的 mp4。"),
    (r"the prompt is (missing|required)|--prompt is missing", "提示词是空的。先写提示词再生成。"),
    (r"prompt file exceeds 1 MiB|HTTP body exceeds 16 MiB|HTTP headers too large", "提示词太长了，tela 收不下。把提示词删短一些。"),
    # ---- 显存、内存（放在尺寸类前面）
    (r"out of memory|OUT_OF_MEMORY|Memory Allocation failed|scratch overflow|free VRAM|lower --vram-budget", _oom),
    (r"CreateFileMappingW failed|MapViewOfFile failed|MemoryError|bad allocation|std::bad_alloc",
     "系统内存（含虚拟内存）不够，装不下模型。关掉占内存的程序，或者把 Windows 的虚拟内存调大（建议 64 GB 以上）后重启电脑。"),
    (r"exceeds attention_kernel SMEM limit|cols exceed limit|columns exceed|unmapped block exceeds|frames must be at most 65535",
     "画面太大或者视频太长，超出了 tela 的上限。降低分辨率或时长；长视频请打开「分窗口」。"),
    # ---- 分窗口
    (r"pack_windows: CFG",
     "分窗口（长视频）生成时 CFG 不能大于 1。把 CFG 改成 1；或者关掉「分窗口」、把窗口帧数调大到一次能跑完。"),
    (r"pack_windows: non-uniform sparse guide|context windows must have identical|window_prompts size|context window weight",
     "分窗口的设置和这段参考视频对不上。把「窗口帧数」调大或换一个重叠帧数；不是很长的视频可以直接关掉「分窗口」。"),
    # ---- 尺寸、时长
    (r"multiples? of 32|--width and --height must both|must be <float>mp or <int>x<int>|megapixels must be",
     "画面尺寸不合要求（宽和高都要是 32 的倍数）。在下面的尺寸里换一个分辨率或画幅。"),
    (r"must be multiples of 16|must be divisible by (8|16|64)|even height and width|h and w must be even|positive, even size",
     "画面尺寸或帧数不合模型要求。换一个分辨率或时长再试。"),
    (r"frames must be (non-negative|0 or more)|frame count must be positive|latent_t must be positive", "帧数不对。把时长重新选一下。"),
    # ---- 采样
    (r"'sampler' must be one of|must be one of lcm euler piflow", "采样器填错了，tela 只支持 lcm、euler、piflow。在「更多设置」里重新选。"),
    (r"knots? must|knots needs|every knot|sigma must be in|sigmas must|needs at least 2 (values|sigmas)|steps must be at least 1|pdd_steps",
     "步数或 sigma 表不对：步数至少 1，sigma 要从大到小、都在 0 到 1 之间。把「更多设置」里的步数清空，用预设自带的。"),
    (r"'?cfg'? must be|--cfg must be|cfg_scale must be", "CFG 填错了，要是 0 或更大的数。"),
    (r"'seed' must be", "种子填错了，要是 0 或更大的整数（-1 表示随机）。"),
    # ---- 主模型、LoRA
    (r"no tensor",
     "这个主模型 tela 读不了，多半是未剪枝版（只能在 ComfyUI 里用）。在「模型」里换一个文件名带 pruned 的。"),
    (r"pre-quantized self-contained (INT4|NVFP4)",
     "这个主模型是 INT4 / NVFP4 量化版，工作台是按 int8 启动的，加载不了。换成 int8 版的主模型（文件名带 int8）。"),
    (r"block sidecar|missing (NVFP4|W4A4) block tensors|unsupported ComfyUI NVFP4|missing NVFP4 probe",
     "这个文件不是 tela 能直接用的完整主模型（是量化附加文件，或 ComfyUI 专用的格式）。换一个 int8 剪枝版的主模型。"),
    (r"nvfp4 requires Blackwell|NVFP4|nvfp4", "NVFP4 格式的模型只能在 RTX 50 系显卡上跑，而且需要配套文件。换成 int8 版的主模型最省事。"),
    (r"vae-video-dec=int4 is unsupported|int4 conversion requires GPU",
     "这块显卡不支持 int4 解码（RTX 50 系都不支持）。到 设置 → 视频 VAE 解码 改回「默认」或 int8。"),
    (r"is (not supported|unsupported) on compute capability|w4a4",
     "这种量化格式的模型，这块显卡跑不了。换成 int8 版的主模型。"),
    (r":fold LoRAs cannot be applied|adapter overlays .* cannot be applied|requires ':fold'",
     "这个 LoRA 和当前主模型的格式配不上（它要求 int8 / bf16 的主模型）。换成 int8 版主模型，或者先去掉这个 LoRA。"),
    (r"lora_alpha|lora: |lora branch|swap_row_halves",
     "有一个 LoRA 文件有问题，或者不是给 H3 用的。把最近加的 LoRA 去掉再试。"),
    (r"shape mismatch|tensor shape mismatch|unexpected tensor|unexpected dtype|unsupported rank|unsupported dtype|tensor count mismatch",
     "有模型或 LoRA 文件和当前主模型对不上：不是给 H3 这个模型用的，或者版本不配套。先去掉最近加的 LoRA；还报错就换回原来的主模型。"),
    (r"unexpected short read|bytes, expected|byte count mismatch|read failed|failed reading",
     "有模型文件不完整（没下完，或者损坏了）。重新下载这个文件；下载地址在 设置 里选模型时的提示里有。"),
    # ---- 文本编码器、VAE、分词器
    (r"embed_tokens\.weight must be BF16",
     "文本编码器是改过的版本（比如 uncensored），tela 加载不了。到 设置 → 文本编码器 换回默认的官方版 qwen3vl_32b_minimax_h3_int8_convrot。"),
    (r"text encoder: (cannot open|failed reading)",
     "文本编码器文件打不开或者不完整。重新下载 qwen3vl_32b_minimax_h3_int8_convrot.safetensors，放到模型目录的 text_encoders 里。"),
    (r"tokenizer not found|tokenizer: (cannot open|failed reading)|BPE piece missing|missing vocab\.json",
     "缺少分词器：模型目录的 text_encoders 里要有 qwen2-tokenizer 这个文件夹，而且里面的文件要齐。从模型包里重新解压一次。"),
    (r"not found \(create ~/\.tela/models",
     "tela 找不到模型。到 设置 → 模型目录，指到那个里面有 diffusion_models、text_encoders、vae 的文件夹。"),
    # ---- 文件、磁盘
    (r"(?:cannot open|cannot stat|failed) \(win32 error (\d+)", _win32),
    (r"cannot create output file|cannot open for write|WriteFile failed|MoveFileExW failed|_commit failed|failed writing|No space left|Errno 28",
     "成片写不进去：磁盘满了、输出文件夹没有写入权限，或者同名文件正被播放器占用。清出磁盘空间、关掉正在播放的成片再试。"),
    (r"ffmpeg failed|ffmpeg.*(not found|不是内部或外部命令)",
     "ffmpeg 处理视频失败：素材可能损坏或格式特殊，或者磁盘满了。把素材用别的软件转成普通 mp4 再试。"),
    (r"CreateProcessW failed|CreatePipe", "tela 启动不了它要用的子程序（多半是 ffmpeg 被安全软件拦了）。把工作台文件夹加到杀毒软件的信任名单。"),
    (r"output name template|%counter%|%prompt%", "成片的文件名规则写错了。到设置里把它恢复成默认。"),
    # ---- 启动参数
    (r"crf must be in|TELA_CRF must be|pix-fmt must be", "成片码率设置不对。到 设置 → 成片码率 重新选一个。"),
    (r"must be one of .*(vae-video|attn|text|dit)|(vae-video-(enc|dec)|dit|attn\S*|text) must be one of",
     "精度设置写错了。检查 设置 里的视频 VAE 精度；如果在「额外参数」里写了 --quant，改对或者删掉。"),
    (r"budget out of range|missing numeric amount before unit", "显存预算填错了（应该是 12gb 这样的写法）。到 设置 → 显存预算 重新选。"),
    (r"missing value for --|Argument not found|must be auto, off, or a positive multiple of 64|a preset cannot name a preset",
     "tela 的启动参数写错了。到 设置 把「额外参数」清空再试。"),
    (r"serve: (listen|socket|WSAStartup)|invalid IPv4 listen|listen port must be|--port must be",
     "tela 的端口打不开：可能已经有一个 tela 在运行，或者被安全软件拦了。把工作台完全关掉再打开；还不行就重启电脑。"),
    # ---- 显卡驱动
    (r"missing CUDA driver symbol|Heap: cannot load|nvcuda|cudart|cublas|CUDA_ERROR_NO_DEVICE|no CUDA|CUDA driver|Architecture Mismatch",
     "显卡驱动有问题：没检测到可用的 NVIDIA 显卡，或者驱动太旧。把 NVIDIA 驱动更新到最新版后重启电脑。"),
    (r"the engine has no weights loaded", "模型没有加载成功。重新选一次主模型，或者把工作台关掉再打开。"),
    (r"(first|last)_frame pixels missing", "首帧或尾帧的图片读不出来。把这张图另存为 png 或 jpg，重新放一次。"),
    (r"'audio' must be forced, generate, or none", "声音选项的值不对。到「更多设置 → 声音」重新选一次。"),
    (r"--ref (image|video) size must be|--ref is missing a file path", "参考素材的尺寸或路径不对。把参考图、参考视频重新放一次。"),
    (r"metadata (cache_tag|hadamard|format) mismatch", "tela 的缓存和现在的模型对不上。把工作台关掉再打开，让它重新加载模型。"),
    # ---- 工作台和 tela 之间的通信
    (r"Remote end closed|Connection ?(Reset|Aborted|Refused)|WinError 1005[34]|WinError 10061|IncompleteRead|RemoteDisconnected|urlopen error",
     "tela 在生成中途退出了，最常见的原因是显存或系统内存不够。" + _VRAM + "具体原因看右上角「日志」的最后几行。"),
    (r"timed out|TimeoutError", "等 tela 回应超时了。它可能卡住了：取消任务，点状态条里的释放按钮，再生成一次。"),
    (r"invalid JSON|render payload|type must be (number|string)|'options' cannot set|must be an (integer|array)|must be a non-empty string|invalid UTF-8|must be in \[",
     "发给 tela 的参数里有它不接受的值。检查「更多设置」里手动填的数字；都没动过的话，这是工作台的问题，请把「日志」发给作者。"),
    (r"^HTTP (\d+)$", "tela 拒绝了这次请求，但没说原因。看右上角「日志」的最后几行。"),
    (r"must be (positive|a finite number|a valid integer|0 or more|1 or more|finite|non-negative)|must be in \(|needs a positive",
     "有一个参数的数值 tela 不接受（比如填了 0、负数或不是数字）。检查「更多设置」里手动填过的数字，清空就会用默认值。"),
    # ---- 系统
    (r"WinError 2\b|No such file or directory|FileNotFoundError", "找不到需要的文件：素材或成片可能被移走了。把素材重新放一次。"),
    (r"WinError (5|32)\b|Permission denied|PermissionError", "文件没有权限或者正被占用：关掉正在打开它的程序（播放器、剪辑软件），再试一次。"),
]
_RULES = [(re.compile(p, re.I), msg) for p, msg in _TABLE]
_CJK = re.compile(r"[一-鿿]")


def explain(text):
    """(给用户看的中文, 英文原文)。原文为空表示没改动。"""
    t = str(text or "").strip()
    if not t:
        return "", ""
    c = _CJK.search(t)
    if c and c.start() >= 12 and t[:c.start()].rstrip().endswith("。"):
        # 英文报错后面跟着工作台加的中文补充（用句号隔开）：只翻前半段，补充照旧接在后面
        zh, raw = explain(t[:c.start()].rstrip(" 。"))
        return zh + t[c.start():], raw
    if c and not re.search(r"[A-Za-z]{4,}", t[:c.start()]):   # 中文开头：工作台自己写的报错，原样
        return t, ""
    for rx, msg in _RULES:
        m = rx.search(t)
        if m:
            try:
                return (msg(m, t) if callable(msg) else msg), t
            except Exception:
                break
    return "tela 报了一个工作台还不认识的错。可以把下面的原文和右上角「日志」发给作者。", t
