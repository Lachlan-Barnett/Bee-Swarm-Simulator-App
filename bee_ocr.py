import asyncio

from PIL import Image

try:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
except ImportError:
    OcrEngine = None


class OcrUnavailable(Exception):
    pass


class Line:
    def __init__(self, text, words):
        self.text = text
        self.words = words
        self.box = (min(w[1] for w in words), min(w[2] for w in words),
                    max(w[3] for w in words), max(w[4] for w in words))

    @property
    def height(self):
        return self.box[3] - self.box[1]


def _bitmap(image):
    r, g, b, a = image.convert("RGBA").split()
    writer = DataWriter()
    writer.write_bytes(Image.merge("RGBA", (b, g, r, a)).tobytes())
    return SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                   image.width, image.height)


async def _recognise(image):
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise OcrUnavailable("Windows has no OCR language installed -- add English in Settings > Time & Language.")
    return await engine.recognize_async(_bitmap(image))


def read_lines(image, zoom=1, offset=(0, 0)):
    if OcrEngine is None:
        raise OcrUnavailable("Windows OCR isn't available -- pip install winrt-Windows.Media.Ocr")
    if zoom != 1:
        image = image.resize((image.width * zoom, image.height * zoom), Image.LANCZOS)
    result = asyncio.run(_recognise(image))
    lines = []
    for line in result.lines:
        words = []
        for word in line.words:
            rect = word.bounding_rect
            words.append((word.text, offset[0] + rect.x / zoom, offset[1] + rect.y / zoom,
                          offset[0] + (rect.x + rect.width) / zoom, offset[1] + (rect.y + rect.height) / zoom))
        if words:
            lines.append(Line(line.text, words))
    return lines
