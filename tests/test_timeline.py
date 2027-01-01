"""Timeline tests without a GPU. The media test uses FFmpeg when available."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webui"))
import timeline


def plan():
    req = {"shots": [{"prompt": "a", "frames": 39}, {"prompt": "b", "frames": 56},
                     {"prompt": "c", "frames": 56}]}
    links = [{"keep": 24, "overlap": 0, "redraw": 0},
             {"keep": 24, "overlap": 22, "redraw": 0},
             {"keep": 24, "overlap": 22, "redraw": .1}]
    return req, links


def run(cmd, timeout=30, *, cwd=None):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, check=True, cwd=cwd)


def probe(path):
    data = run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)])
    streams = json.loads(data.stdout)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    return dict(width=video["width"], height=video["height"], frames=int(video["nb_frames"]),
                audio=audio is not None, audio_duration=float(audio["duration"]) if audio else None)


class TimelineTest(unittest.TestCase):
    def test_frame_accounting_and_validation(self):
        req, links = plan()
        self.assertIsNone(timeline.validate({"frames": 73}, str))
        with self.assertRaises(ValueError):
            timeline.validate(req, str)
        with self.assertRaises(ValueError):
            timeline.validate({"frames": 73}, str, links)
        track = timeline.validate(req, str, links)
        self.assertEqual(req["frames"], 72)
        self.assertEqual(track["frames"], [24] * 3)
        for change in ({"overlap": 39}, {"redraw": 1.01}, {"keep": 50}, {"overlap": -1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                timeline.validate(req, str, [links[0], {**links[1], **change}, links[2]])
        with self.assertRaises(ValueError):
            timeline.validate(req, str, links[:-1])
        req["shots"][1]["ref"] = ["missing-video.mp4"]
        with self.assertRaisesRegex(ValueError, "第 2 镜"):
            timeline.validate(req, str, links)

    def test_progress(self):
        job = dict(timeline=dict(index=2, weight=56, done=39, work=207))
        values = [timeline.progress(dict(job, tela_pct=p))["percent"] for p in (0, 50, 100)]
        self.assertEqual(values, [18, 32, 45])

    def test_windows_command_length(self):
        folder = Path("long-folder-" * 12)
        parts = [(folder / f"redraw-{i}.mp4", folder / f"shot-{i}.mp4",
                  dict(overlap=22 if i else 0, keep=216, redraw=.1 if i else 0), True)
                 for i in range(64)]

        def check_command(cmd, *, cwd, timeout):
            self.assertEqual(cwd, folder)
            self.assertLess(len(subprocess.list2cmdline(cmd)), 32767)
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            timeline._join(check_command, parts, 16, folder / "joined.mp4")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_pinned_end_survives_padding(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "marker.mp4"
            run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=24",
                 "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(175 / 24),
                 "-vf", "drawbox=color=white:t=fill:enable='eq(n,174)'", "-c:v", "libx264", str(source)])
            for redraw in (0, .1):
                with self.subTest(redraw=redraw):
                    parts = [(source, source, dict(keep=24, overlap=0, redraw=0), True),
                             (source, source, dict(keep=144, overlap=22, redraw=redraw), True)]
                    out = folder / "joined.mp4"
                    timeline._join(run, parts, 12, out, pinned_end=175)
                    info = probe(out)
                    self.assertEqual(info["frames"], 168)
                    self.assertAlmostEqual(info["audio_duration"], 7, delta=.025)
                    pixels = run(["ffmpeg", "-v", "error", "-i", str(out), "-vf", "scale=1:1",
                                  "-pix_fmt", "gray", "-f", "rawvideo", "-"]).stdout
                    self.assertLess(max(pixels[:-1]), 20)
                    self.assertGreater(pixels[-1], 235)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_long_metadata(self):
        import server
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "output.mp4"
            run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x128:rate=24",
                 "-t", "1", "-c:v", "libx264", str(out)])
            for tab, count in [("long", 4000), ("t2v", 1)]:
                meta = {"tab": tab, "prompt": '测试 #;=\\path\n"quoted"' * count}
                self.assertTrue(server.write_meta(out, meta))
                self.assertEqual(server.read_meta(out), meta)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_render_and_redraw(self):
        calls = []

        class Engine:
            log_seq = 0

            def render(self, body, job):
                calls.append(body)
                cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x128:rate=24"]
                if body["audio"] != "none":
                    cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
                run(cmd + ["-t", str(body["frames"] / 24), "-c:v", "libx264", "-c:a", "aac", body["out"]])
                return {"ok": True}

        with tempfile.TemporaryDirectory() as folder:
            req, links = plan()
            out = Path(folder) / "output.mp4"
            req.update(out=str(out), crf=16, audio="generate", seed=42)
            job = dict(handoffs=links, timeline=timeline.validate(req, str, links))
            result = timeline.render(job, req, Engine(), folder, run, probe, str, lambda msg: None)
            self.assertEqual(result["frames"], 72)
            self.assertAlmostEqual(result["audio_duration"], 3, delta=.025)
            self.assertEqual([r["seed"] for r in calls], [42, 43, 44, 44])
            self.assertIn(":22:no-audio", calls[1]["options"][-1])
            self.assertIn("denoise=0.1", calls[-1]["options"])
            self.assertFalse(any(o.startswith("extend=") for o in calls[-1]["options"]))
            self.assertEqual(list(Path(folder).iterdir()), [out])
            job["cancel"] = True
            with self.assertRaisesRegex(RuntimeError, "已取消"):
                timeline.render(job, req, Engine(), folder, run, probe, str, lambda msg: None)
            self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
