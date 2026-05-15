'use client';

import React from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import { Button } from '@/Components/UI/Button';
import { Card, CardContent, CardHeader, CardTitle } from '@/Components/UI/Card';
import {
  ZoomIn,
  ZoomOut,
  ChevronLeft,
  ChevronRight,
  Eye,
} from 'lucide-react';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

interface PdfPreviewViewerProps {
  url: string | null;
  pageNumber: number;
  numPages: number;
  zoom: number;
  title?: string;
  error?: string | null;
  onPageChange: (page: number) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onNumPagesChange: (pages: number) => void;
  onError: (error: string) => void;
  viewerRef: React.RefObject<HTMLDivElement>;
  onMouseDown: (e: React.MouseEvent) => void;
  onMouseUp: (e: React.MouseEvent) => void;
  onMouseLeave: (e: React.MouseEvent) => void;
  onMouseMove: (e: React.MouseEvent) => void;
}

export const PdfPreviewViewer: React.FC<PdfPreviewViewerProps> = ({
  url,
  pageNumber,
  numPages,
  zoom,
  title = 'Preview',
  error,
  onPageChange,
  onZoomIn,
  onZoomOut,
  onNumPagesChange,
  onError,
  viewerRef,
  onMouseDown,
  onMouseUp,
  onMouseLeave,
  onMouseMove,
}) => {
  return (
    <Card className="flex flex-col overflow-hidden bg-gradient-to-b from-card to-card/80 border border-border/60 shadow-lg shadow-black/10 dark:shadow-black/30">
      <CardHeader className="border-b border-border/40 pb-4">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Eye className="h-5 w-5 text-army-olive" />
              {title}
            </CardTitle>
          </div>

          {/* Zoom Controls */}
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={onZoomOut}
              disabled={zoom <= 0.5}
              title="Zoom out (Ctrl + Scroll)"
            >
              <ZoomOut className="h-4 w-4" />
            </Button>
            <span className="text-sm font-medium w-12 text-center">{Math.round(zoom * 100)}%</span>
            <Button
              size="sm"
              variant="outline"
              onClick={onZoomIn}
              disabled={zoom >= 3}
              title="Zoom in (Ctrl + Scroll)"
            >
              <ZoomIn className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 flex flex-col overflow-hidden p-0">
        {/* PDF Viewer */}
        <div
          ref={viewerRef}
          className="flex-1 overflow-auto bg-slate-100 dark:bg-slate-900 relative cursor-grab active:cursor-grabbing"
          onMouseDown={onMouseDown}
          onMouseUp={onMouseUp}
          onMouseLeave={onMouseLeave}
          onMouseMove={onMouseMove}
        >
          {error && (
            <div className="flex items-center justify-center h-full">
              <div className="text-center text-destructive">
                <p className="font-semibold mb-2">Preview unavailable</p>
                <p className="text-sm">{error}</p>
              </div>
            </div>
          )}

          {!error && url && (
            <Document
              file={url}
              onLoadSuccess={({ numPages }) => onNumPagesChange(numPages)}
              onError={(error) => onError(error?.message || 'Failed to load PDF')}
              loading={<div className="flex items-center justify-center h-full">Loading...</div>}
            >
              <Page
                pageNumber={pageNumber}
                scale={zoom}
                renderTextLayer={false}
                renderAnnotationLayer={false}
              />
            </Document>
          )}

          {!url && !error && (
            <div className="flex items-center justify-center h-full text-muted-foreground">
              No PDF to preview
            </div>
          )}
        </div>

        {/* Page Navigation */}
        {numPages > 0 && (
          <div className="border-t border-border/40 bg-background/50 px-4 py-3 flex items-center justify-between">
            <Button
              size="sm"
              variant="outline"
              onClick={() => onPageChange(Math.max(1, pageNumber - 1))}
              disabled={pageNumber <= 1}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>

            <span className="text-sm text-muted-foreground">
              Page <span className="font-semibold">{pageNumber}</span> of{' '}
              <span className="font-semibold">{numPages}</span>
            </span>

            <Button
              size="sm"
              variant="outline"
              onClick={() => onPageChange(Math.min(numPages, pageNumber + 1))}
              disabled={pageNumber >= numPages}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
