/**
 * Shared types for utility services
 */

export interface DragState {
  active: boolean;
  startX: number;
  startY: number;
  scrollLeft: number;
  scrollTop: number;
}

export interface PdfPreviewState {
  numPages: number;
  pageNumber: number;
  zoom: number;
  error: string | null;
}
