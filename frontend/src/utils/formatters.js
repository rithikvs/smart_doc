export const IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp'];
export const PDF_EXTENSIONS = ['.pdf'];
export const ALLOWED_UPLOAD_EXTENSIONS = [...PDF_EXTENSIONS, ...IMAGE_EXTENSIONS];

export const MAX_IMAGE_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB
export const MAX_PDF_SIZE_BYTES = 25 * 1024 * 1024; // 25 MB

export function formatFileSize(bytes) {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const val = bytes / Math.pow(1024, i);
  return `${val.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

export function formatTimeNow() {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export function formatShortDate(dateValue) {
  if (!dateValue) return 'Today';
  return dateValue;
}

export function isPdfFilename(filename = '') {
  return filename.toLowerCase().endsWith('.pdf');
}

export function isImageFilename(filename = '') {
  const lower = filename.toLowerCase();
  return IMAGE_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export function isWordFilename(filename = '') {
  const lower = filename.toLowerCase();
  return lower.endsWith('.doc') || lower.endsWith('.docx');
}
