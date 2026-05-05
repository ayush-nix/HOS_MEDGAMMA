'use client';

import React, { useEffect, useRef, useState } from 'react';
import { useOrganizeStore } from '@/Hooks/useOrganizeStore';
import { Page, pdfjs } from 'react-pdf';
import * as pdfjsLib from 'pdfjs-dist';
import type { PDFDocumentProxy, PDFDocumentLoadingTask } from 'pdfjs-dist';
import { RotateCw, Trash2, CheckCircle2, Loader2 } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { cn } from '@/lib/utils';
import { Button } from '@/Components/UI/Button';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';
pdfjsLib.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

const PageGrid = () => {
  const {
    pages,
    sourceFiles,
    selectedIds,
    toggleSelection,
    movePage,
    rotatePages,
    deletePages
  } = useOrganizeStore();

  const [draggedId, setDraggedId] = useState<string | null>(null);

  const docsRef = useRef<Record<string, PDFDocumentProxy>>({});
  const loadingRef = useRef<Map<string, PDFDocumentLoadingTask>>(new Map());
  const sourceFilesRef = useRef(sourceFiles);
  sourceFilesRef.current = sourceFiles;
  const [, forceRerender] = useState(0);

  useEffect(() => {
    Object.values(sourceFiles).forEach((sf) => {
      if (docsRef.current[sf.id] || loadingRef.current.has(sf.id)) return;
      const task = pdfjsLib.getDocument(sf.url);
      loadingRef.current.set(sf.id, task);
      task.promise
        .then((pdf) => {
          if (loadingRef.current.get(sf.id) !== task) {
            pdf.destroy().catch(() => {});
            return;
          }
          loadingRef.current.delete(sf.id);
          if (!sourceFilesRef.current[sf.id]) {
            pdf.destroy().catch(() => {});
            return;
          }
          docsRef.current[sf.id] = pdf;
          forceRerender((v) => v + 1);
        })
        .catch((err) => {
          if (loadingRef.current.get(sf.id) === task) {
            loadingRef.current.delete(sf.id);
            console.error('Failed to load PDF for thumbnail grid:', err);
          }
        });
    });

    Object.keys(docsRef.current).forEach((id) => {
      if (!sourceFiles[id]) {
        docsRef.current[id].destroy().catch(() => {});
        delete docsRef.current[id];
      }
    });

    Array.from(loadingRef.current.entries()).forEach(([id, task]) => {
      if (!sourceFiles[id]) {
        task.destroy().catch(() => {});
        loadingRef.current.delete(id);
      }
    });
  }, [sourceFiles]);

  useEffect(() => {
    return () => {
      Object.values(docsRef.current).forEach((d) => {
        d.destroy().catch(() => {});
      });
      loadingRef.current.forEach((t) => {
        t.destroy().catch(() => {});
      });
      docsRef.current = {};
      loadingRef.current = new Map();
    };
  }, []);

  const handleDragStart = (e: React.DragEvent<HTMLDivElement>, id: string) => {
    setDraggedId(id);
    e.dataTransfer.setData('text/plain', id);
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>, targetId: string) => {
    e.preventDefault();
    const sourceId = e.dataTransfer.getData('text/plain');
    if (sourceId && sourceId !== targetId) {
      movePage(sourceId, targetId);
    }
    setDraggedId(null);
  };

  if (pages.length === 0) {
    return null;
  }

  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 mt-4">
      <AnimatePresence>
        {pages.map((page, index) => {
          const sourceFile = sourceFiles[page.sourceFileId];
          const isSelected = selectedIds.includes(page.id);
          const isDragging = draggedId === page.id;

          if (!sourceFile) return null;

          const pdfDoc = docsRef.current[page.sourceFileId];

          return (
            <motion.div
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.5 }}
              key={page.id}
              draggable
              onDragStartCapture={(e: React.DragEvent<HTMLDivElement>) => handleDragStart(e, page.id)}
              onDragOver={handleDragOver}
              onDrop={(e: React.DragEvent<HTMLDivElement>) => handleDrop(e, page.id)}
              onDragEnd={() => setDraggedId(null)}
              onClick={(e: React.MouseEvent<HTMLDivElement>) => {
                const multi = e.shiftKey || e.ctrlKey || e.metaKey;
                toggleSelection(page.id, multi, e.shiftKey);
              }}
              className={cn(
                "group relative flex cursor-grab flex-col items-center justify-center rounded-xl border bg-white p-2 shadow-sm transition-all focus:outline-none active:cursor-grabbing",
                isSelected
                  ? "border-army-olive ring-2 ring-army-olive/50"
                  : "border-border/50 hover:border-army-olive/50",
                isDragging ? "opacity-30 border-dashed" : "opacity-100"
              )}
            >
              {isSelected && (
                <div className="absolute left-2 top-2 z-10 flex h-5 w-5 items-center justify-center rounded-full bg-army-olive text-white shadow-sm">
                  <CheckCircle2 className="h-3 w-3" />
                </div>
              )}

              <div className="relative mb-2 flex aspect-[1/1.414] w-full items-center justify-center overflow-hidden rounded-lg bg-gray-50/50">
                {pdfDoc ? (
                  <Page
                    pdf={pdfDoc}
                    pageNumber={page.originalIndex + 1}
                    scale={0.25}
                    rotate={page.rotation}
                    renderTextLayer={false}
                    renderAnnotationLayer={false}
                    loading={<Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />}
                  />
                ) : (
                  <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                )}

                <div className="absolute inset-0 flex items-center justify-center gap-2 bg-black/40 opacity-0 backdrop-blur-[1px] transition-opacity group-hover:opacity-100">
                  <Button
                    size="icon"
                    variant="secondary"
                    className="h-8 w-8 rounded-full shadow-lg"
                    onClick={(e) => {
                      e.stopPropagation();
                      rotatePages([page.id], 90);
                    }}
                  >
                    <RotateCw className="h-4 w-4" />
                  </Button>
                  <Button
                    size="icon"
                    variant="destructive"
                    className="h-8 w-8 rounded-full shadow-lg"
                    onClick={(e) => {
                      e.stopPropagation();
                      deletePages([page.id]);
                    }}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>

              <div className="flex w-full items-center justify-between px-1">
                <span className="text-xs font-medium text-muted-foreground">
                  {index + 1}
                </span>
                <span className="truncate text-[10px] text-muted-foreground/60 max-w-[60px]" title={sourceFile.name}>
                  {sourceFile.name}
                </span>
              </div>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
};

export default PageGrid;
