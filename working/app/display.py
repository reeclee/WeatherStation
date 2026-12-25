from pathlib import Path
from PIL import Image
from inky.auto import auto

ROOT = Path(__file__).resolve().parent.parent
IMAGE_PATH = ROOT / "preview.png"


def show_image(image_path=IMAGE_PATH):
    print("Detecting Inky display...")

    inky = auto(
        ask_user=False,
        verbose=True
    )

    with Image.open(image_path) as source:
        image = source.convert("RGB")

    if image.size != (inky.width, inky.height):
        raise ValueError(
            f"Incorrect image dimensions: {image.size}"
        )

    print("Updating display...")

    inky.set_image(image, saturation=0.5)
    inky.show()

    print("Display update complete.")


if __name__ == "__main__":
    show_image()