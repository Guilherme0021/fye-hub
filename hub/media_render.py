"""Renderização local. O chamador autoriza e fornece um diretório privado por projeto."""
import fcntl
import hashlib
import json
import math
import os
import stat
import subprocess
import tempfile
import time
import unicodedata
import wave
from contextlib import contextmanager
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

_LIMIT = 512 * 1024 * 1024
_INPUT = ["-protocol_whitelist", "file", "-f", "mov", "-enable_drefs", "0"]
_ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-threads:v", "3",
           "-pix_fmt", "yuv420p", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
           "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "160k",
           "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart",
           "-fs", str(_LIMIT)]
_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
Language: pt-BR

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,54,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,70,70,300,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _check(cancelled):
    if cancelled():
        raise InterruptedError("Renderização cancelada")


def _run(args, timeout, cancelled):
    _check(cancelled)
    end = time.monotonic() + timeout
    try:
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, shell=False) as proc:
            try:
                while True:
                    _check(cancelled)
                    if time.monotonic() >= end:
                        raise ValueError("Tempo de processamento excedido")
                    try:
                        data, _ = proc.communicate(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    except FileNotFoundError as exc:
        raise ValueError(f"{args[0]} ausente no PATH") from exc
    if proc.returncode:
        raise ValueError(f"{args[0]} falhou ao processar a mídia")
    return data


def _regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise ValueError(f"Arquivo ausente: {path.name}") from exc
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _LIMIT:
        raise ValueError("Arquivo inválido ou acima de 512 MiB")


def _probe(path, cancelled, *, voice=False):
    _regular(path)
    fields = ("format=duration:format_tags=major_brand:"
              "stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames,channels:"
              "stream_disposition=attached_pic")
    data = _run(["ffprobe", "-v", "error", "-max_alloc", "134217728", *_INPUT,
                 "-max_streams", "16", "-show_entries", fields, "-of", "json",
                 str(path.absolute())], 15, cancelled)
    try:
        result = json.loads(data)
        streams = result["streams"]
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s["disposition"]["attached_pic"])
        audio = next((s for s in streams if s["codec_type"] == "audio"), None)
        length = float(result["format"]["duration"])
        if not (0 < length <= 3600 and 0 < video["width"] <= 8192
                and 0 < video["height"] <= 8192 and (voice if audio is None else
                    0 < audio["channels"] <= 8 and int(audio["nb_frames"]) > 0)
                and 0 < float(video["duration"]) <= 3600 and int(video["nb_frames"]) > 0):
            raise ValueError
        return video, audio, length, result["format"]["tags"]["major_brand"]
    except (KeyError, StopIteration, ValueError, TypeError) as exc:
        raise ValueError("MP4 inválido ou sem vídeo e áudio utilizáveis") from exc


def _verify(path, duration, cancelled):
    v, a, length, brand = _probe(path, cancelled)
    try:
        valid = (brand.strip() in {"isom", "iso2", "mp41", "mp42", "avc1", "iso6"}
                 and (v["codec_name"], v["width"], v["height"]) == ("h264", 1080, 1920)
                 and Fraction(v["avg_frame_rate"]) == 30 and a["codec_name"] == "aac"
                 and int(v["nb_frames"]) == duration * 30
                 and all(math.isclose(float(d), duration, abs_tol=0.05)
                         for d in (length, v["duration"], a["duration"])))
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        valid = False
    if not valid:
        raise ValueError("Esperado MP4 H264 1080x1920 30 fps AAC com a duração solicitada")


def verify(path, duration):
    _verify(Path(path), duration, lambda: False)


def _text(value):
    if not isinstance(value, str) or len(value) > 1000:
        raise ValueError("Texto de cena inválido")
    safe = "".join(" " if unicodedata.category(c).startswith("C") else c for c in value)
    return " ".join(safe.split()).translate(str.maketrans("\\{}<>&", "＼｛｝＜＞＆"))


def _timeline(scenes):
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 60:
        raise ValueError("Informe de 1 a 60 cenas")
    rows = []
    start = 0
    for i, scene in enumerate(scenes, 1):
        d = scene.get("duration") if isinstance(scene, dict) else None
        if type(d) is not int or not 1 <= d <= 120 or start + d > 300:
            raise ValueError("Duração inválida (1–120 s por cena, 300 s no total)")
        gains = {}
        for key in ("original_volume", "voice_volume", "effects_volume"):
            if key in scene:
                value = scene[key]
                if type(value) not in (int, float) or not 0 <= value <= 2:
                    raise ValueError(f"{key} deve estar entre 0 e 2")
                gains[key] = float(value)
        cut = scene.get("trim", 0)
        if type(cut) not in (int, float) or not 0 <= cut <= 60:
            raise ValueError("O corte inicial deve estar entre 0 e 60 s")
        fade = scene.get("transition") == "fade"
        rows.append(dict(**gains, trim=float(cut), fade=fade, index=i, start=start, end=start+d, duration=d,
                         character=_text(scene.get("character")), dialogue=_text(scene.get("dialogue")),
                         mute=scene.get("mute") is True, lines=_lines(scene, d)))
        start += d
    return rows


def _lines(scene, duration):
    """Falas da cena com tempo proporcional ao tamanho. É uma aproximação: não há transcrição do áudio."""
    names = [n.strip() for n in _text(scene.get("character")).split(",") if n.strip()]
    texts = []
    for raw in (scene.get("dialogue") or "").splitlines():
        text = _text(raw)
        if not text:
            continue
        spoken = any(text.casefold().startswith(n.casefold() + ":") for n in names)
        texts.append(text if spoken or len(names) != 1 else names[0] + ": " + text)
    total = sum(len(t) + 8 for t in texts)
    out, at = [], 0.0
    for text in texts:
        end = at + duration * (len(text) + 8) / total
        out.append((round(at, 2), round(min(end, duration), 2), text))
        at = end
    return out


def _stamp(t, sep, digits):
    units = round(t * 10 ** digits)
    whole, rest = divmod(units, 10 ** digits)
    return f"{whole//3600}:{whole//60%60:02}:{whole%60:02}{sep}{rest:0{digits}}"


def _ass(cues):
    return _ASS + "".join(f"Dialogue: 0,{_stamp(a, '.', 2)},{_stamp(b, '.', 2)},Default,,0,0,0,,{text}\n"
                          for a, b, text in cues)


def _subtitles(rows):
    cues = [(row["start"] + a, row["start"] + b, text) for row in rows for a, b, text in row["lines"]]
    srt = "".join(f"{i}\n0{_stamp(a, ',', 3)} --> 0{_stamp(b, ',', 3)}\n{text}\n\n"
                  for i, (a, b, text) in enumerate(cues, 1))
    return srt, _ass(cues)


@lru_cache(None)
def burns():
    """Este FFmpeg consegue desenhar a legenda no vídeo (libass)?"""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b" ass " in out


@contextmanager
def _locked(root):
    if root.is_symlink():
        raise ValueError("Diretório inseguro")
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _digest(path, cancelled):
    _regular(path)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            _check(cancelled)
            chunk = stream.read(1024 * 1024)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)


def _encode(args, dest, duration, cancelled):
    _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-max_alloc", "134217728",
          "-filter_threads", "2", "-filter_complex_threads", "2", *args,
          "-t", str(duration), *_ENCODE, str(dest)], 30 + duration * 5, cancelled)
    _verify(dest, duration, cancelled)


def _wav(root, folder, index, cancelled):
    path = root / folder / f"cena_{index:03}.wav"
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Caminho WAV inseguro")
    if not path.exists():
        return None
    _regular(path)
    try:
        with wave.open(str(path), "rb") as wav:
            rate, count = wav.getframerate(), wav.getnframes()
            size = wav.getnchannels() * wav.getsampwidth()
            if not (wav.getcomptype() == "NONE" and wav.getnchannels() in (1, 2)
                    and wav.getsampwidth() in (1, 2, 3, 4)
                    and 8000 <= rate <= 96000 and 0 < count <= rate * 300):
                raise ValueError("Parâmetros WAV PCM inválidos")
            wav.setpos(count - 1)
            if len(wav.readframes(1)) != size:
                raise ValueError("WAV truncado")
    except (wave.Error, EOFError, RuntimeError, ZeroDivisionError) as exc:
        raise ValueError("Esperado WAV PCM válido") from exc
    return path, _digest(path, cancelled)


def _mix(args, tracks, duration):
    filters, labels = [], []
    for j, (stream, gain) in enumerate(tracks):
        filters.append(f"[{stream}:a:0]asetpts=PTS-STARTPTS,aresample=48000,"
                       f"aformat=channel_layouts=stereo,atrim=duration={duration},"
                       f"volume={gain}[s{j}]")
        labels.append(f"[s{j}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,"
                   "alimiter=limit=0.95:level=0:latency=1,apad[mix]")
    args.extend(["-filter_complex", ";".join(filters), "-map", "[mix]"])


def _clip(root, tmp, row, technical, subtitles, cancelled):
    i, d = row["index"], row["duration"]
    name = f"cena_{i:03}.mp4"
    voice = _wav(root, "vozes", i, cancelled)
    effects = _wav(root, "efeitos", i, cancelled)
    if technical:
        audio = True
        source = "testsrc2"
        args = ["-f", "lavfi", "-i", f"testsrc2=size=540x960:rate=30:duration={d}",
                "-f", "lavfi", "-i", f"sine=frequency=1000:sample_rate=48000:duration={d}"]
    else:
        path = root / "videos" / name
        if path.parent.is_symlink():
            raise ValueError("Diretório de vídeos inseguro")
        video, audio, _, _ = _probe(path, cancelled, voice=bool(voice) or row["mute"])
        if float(video["duration"]) - row["trim"] < d - 0.3:
            raise ValueError(f"Cena {i} curta demais para {d} s (tolerância de 0,3 s)")
        source = _digest(path, cancelled)
        args = [*_INPUT, "-max_streams", "16", "-threads", "2", "-ss", str(row["trim"]), "-i", str(path)]
    tracks = []
    if audio:
        tracks.append((int(technical), row.get("original_volume", 0.25 if voice else 1.0)))
    hashes = [source, d]
    next_input = 2 if technical else 1
    for wav, gain in ((voice, row.get("voice_volume", 1.0)),
                      (effects, row.get("effects_volume", 0.5))):
        hashes.append(wav[1] if wav else None)
        if wav:
            args.extend(["-protocol_whitelist", "file", "-f", "wav", "-i", str(wav[0])])
            tracks.append((next_input, gain))
            next_input += 1
    if not tracks:   # cena marcada como muda
        args.extend(["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={d}"])
        tracks.append((next_input, 1.0))
    burn = row["lines"] if subtitles and row["lines"] and burns() else None
    key = hashlib.sha256(json.dumps(["v4", hashes, tracks, burn, row["trim"], row["fade"]]).encode()).hexdigest()
    cache = root / ".render-cache"
    clip, checkpoint = cache / name, cache / (name + ".sha256")
    if checkpoint.is_file() and not checkpoint.is_symlink() and checkpoint.stat().st_size == 129:
        try:
            if checkpoint.read_text() == key + ":" + _digest(clip, cancelled):
                _verify(clip, d, cancelled)
                return clip, True
        except ValueError:
            pass
    out = tmp / name
    vf = ("setpts=PTS-STARTPTS,fps=30,scale=1080:1920:force_original_aspect_ratio=decrease:"
          "force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,"
          "tpad=stop_mode=clone:stop_duration=0.3")
    if row["fade"]:   # escurece na entrada e na saída; a duração da cena não muda
        vf += f",fade=t=in:d=0.35,fade=t=out:st={d - 0.35}:d=0.35"
    if burn:
        overlay = tmp / f"legenda_{i:03}.ass"
        overlay.write_text(_ass(burn), encoding="utf-8")
        vf += f",ass=filename='{overlay}'"
    _mix(args, tracks, d)
    _encode([*args, "-map", "0:V:0", "-vf", vf], out, d, cancelled)
    stamp = tmp / checkpoint.name
    stamp.write_text(key + ":" + _digest(out, cancelled))
    out.replace(clip)
    stamp.replace(checkpoint)
    return clip, False


def render(root: Path, scenes: list[dict], *, technical=False, subtitles=True,
           progress=lambda index, state: None, cancelled=lambda: False) -> Path:
    """Emite rendering e ready ou cached por cena. InterruptedError preserva checkpoints."""
    rows = _timeline(scenes)
    if type(technical) is not bool:
        raise ValueError("Modo técnico inválido")
    root = Path(root).absolute()
    _check(cancelled)
    with _locked(root), tempfile.TemporaryDirectory(dir=root) as work:
        tmp = Path(work)
        final = root / "final"
        for directory in (root / ".render-cache", final):
            if directory.is_symlink():
                raise ValueError("Diretório inseguro")
            directory.mkdir(exist_ok=True)
        manifest = []
        for j, row in enumerate(rows):
            _check(cancelled)
            progress(j+1, "rendering")
            clip, cached = _clip(root, tmp, row, technical, subtitles, cancelled)
            progress(j+1, "cached" if cached else "ready")
            # Only generated relative names enter the safe concat demuxer.
            os.link(clip, tmp / clip.name)
            manifest.append(f"file {clip.name}\nduration {row['duration']}\n")
        playlist = tmp / "clips.ffconcat"
        playlist.write_text("".join(manifest), encoding="ascii")
        out = tmp / "final.mp4"
        duration = rows[-1]["end"]
        _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
              "-f", "concat", "-safe", "1", "-i", str(playlist), "-t", str(duration),
              "-c:v", "copy", "-af", "aresample=async=1:first_pts=0,apad",
              "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
              "-fs", str(_LIMIT), str(out)], 30 + duration, cancelled)
        _verify(out, duration, cancelled)
        srt, ass = _subtitles(rows)
        files = {"final.pt-BR.srt": srt, "final.pt-BR.ass": ass,
                 "timeline.json": json.dumps(rows, ensure_ascii=False, indent=2)}
        for name, content in files.items():
            (tmp / name).write_text(content, encoding="utf-8")
        _check(cancelled)
        for name in files:
            (tmp / name).replace(final / name)
        return out.replace(final / out.name)
