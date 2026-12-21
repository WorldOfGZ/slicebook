import { ApiFailure } from '@/api/client';

/** The same limit as the server. */
const LONGEST = 2560;
const QUALITY = 0.9;

/**
 * Draw the photo again, smaller, before it is sent. Only the picture is left: its position, its
 * date and the name of the phone never leave this device. The server checks again.
 */
export async function redraw(file: Blob): Promise<Blob> {
  let picture: ImageBitmap;
  try {
    picture = await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch (cause) {
    throw new ApiFailure('unreadable_photo', String(cause));
  }
  const scale = Math.min(1, LONGEST / Math.max(picture.width, picture.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(picture.width * scale);
  canvas.height = Math.round(picture.height * scale);
  const context = canvas.getContext('2d');
  if (context) {
    // What is transparent would turn black.
    context.fillStyle = 'white';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(picture, 0, 0, canvas.width, canvas.height);
  }
  picture.close();
  const drawn = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', QUALITY));
  if (!context || !drawn) throw new ApiFailure('unreadable_photo', 'The browser cannot draw it');
  return drawn;
}
