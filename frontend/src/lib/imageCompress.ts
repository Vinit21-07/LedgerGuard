export const IMAGE_COMPRESS_LIMIT_BYTES = 4 * 1024 * 1024; // 4 MB

export interface CompressImageResult {
  file: File;
  compressed: boolean;
  originalSize: number;
  finalSize: number;
  width: number;
  height: number;
}

function isCompressibleImage(file: File): boolean {
  const mime = (file.type || "").toLowerCase();
  if (
    mime === "image/jpeg" ||
    mime === "image/jpg" ||
    mime === "image/png" ||
    mime === "image/webp"
  ) {
    return true;
  }
  const lower = file.name.toLowerCase();
  return (
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg") ||
    lower.endsWith(".png") ||
    lower.endsWith(".webp")
  );
}

function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not decode image for compression."));
    };
    img.src = url;
  });
}

function canvasToBlob(
  canvas: HTMLCanvasElement,
  mimeType: string,
  quality: number
): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), mimeType, quality);
  });
}

function toJpgFilename(name: string): string {
  const base = name.replace(/\.(png|jpe?g|webp)$/i, "");
  return `${base || "image"}.jpg`;
}

/**
 * Compress large JPG/PNG images in the browser to fit within maxBytes (default 4 MB)
 * while keeping text crisp and readable.
 * - Uses high-resolution canvas scaling (starts at full resolution or <= 2800px max edge).
 * - Fills white background before encoding JPEG so transparent PNG text stays readable.
 * - Steps quality down gently (0.90 -> 0.55) before reducing dimensions further.
 */
export async function compressImageIfNeeded(
  file: File,
  maxBytes: number = IMAGE_COMPRESS_LIMIT_BYTES
): Promise<CompressImageResult> {
  const originalSize = file.size;
  if (!isCompressibleImage(file)) {
    return {
      file,
      compressed: false,
      originalSize,
      finalSize: originalSize,
      width: 0,
      height: 0,
    };
  }

  const img = await loadImage(file);
  if (originalSize <= maxBytes) {
    return {
      file,
      compressed: false,
      originalSize,
      finalSize: originalSize,
      width: img.naturalWidth,
      height: img.naturalHeight,
    };
  }

  // Keep text readable: try JPEG encoding at high quality first, then gently resize.
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Browser canvas is unavailable for image compression.");
  }

  const qualities = [0.9, 0.82, 0.74, 0.66, 0.58];
  const maxEdges = [2800, 2400, 2000, 1600, 1280];

  for (const maxEdge of maxEdges) {
    const longest = Math.max(img.naturalWidth, img.naturalHeight);
    const scale = longest > maxEdge ? maxEdge / longest : 1;
    const width = Math.max(1, Math.round(img.naturalWidth * scale));
    const height = Math.max(1, Math.round(img.naturalHeight * scale));

    canvas.width = width;
    canvas.height = height;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, 0, 0, width, height);

    for (const quality of qualities) {
      const blob = await canvasToBlob(canvas, "image/jpeg", quality);
      if (blob && blob.size <= maxBytes) {
        const compressedFile = new File([blob], toJpgFilename(file.name), {
          type: "image/jpeg",
          lastModified: Date.now(),
        });
        return {
          file: compressedFile,
          compressed: true,
          originalSize,
          finalSize: compressedFile.size,
          width,
          height,
        };
      }
    }
  }

  throw new Error(
    "Image is still larger than 4 MB after compression. Please crop it or upload a smaller photo/PDF."
  );
}
