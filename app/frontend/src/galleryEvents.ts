const galleryChangedEvent = 'mojing:gallery-changed';

export function notifyGalleryChanged() {
  window.dispatchEvent(new CustomEvent(galleryChangedEvent));
}

export function subscribeGalleryChanged(listener: () => void) {
  window.addEventListener(galleryChangedEvent, listener);
  return () => window.removeEventListener(galleryChangedEvent, listener);
}
