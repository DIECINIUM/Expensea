const MAX_OCR_TEXT_LENGTH = 8_000;

function normalizeOcrText(value: string): string {
  return value.replace(/\s+/g, ' ').trim();
}

interface DetectedTextBlock {
  readonly rawValue: string;
}

interface TextDetectorInstance {
  detect(image: ImageBitmapSource): Promise<DetectedTextBlock[]>;
}

interface TextDetectorConstructor {
  new (): TextDetectorInstance;
}

export async function extractTextFromImage(file: File): Promise<string> {
  const Detector = (globalThis as { TextDetector?: TextDetectorConstructor })
    .TextDetector;
  if (typeof Detector !== 'function') {
    throw new Error('OCR_UNSUPPORTED');
  }
  const bitmap = await createImageBitmap(file);
  try {
    const result = await new Detector().detect(bitmap);
    const text = normalizeOcrText(
      result
        .map((item) => item.rawValue)
        .filter((value) => value.length > 0)
        .join(' '),
    );
    if (!text) {
      throw new Error('OCR_EMPTY_TEXT');
    }
    return text.slice(0, MAX_OCR_TEXT_LENGTH);
  } finally {
    bitmap.close();
  }
}
