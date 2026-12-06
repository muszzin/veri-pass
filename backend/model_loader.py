"""Automatic downloader and path resolver for OpenCV Zoo YuNet & SFace models."""

from pathlib import Path
import httpx

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"

YUNET_FILENAME = "face_detection_yunet_2023mar.onnx"
SFACE_FILENAME = "face_recognition_sface_2021dec.onnx"

MODEL_URLS = {
    YUNET_FILENAME: [
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    ],
    SFACE_FILENAME: [
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    ],
}


def _download_with_fallback(urls: list[str], target: Path) -> None:
    tmp = target.with_suffix(".tmp")
    last_err: Exception | None = None
    for url in urls:
        try:
            print(f"Downloading {target.name} from {url}...")
            with httpx.Client(follow_redirects=True, timeout=120.0) as client:
                with client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    with open(tmp, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=65536):
                            f.write(chunk)
            if tmp.exists() and tmp.stat().st_size > 10_000:
                tmp.replace(target)
                print(f"Downloaded {target.name} ({target.stat().st_size:,} bytes)")
                return
        except Exception as exc:
            last_err = exc
            if tmp.exists():
                tmp.unlink(missing_ok=True)
    raise RuntimeError(f"Failed to download {target.name}: {last_err}")


def ensure_models(models_dir: Path = MODELS_DIR) -> tuple[Path, Path]:
    """Ensure YuNet and SFace ONNX models exist locally, downloading if absent."""
    models_dir.mkdir(parents=True, exist_ok=True)
    for filename, urls in MODEL_URLS.items():
        target = models_dir / filename
        if not target.exists() or target.stat().st_size < 10_000:
            _download_with_fallback(urls, target)
    return models_dir / YUNET_FILENAME, models_dir / SFACE_FILENAME


if __name__ == "__main__":
    yunet, sface = ensure_models()
    print(f"Models ready:\n  YuNet: {yunet}\n  SFace: {sface}")
