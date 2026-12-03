# Changelog

## 1.2.1

- Fix compare drag-and-drop when the dragged thumbnail becomes the current
  photo: remember the previous current photo as the compare anchor.
- Allow replacing A/B by dragging a filmstrip thumbnail onto the left/right
  half while compare mode is active.
- Add flag filters: all / pick / reject / unflagged, combinable with star
  filters.
- Register the app in Windows Settings > Apps (per-user).
- Add a real Inno Setup installer with optional directory, desktop shortcut,
  Add/Remove Programs entry, uninstaller, and optional file association.
- Ship under GPL-3.0 to match the PyQt5 GPL requirement.

## 1.2.0

- Drag filmstrip thumbnails onto the viewer to create/replace a two-image
  comparison.
- Add flag filters and combine them with star filters.
- Prepare public source distribution.

## 1.1.0

- Star ratings, pick/reject flags, XMP sidecars and rating filters.
- RAW+JPEG pairing and EXIF-time burst grouping.
- Synchronized two-image compare view.
- Thumbnail disk cache, neighbor prefetch, memory-tiered full-image cache.

## 1.0.0

- Initial ImageView: RAW preview-first decoding, filmstrip, EXIF/histogram,
  keyboard navigation, Recycle Bin delete, zoom/pan, Open With registration.
