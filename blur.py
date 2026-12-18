"""Automatic face censoring for photos and videos (fail-closed).

- Normalises with ffmpeg (applies phone rotation, caps size, strips metadata).
- Detects faces with YuNet on EVERY frame (pass 1), then censors the union of boxes
  over +-SMOOTH neighbouring frames (pass 2) so a single missed frame doesn't expose a face.
- Heavy pixelation + blur (not reversible like a light gaussian blur).
- Re-encodes to H.264/AAC mp4 (browser-playable), no metadata.
Never publishes the original: any failure raises and the caller must treat the upload as failed.
"""
import json, os, subprocess, tempfile
from pathlib import Path
try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None

MODEL = str(Path(__file__).parent / "models" / "yunet.onnx")
MAX_SIDE = 1280
VID_SIDE = 1280      # videos: output long side (photos keep MAX_SIDE)
MAX_SECONDS = 180
MAX_DIM = 10000      # reject decompression bombs before decoding
MAX_PIXELS = 40_000_000
PROBE_TIMEOUT = 30
IMAGE_TIMEOUT = 120
VIDEO_TIMEOUT = 600
FPS = 30
SMOOTH = 5          # frames either side
STRIDE = 2          # video: detect every 2nd frame (15 fps) so fast movement / panning is not missed
DET_SIDE = 1280     # video: detect at full normalized size (downscaling lost small and masked faces)
PAD = 0.3           # box padding fraction (hair, ears, jaw: a face is also recognised by its outline)
BLOCKS = 6          # pixel blocks across a face: few enough that no feature survives
STRONG = 0.60        # score from which a face of any size is kept
SMALL_PX = 100      # below this width a face only needs SCORE+0.05
SCORE = 0.30        # low on purpose: over-blur is better than missing a face

# Strict allowlists of FFmpeg demuxers: never allow playlists/network/text demuxers (hls, concat, dash, sdp, tty, ...)
ALLOWED_IMG_FMTS = {"image2", "jpeg_pipe", "png_pipe", "webp_pipe", "mjpeg", "bmp_pipe", "tiff_pipe", "gif"}
ALLOWED_VID_FMTS = {"mov", "mp4", "m4a", "3gp", "3g2", "mj2", "matroska", "webm", "avi", "ogg"}
_BAD_MAGIC = (b"#extm3u", b"ffconcat", b"<?xml", b"<svg", b"<html", b"<!doctype", b"[playlist]", b"v=0\r", b"v=0\n", b"http://", b"https://", b"file://", b"rtsp://")


def _require_cv():
    if cv2 is None or np is None:
        raise RuntimeError("OpenCV/NumPy required for face censoring")


def _run(cmd, timeout=IMAGE_TIMEOUT, **kw):
    if "input" not in kw and "stdin" not in kw:
        kw["stdin"] = subprocess.DEVNULL
    return subprocess.run(cmd, check=True, capture_output=True, timeout=timeout, **kw)


def check_magic(path):
    """Fast pre-check rejecting text playlists, XML/SVG/HTML, SDP and URL references before invoking ffprobe/ffmpeg."""
    with open(path, "rb") as f:
        head = f.read(512).lstrip().lower()
    if not head:
        raise ValueError("empty media")
    for sig in _BAD_MAGIC:
        if head.startswith(sig) or (sig in (b"#extm3u", b"ffconcat") and sig in head):
            raise ValueError("disallowed media header")


def probe(path):
    ap = os.path.abspath(str(path))
    check_magic(ap)
    out = _run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
         "-print_format", "json", "-show_format", "-show_streams", "-i", ap],
        timeout=PROBE_TIMEOUT,
    ).stdout
    return json.loads(out)


def kind_of(path):
    """Returns ('image'|'video', info). Raises ValueError on disallowed formats, bombs or unreadable streams."""
    info = probe(path)
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if not vs:
        raise ValueError("no video/image stream")
    w, h = int(vs[0].get("width") or 0), int(vs[0].get("height") or 0)
    if not (0 < w <= MAX_DIM and 0 < h <= MAX_DIM and w * h <= MAX_PIXELS):
        raise ValueError("invalid media dimensions")
    fmt = (info.get("format", {}).get("format_name") or "").lower()
    tokens = {t.strip() for t in fmt.split(",") if t.strip()}
    if not tokens:
        raise ValueError("unknown format")
    if tokens <= ALLOWED_IMG_FMTS:
        return "image", info
    if tokens <= ALLOWED_VID_FMTS:
        dur = float(info["format"].get("duration") or 0)
        if dur <= 0:
            raise ValueError("unreadable duration")
        return "video", info
    raise ValueError(f"unsupported format: {fmt}")


class Faces:
    def __init__(self):
        _require_cv()
        self.det = cv2.FaceDetectorYN.create(MODEL, "", (320, 320), SCORE, 0.3, 5000)

    def find_fast(self, frame):
        """Detect on a downscaled copy; boxes mapped back to full-frame coordinates."""
        s = DET_SIDE / max(frame.shape[:2])
        if s >= 1:
            return self.find(frame)
        small = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        return [tuple(int(v / s) for v in b) for b in self.find(small)]

    def find(self, frame):
        """Detect faces; the frame is padded first so faces cut off by the border are still found."""
        h, w = frame.shape[:2]
        px, py = int(w * 0.1), int(h * 0.1)
        big = cv2.copyMakeBorder(frame, py, py, px, px, cv2.BORDER_REPLICATE)
        self.det.setInputSize((big.shape[1], big.shape[0]))
        _, f = self.det.detect(big)
        if f is None:
            return []
        # a big "face" with a weak score is almost always a floor, a wall or a pot: drop it. Small faces (crowds)
        # keep a low bar, and neighbouring frames cover a missed detection (SMOOTH).
        return [(int(r[0]) - px, int(r[1]) - py, int(r[2]), int(r[3])) for r in f
                if r[14] >= STRONG or (r[2] < SMALL_PX and r[14] >= SCORE + 0.05)]


def censor(img, box):
    H, W = img.shape[:2]
    x, y, w, h = box
    px, py = int(w * PAD), int(h * PAD)
    x0, y0, x1, y1 = max(0, x - px), max(0, y - py), min(W, x + w + px), min(H, y + h + py)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    bw, bh = x1 - x0, y1 - y0
    # coarse mosaic (about BLOCKS squares across, whatever the face size), then a strong blur over it:
    # only ~30 average colours are left, nothing to "unblur"
    sw = max(2, min(BLOCKS, bw // 4))
    sh = max(2, min(round(BLOCKS * bh / max(1, bw)), bh // 4))
    small = cv2.resize(roi, (sw, sh), interpolation=cv2.INTER_AREA)
    # smooth upscale of the tiny mosaic = a soft colour blob. As strong as a huge gaussian blur, but ~free
    soft = cv2.resize(small, (bw, bh), interpolation=cv2.INTER_LINEAR)
    k = max(3, min(bw, bh) // 5)   # box blur: same cost whatever its size (running sums)
    img[y0:y1, x0:x1] = cv2.blur(soft, (k, k), borderType=cv2.BORDER_REPLICATE)


def merge(boxes):
    """Merge overlapping (x,y,w,h) boxes into their bounding boxes so each area is censored once."""
    rects = [[x, y, x + w, y + h] for x, y, w, h in boxes]
    changed = True
    while changed:
        changed = False
        out = []
        for r in rects:
            for o in out:
                if r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3]:
                    o[0], o[1], o[2], o[3] = min(o[0], r[0]), min(o[1], r[1]), max(o[2], r[2]), max(o[3], r[3])
                    changed = True
                    break
            else:
                out.append(list(r))
        rects = out
    return [(r[0], r[1], r[2] - r[0], r[3] - r[1]) for r in rects]


# 1) square the pixels (phones/cameras can store non-square pixels: a vertical video coded as 1920x1080 + SAR),
# 2) cap the long side.
SCALE_VF = ("scale='trunc(iw*if(gt(sar,0),sar,1)/2)*2':'ih',setsar=1,"
            f"scale='if(gt(iw,ih),min({MAX_SIDE},iw),-2)':'if(gt(iw,ih),-2,min({MAX_SIDE},ih))'")


SCALE_VF_VID = ("scale='trunc(iw*if(gt(sar,0),sar,1)/2)*2':'ih',setsar=1,"
                f"scale='if(gt(iw,ih),min({VID_SIDE},iw),-2)':'if(gt(iw,ih),-2,min({VID_SIDE},ih))'")


def process_image(src, out_jpg, faces):
    _require_cv()
    ap = os.path.abspath(str(src))
    with tempfile.TemporaryDirectory() as td:
        norm = os.path.join(td, "n.png")
        _run(["ffmpeg", "-nostdin", "-y", "-protocol_whitelist", "file", "-i", ap,
              "-vf", SCALE_VF, "-frames:v", "1", "-map_metadata", "-1", norm], timeout=IMAGE_TIMEOUT)
        img = cv2.imread(norm)
        if img is None:
            raise ValueError("cannot decode image")
    boxes = faces.find(img)
    # extra passes for small / mirrored faces
    flip = cv2.flip(img, 1)
    W = img.shape[1]
    boxes += [(W - x - w, y, w, h) for x, y, w, h in faces.find(flip)]
    up = cv2.resize(img, None, fx=1.6, fy=1.6)
    boxes += [tuple(int(v / 1.6) for v in b) for b in faces.find(up)]
    faces.last = boxes
    for b in boxes:
        censor(img, b)
    cv2.imwrite(out_jpg, img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return len(boxes)


def _frames(src, W, H):
    """Decode src through the video filter into raw BGR frames (same filter for both passes, so same frame count)."""
    ap = os.path.abspath(str(src))
    max_frames = MAX_SECONDS * FPS + FPS
    p = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe", "-t", str(MAX_SECONDS),
         "-i", ap, "-vf", SCALE_VF_VID, "-r", str(FPS), "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    size = W * H * 3
    count = 0
    try:
        while count < max_frames:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            count += 1
            yield np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def process_video(src, out_mp4, faces, strip_audio=False):
    _require_cv()
    ap = os.path.abspath(str(src))
    with tempfile.TemporaryDirectory() as td:
        one = os.path.join(td, "one.png")
        _run(["ffmpeg", "-nostdin", "-y", "-protocol_whitelist", "file", "-i", ap,
              "-vf", SCALE_VF_VID, "-frames:v", "1", one], timeout=IMAGE_TIMEOUT)
        im = cv2.imread(one)
        if im is None:
            raise ValueError("cannot decode video")
        H, W = im.shape[:2]
        per = []
        for fr in _frames(ap, W, H):
            per.append(faces.find_fast(fr) if len(per) % STRIDE == 0 else None)
        n = len(per)
        if n == 0:
            raise ValueError("no frames")
        cmd = [
            "ffmpeg", "-nostdin", "-y", "-protocol_whitelist", "file,pipe",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
        ]
        if strip_audio:
            cmd += ["-map", "0:v", "-an"]
        else:
            cmd += ["-t", str(MAX_SECONDS), "-i", ap, "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-b:a", "96k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-map_metadata", "-1", os.path.abspath(str(out_mp4))]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        i = 0
        try:
            for fr in _frames(ap, W, H):
                if i >= n:
                    break
                w = SMOOTH + STRIDE - 1
                near = [b for j in range(max(0, i - w), min(n, i + w + 1)) for b in (per[j] or ())]
                for b in merge(near):
                    censor(fr, b)
                ff.stdin.write(fr.tobytes())
                i += 1
        finally:
            ff.stdin.close()
            try:
                rc = ff.wait(timeout=VIDEO_TIMEOUT)
            except subprocess.TimeoutExpired:
                ff.kill()
                ff.wait()
                raise RuntimeError("encode timed out")
        if rc != 0 or not os.path.exists(out_mp4) or os.path.getsize(out_mp4) == 0:
            raise RuntimeError("encode failed")
        return sum(len(p) for p in per if p)


def thumb_from(path, out_jpg, kind):
    _require_cv()
    if kind == "image":
        img = cv2.imread(path)
    else:
        cap = cv2.VideoCapture(path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(15, max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 1)))
        ok, img = cap.read()
        cap.release()
        if not ok:
            raise RuntimeError("thumb failed")
    h, w = img.shape[:2]
    s = 480 / max(w, h)
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    cv2.imwrite(out_jpg, img, [cv2.IMWRITE_JPEG_QUALITY, 80])


def process(src, media_base, strip_audio=False):
    """media_base: path without extension. Returns (kind, media_path, thumb_path, faces_found)."""
    kind, _ = kind_of(src)
    faces = Faces()
    if kind == "image":
        out = media_base + ".jpg"
        n = process_image(src, out, faces)
    else:
        out = media_base + ".mp4"
        n = process_video(src, out, faces, strip_audio=strip_audio)
    th = media_base + ".thumb.jpg"
    thumb_from(out, th, kind)
    return kind, out, th, n
