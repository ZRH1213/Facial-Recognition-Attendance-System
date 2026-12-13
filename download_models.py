"""Download pinned OpenCV Zoo weights; run before starting the API."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "models"
BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        f"{BASE}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{BASE}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def main() -> None:
    DEST.mkdir(exist_ok=True)
    for name, (url, expected) in MODELS.items():
        target = DEST / name
        if target.exists() and sha256(target.read_bytes()).hexdigest() == expected:
            print(f"OK: {name}")
            continue
        print(f"Downloading {name} ...")
        temporary = target.with_suffix(".part")
        try:
            with urlopen(url, timeout=120) as source, temporary.open("wb") as out:
                while chunk := source.read(1024 * 1024):
                    out.write(chunk)
            actual = sha256(temporary.read_bytes()).hexdigest()
            if actual != expected:
                raise RuntimeError(f"SHA-256 mismatch for {name}: {actual}")
            temporary.replace(target)
            print(f"Verified: {name}")
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
