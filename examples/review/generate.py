"""Generate a one-second lossless, silent review fixture in the current directory."""

import subprocess

from PIL import Image, ImageDraw


def generate(path):
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "320x180",
        "-r",
        "30",
        "-i",
        "pipe:0",
        "-c:v",
        "ffv1",
        str(path),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as writer:
        for n in range(30):
            image = Image.new("RGB", (320, 180), "#212131")
            if 6 <= n < 24:
                offset = {6: 42, 7: 28}.get(n, 0)
                ImageDraw.Draw(image).text(
                    (130, 65 + offset), "Demo-42", fill="white", font_size=14
                )
            writer.stdin.write(image.tobytes())
    if writer.returncode:
        raise RuntimeError("Could not write synthetic clip. Choose a fresh directory.")


if __name__ == "__main__":
    generate("popup.mkv")
