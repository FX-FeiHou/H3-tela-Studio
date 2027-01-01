"""Validate, render and join a sequence of Tela shots as one Studio job."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time


def validate(req, ref_base, handoffs=None):
    if "shots" not in req:
        if handoffs is not None:
            raise ValueError("接缝设置缺少对应分镜")
        return None
    shots = req["shots"]
    if not isinstance(shots, list) or not 1 <= len(shots) <= 64:
        raise ValueError("分镜数量应为 1 到 64")
    if req.get("window_frames") or req.get("refs"):
        raise ValueError("分镜模式请把参考素材写入各镜头，勿叠加全局分窗")
    if not isinstance(handoffs, list) or len(handoffs) != len(shots):
        raise ValueError("接缝设置与分镜数量不一致")
    frames = []
    for number, shot in enumerate(shots, 1):
        prefix = f"第 {number} 镜："
        if not isinstance(shot, dict) or not isinstance(shot.get("prompt"), str) or not shot["prompt"].strip():
            raise ValueError(prefix + "请填写公共或分镜提示词")
        count = shot.get("frames")
        if type(count) is not int or not 22 <= count <= 362 or (count - 5) % 17:
            raise ValueError(prefix + "时长须为 1 至 15 秒对应的 H3 帧数")
        refs = shot.get("ref", [])
        if not isinstance(refs, list) or type(shot.get("chain", False)) is not bool:
            raise ValueError(prefix + "参考素材或衔接方式无效")
        if number == 1 and shot.get("chain"):
            raise ValueError(prefix + "第一镜不能接续上镜")
        if number != len(shots) and shot.get("last_frame"):
            raise ValueError(prefix + "全片尾帧只能用于最后一镜")
        for p in refs + [shot.get(k) for k in ("first_frame", "last_frame") if k in shot]:
            if not isinstance(p, str) or not p:
                raise ValueError(prefix + "素材路径无效")
            if not Path(ref_base(p)).is_file():
                raise ValueError(prefix + f"素材不存在：{Path(ref_base(p)).name}")
        h = handoffs[number - 1]
        if not isinstance(h, dict):
            raise ValueError(prefix + "接缝设置无效")
        keep, ov, strength = h.get("keep"), h.get("overlap"), h.get("redraw")
        if (type(keep) is not int or not 1 <= keep <= 360 or type(ov) is not int
                or ov not in (0, 5, 22, 39, 56) or (ov and (not frames or frames[-1] < ov))
                or type(strength) not in (float, int) or not 0 <= strength <= .95
                or (strength and not ov) or not 0 <= count - keep - ov < 17
                or (ov and shot.get("first_frame"))):
            raise ValueError(prefix + "重叠、帧数或重绘幅度无效")
        frames.append(keep)
    if sum(frames) > 600 * 24:
        raise ValueError("分镜总时长超过 10 分钟")
    req["frames"] = sum(frames)
    return {"frames": frames, "count": len(shots), "percent": 0}


def _ffmpeg(run, args, output):
    # All intermediate files share a private directory. Use short names for Windows' command-line limit.
    result = run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args, output.name],
                 timeout=1800, cwd=output.parent)
    if result.returncode or not output.is_file() or not output.stat().st_size:
        raise RuntimeError("时间线处理失败：" + result.stderr.decode("utf-8", "replace")[-450:])


def _anchor(run, source, start, count, path):
    # Frame indices are counted from the kept interval, not the padded end of the render.
    _ffmpeg(run, ["-i", source.name, "-an", "-vf", f"trim=start_frame={start}:end_frame={start+count},setpts=PTS-STARTPTS",
                  "-c:v", "libx264", "-crf", "0", "-preset", "ultrafast", "-pix_fmt", "yuv420p"], path)


def _mask(run, frames, overlap, path):
    # A temporal ramp confined to the join. Black regions remain fixed in Tela.
    width = min(12, overlap, frames - overlap)
    vf = f"geq=lum='16+219*max(0,1-abs(N-{overlap})/{width})':cb=128:cr=128"
    _ffmpeg(run, ["-f", "lavfi", "-i", "color=black:size=128x128:rate=24", "-frames:v", str(frames),
                  "-vf", vf, "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p"], path)


def _join(run, parts, crf, output, pinned_end=None):
    """Trim in frames, concatenate once. The repaint changes video, never the source audio."""
    args = ["-filter_complex_threads", "2"]
    filters, video, audio = [], [], []
    inputs = {}

    def stream(path):
        if path not in inputs:
            inputs[path] = len(inputs)
            args.extend(["-threads", "1", "-i", path.name])
        return inputs[path]

    for i, (picture, original, h, has_audio) in enumerate(parts):
        ov, keep = h["overlap"], h["keep"]
        # For redraw, take the repainted prefix instead of the corresponding previous frames.
        nxt = parts[i+1][2] if i + 1 < len(parts) else {}
        back = nxt["overlap"] if nxt.get("redraw") else 0
        start, end = (0 if h["redraw"] else ov), ov + keep - back
        pick, tempo = "", ""
        audio_end = ov + keep
        if i == len(parts) - 1 and pinned_end and pinned_end > end:
            # Keep both endpoints of the new footage, leaving a repainted prefix at its original speed.
            end = audio_end = pinned_end
            span = end - ov - 1
            if keep == 1:
                pick = f"select='lt(n,{ov})+eq(n,{end-1})',"
            else:
                pick = f"select='lt(n,{ov})+lt(mod((n-{ov})*{keep-1},{span}),{keep-1})',"
            tempo = f",atempo={(end-ov)/keep:.9f},apad,atrim=end_sample={keep*2000}"
        if end > start:
            filters.append(f"[{stream(picture)}:v]{pick}trim=start_frame={start}:end_frame={end},"
                           f"settb=1/24,setpts=N,setsar=1[v{i}]")
            video.append(f"[v{i}]")
        if has_audio:
            filters.append(f"[{stream(original)}:a]aresample=48000,aformat=channel_layouts=stereo,apad,"
                           f"atrim=start_sample={ov*2000}:end_sample={audio_end*2000}{tempo},asetpts=PTS-STARTPTS[a{i}]")
            audio.append(f"[a{i}]")
    filters.append("".join(video) + f"concat=n={len(video)}:v=1:a=0[v]")
    if audio:
        if len(audio) != len(parts):
            raise RuntimeError("部分分镜缺少音轨，无法同步拼接。请统一声音模式")
        filters.append("".join(audio) + f"concat=n={len(audio)}:v=0:a=1[a]")
    args.extend(["-filter_complex", ";".join(filters), "-map", "[v]"])
    if audio:
        args.extend(["-map", "[a]", "-c:a", "aac", "-b:a", "192k"])
    _ffmpeg(run, [*args, "-c:v", "libx264", "-crf", str(crf), "-preset", "fast", "-pix_fmt", "yuv420p",
                  "-movflags", "+faststart"], output)


def progress(job):
    track = job.get("timeline")
    if not track or not track.get("index"):
        return track
    fraction = min(100, max(0, job.get("tela_pct") or 0)) / 100
    pct = 99 * (track["done"] + track["weight"] * fraction) / track["work"]
    return dict(track, percent=min(99, int(pct)))


def render(job, req, engine, cache, run, probe, ascii_path, log):
    """One queue item, one warm Tela engine, independent prompt and AV references per shot."""
    handoffs = job["handoffs"]
    shots = req["shots"]
    work = sum(s["frames"] * (1 + bool(h["redraw"])) for s, h in zip(shots, handoffs))
    done = 0
    parts = []
    base = {k: v for k, v in req.items() if k not in ("shots", "frames", "out", "prompt", "refs")}

    def check():
        if job.get("cancel"):
            raise RuntimeError("已取消")

    def sample(body, phase):
        nonlocal done
        check()
        job.update(stage="编码", log_start=engine.log_seq, tela_pct=None, render_started=time.time())
        job.pop("win", None)
        job["timeline"].update(index=i+1, phase=phase, done=done, weight=body["frames"], work=work)
        log(f"时间线 {i+1}/{len(shots)} · {phase} · 采样 {body['frames']} 帧，重叠 {ov} 帧，保留 {h['keep']} 帧")
        res = engine.render(body, job)
        check()
        if not res.get("ok"):
            raise RuntimeError(f"第 {i+1} 镜{phase}失败：{res.get('error') or '没有出片'}")
        done += body["frames"]
        meta = probe(body["out"])
        if not meta.get("width") or (meta.get("frames") or 0) < ov + h["keep"]:
            raise RuntimeError(f"第 {i+1} 镜成片不足 {ov+h['keep']} 帧，无法按时间线拼接")
        return meta

    with TemporaryDirectory(prefix="timeline-", dir=cache) as tmp:
        folder = Path(tmp)
        for i, (shot, h) in enumerate(zip(shots, handoffs)):
            check()
            ov = h["overlap"]
            original = picture = folder / f"shot-{i}.mp4"
            body = dict(base, out=str(original), prompt=shot["prompt"], frames=shot["frames"])
            for k in ("first_frame", "last_frame", "cfg", "prompt_neg", "seed"):
                if k in shot:
                    body[k] = shot[k]
            if "seed" not in shot and int(base.get("seed") or -1) > 0:
                body["seed"] = int(base["seed"]) + i
            if shot.get("ref"):
                body["refs"] = shot["ref"]
            if ov:
                prev, _, ph, _ = parts[-1]
                anchor = folder / f"tail-{i}.mp4"
                _anchor(run, prev, ph["overlap"] + ph["keep"] - ov, ov, anchor)
                # Hard video pins accept 5+17k; audio pins require 39+51k. Keep the audio timeline independent.
                body["options"] = [*base.get("options", []), f"extend={ascii_path(anchor)}:{ov}:no-audio"]
            meta = sample(body, "引导" if ov else "生成")
            base["size"] = f"{meta['width']}x{meta['height']}"
            if h["redraw"]:
                mask = folder / f"mask-{i}.mp4"
                _mask(run, body["frames"], ov, mask)
                picture = folder / f"redraw-{i}.mp4"
                redo = dict(body, out=str(picture), audio="none", size=base["size"])
                redo.pop("last_frame", None)
                redo["options"] = [*base.get("options", []), f"canvas={ascii_path(original)}",
                                   f"mask={ascii_path(mask)}", f"denoise={h['redraw']:g}", "diff-diffusion=on"]
                sample(redo, "接缝重绘")
            parts.append((picture, original, h, meta.get("audio")))
        check()
        job["stage"] = "收尾"
        job["timeline"].update(phase="拼接", done=work, weight=0)
        out = folder / "joined.mp4"
        _join(run, parts, req["crf"], out, meta["frames"] if shots[-1].get("last_frame") else None)
        check()
        meta = probe(out)
        if meta.get("frames") != req["frames"]:
            raise RuntimeError(f"拼接后帧数异常：期望 {req['frames']}，得到 {meta.get('frames')}")
        out.replace(req["out"])
        return dict(meta, ok=True, out=req["out"], shots_count=len(shots))
