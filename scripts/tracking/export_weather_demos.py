"""Export four weather demos from frozen tracking outputs for presentation slides."""

import argparse
import colorsys
import json
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from tqdm import tqdm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.tracking.common import CLASS_NAMES, find_sequence_images, sha256_file
from src.tracking.evaluation import filter_evaluation_boxes

SCENES = {
    "sunny": "MVI_39271",
    "cloudy": "MVI_40701",
    "rainy": "MVI_40905",
    "night": "MVI_40792",
}
SOURCE_FPS = 25
STEP = 2
CLIP_FRAMES = 200
GIF_DURATION_MS = 80


@lru_cache(maxsize=8)
def font(size):
    """Use a readable installed font on Windows and Colab."""
    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def track_color(identity):
    """Keep a stable, bright color for an ID throughout the sequence."""
    hue = int(((identity * 0.61803398875) % 1) * 24) / 24
    rgb = colorsys.hsv_to_rgb(hue, 0.65, 1)
    return tuple(round(channel * 255) for channel in rgb)


def render(path, tracks, regions, weather, sequence, frame):
    """Render saved predictions only, masking benchmark ignore regions visually."""
    with Image.open(path) as source:
        image = source.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    for x, y, w, h in regions:
        draw.rectangle((x, y, x + w, y + h), fill=(12, 20, 30, 100))
    for row in tracks.itertuples():
        color = track_color(int(row.track_id))
        x1, y1 = max(0, row.x), max(0, row.y)
        x2, y2 = min(image.width - 1, row.x + row.w), min(
            image.height - 1, row.y + row.h
        )
        if x2 <= x1 or y2 <= y1:
            continue
        draw.rectangle((x1, y1, x2, y2), outline=color, width=2)
        label = f"{int(row.track_id)} {CLASS_NAMES[int(row.class_id)]}"
        face = font(14)
        extent = draw.textbbox((0, 0), label, font=face)
        width = extent[2] - extent[0] + 8
        left = min(x1, max(0, image.width - width))
        top = max(0, y1 - 20)
        draw.rectangle((left, top, left + width, top + 20), fill=(8, 15, 23, 220))
        draw.text((left + 4, top + 1), label, font=face, fill=color)
    # Preserve the entire source view and reserve a header outside the image.
    image = image.resize((864, 486), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (960, 540), "#101824")
    canvas.paste(image, (48, 54))
    draw = ImageDraw.Draw(canvas)
    draw.text((20, 7), weather.upper(), font=font(24), fill="#70ead5")
    draw.text(
        (180, 10), "UCMCTrack  |  E10  |  After tuning", font=font(17), fill="white"
    )
    draw.text(
        (20, 35),
        "Track ID + class  /  predictions in evaluation area",
        font=font(11),
        fill="#b5c4d3",
    )
    detail = f"{sequence}  |  frame {frame}"
    draw.text((704, 13), detail, font=font(12), fill="#d7e3ef")
    return canvas


def save_gif(frames, path, colors=128):
    """Use a shared palette to reduce color flicker and verify real-time duration."""
    samples = [
        frames[int(i)].resize((240, 135)) for i in np.linspace(0, len(frames) - 1, 16)
    ]
    sheet = Image.new("RGB", (960, 540))
    for index, sample in enumerate(samples):
        sheet.paste(sample, ((index % 4) * 240, (index // 4) * 135))
    # Reserve overlay colors so photo quantization does not turn IDs gray.
    reserved = [
        round(c * 255) for h in range(24) for c in colorsys.hsv_to_rgb(h / 24, 0.65, 1)
    ]
    reserved += [255, 255, 255, 112, 234, 213]
    palette = sheet.quantize(colors=colors - 26)
    values = palette.getpalette()
    values[3 * (colors - 26) : 3 * colors] = reserved
    palette.putpalette(values)
    indexed = [
        frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames
    ]
    indexed[0].save(
        path,
        save_all=True,
        append_images=indexed[1:],
        duration=GIF_DURATION_MS,
        loop=0,
        disposal=1,
        optimize=False,
    )
    with Image.open(path) as saved:
        duration = 0
        for index in range(saved.n_frames):
            saved.seek(index)
            duration += saved.info["duration"]
        assert saved.size == frames[0].size
        assert saved.n_frames == len(frames)
        assert duration == 8000, (path, duration)
    return dict(
        file=path.name,
        width=frames[0].width,
        height=frames[0].height,
        frames=len(frames),
        duration_ms=duration,
        fps=12.5,
        bytes=path.stat().st_size,
        sha256=sha256_file(path),
    )


def main():
    """Create independent clips, a four-panel overview, posters and a ZIP."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset", type=Path, default=ROOT / "outputs/ua_detrac/dataset_v1.1"
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=ROOT / "outputs/tracking/test_E10_singleclass_v2/run",
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "outputs/tracking/weather_demo_E10"
    )
    parser.add_argument("--quality", choices=["slide", "full"], default="slide")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = pd.read_csv(args.dataset / "metadata/sequences.csv").set_index(
        "sequence"
    )
    ignored = pd.read_csv(args.dataset / "canonical/ignored_regions.csv")
    annotated = pd.read_csv(args.dataset / "metadata/annotated_frames.csv")
    summary = json.loads((args.run / "evaluation/summary.json").read_text())
    manifest = json.loads((args.run / "run_manifest.json").read_text())
    assert manifest["status"] == "complete"
    records = []
    for weather, sequence in SCENES.items():
        info = metadata.loc[sequence]
        assert info.sence_weather == weather and info.split == "test"
        source = args.run / "tracks" / f"{sequence}.csv"
        assert sha256_file(source) == summary["prediction_checksums"][sequence]
        tracks = pd.read_csv(source)
        regions = ignored.loc[
            ignored.sequence.eq(sequence), ["x", "y", "w", "h"]
        ].to_numpy(float)
        tracks = filter_evaluation_boxes(tracks, regions, info.width, info.height)
        grouped = {int(f): part for f, part in tracks.groupby("frame_id")}
        files = find_sequence_images(args.dataset, sequence)
        start = (int(info.num_frames) - CLIP_FRAMES) // 2 + 1
        end = start + CLIP_FRAMES - 1
        assert set(range(start, end + 1)) <= set(
            annotated.loc[annotated.sequence.eq(sequence), "frame_id"]
        )
        frames = [
            render(
                files[f], grouped.get(f, tracks.iloc[:0]), regions, weather, sequence, f
            )
            for f in tqdm(range(start, end + 1, STEP), desc=weather)
        ]
        if args.quality == "slide":
            frames = [
                frame.resize((800, 450), Image.Resampling.LANCZOS) for frame in frames
            ]
        path = args.output / f"{weather}_{sequence}.gif"
        record = save_gif(frames, path, 128 if args.quality == "slide" else 256)
        frames[len(frames) // 2].save(args.output / f"{weather}_poster.png")
        records.append(
            dict(
                weather=weather,
                sequence=sequence,
                start_frame=start,
                end_frame=end,
                source_track_sha256=sha256_file(source),
                **record,
            )
        )
        print(path, record["bytes"], flush=True)
    readers = [Image.open(args.output / record["file"]) for record in records]
    overview = []
    tile_size = (480, 270) if args.quality == "slide" else (640, 360)
    for index in tqdm(range(100), desc="Four weather overview"):
        canvas = Image.new("RGB", (tile_size[0] * 2, tile_size[1] * 2))
        for tile, reader in enumerate(readers):
            reader.seek(index)
            panel = reader.convert("RGB").resize(tile_size, Image.Resampling.LANCZOS)
            canvas.paste(panel, ((tile % 2) * tile_size[0], (tile // 2) * tile_size[1]))
        overview.append(canvas)
    for reader in readers:
        reader.close()
    combined = save_gif(
        overview,
        args.output / "four_weather_overview.gif",
        128 if args.quality == "slide" else 256,
    )
    overview[len(overview) // 2].save(args.output / "four_weather_poster.png")
    payload = dict(
        source_run=str(args.run),
        source_fps=SOURCE_FPS,
        quality=args.quality,
        real_time=True,
        ignore_display="masked; same >=50% visible-union filter as evaluation",
        detector_or_tracker_rerun=False,
        clips=records,
        overview=combined,
    )
    (args.output / "manifest.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# GIF demo UCMCTrack E10 cho slide",
        "",
        "4 GIF riêng: sunny, cloudy, rainy, night; thêm GIF ghép 2×2.",
        "Mỗi GIF dài 8 giây, lặp vô hạn, 12,5 FPS, giữ tốc độ thời gian gốc 25 FPS.",
        f"GIF riêng {records[0]['width']}×{records[0]['height']}; GIF ghép {combined['width']}×{combined['height']}. PNG poster để làm ảnh tĩnh.",
        "",
        "Dùng kết quả After tuning đã lưu; không chạy lại detector/tracker.",
        "Màu cố định theo ID trong mỗi video; ID giữa các video không liên quan nhau.",
        "Vùng ignore được phủ tối; chỉ vẽ predictions qua cùng ignore filter của evaluator.",
        "Không vẽ GT, không tự nội suy bbox, không làm mượt hoặc chỉnh các ID đã xuất.",
        "Đây là ví dụ định tính được chọn để minh họa thời tiết, không phải kết quả benchmark mới.",
        "",
        "| Weather | Sequence | Frames | GIF |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r['weather']} | {r['sequence']} | {r['start_frame']}–{r['end_frame']} | {r['file']} |"
        for r in records
    ]
    lines += [
        "",
        "PowerPoint: Insert → Pictures → chọn GIF; chạy Slide Show để xem chuyển động.",
        "Google Slides: Insert → Image → Upload; chọn GIF gốc, không dùng screenshot PNG.",
        "Giữ tỷ lệ 16:9; tránh chuyển GIF thành JPG/PNG khi xuất slide.",
        "",
        "Chạy lại: python scripts/tracking/export_weather_demos.py",
    ]
    (args.output / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    bundle = args.output / "ucmc_four_weather_slide_gifs.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as zipped:
        for file in sorted(args.output.iterdir()):
            if file.is_file() and (
                file.suffix in (".gif", ".png")
                or file.name in ("README.md", "manifest.json")
            ):
                zipped.write(file, file.name)
    with zipfile.ZipFile(bundle) as zipped:
        assert zipped.testzip() is None
    print("Slide assets:", args.output, flush=True)


if __name__ == "__main__":
    main()
