import { create } from 'zustand';
import axios from 'axios';
import { organizePdf } from '@/lib/constants';

const MAX_HISTORY_ENTRIES = 50;
const getHistoryLimit = (pageCount: number) => {
  if (pageCount >= 5000) return 8;
  if (pageCount >= 2000) return 12;
  if (pageCount >= 1000) return 20;
  return MAX_HISTORY_ENTRIES;
};

const arePagesEqual = (left: PdfPageInfo[], right: PdfPageInfo[]) =>
  left.length === right.length &&
  left.every((page, index) => {
    const candidate = right[index];
    return (
      page.id === candidate?.id &&
      page.originalIndex === candidate?.originalIndex &&
      page.rotation === candidate?.rotation &&
      page.sourceFileId === candidate?.sourceFileId
    );
  });

export interface PdfPageInfo {
  id: string;
  originalIndex: number;
  rotation: number;
  sourceFileId: string; // To handle pages from different files
}

export interface SourceFile {
  id: string;
  file: File;
  url: string; // ObjectURL for sharing across thumbnails
  name: string;
  pageCount: number;
}

interface OrganizeState {
  sourceFiles: Record<string, SourceFile>;
  pages: PdfPageInfo[];
  selectedIds: string[];
  history: PdfPageInfo[][];
  historyIndex: number;
  arrangementVersion: number;
  
  // Actions
  setInitialPdf: (file: File, pageCount: number) => void;
  addPdf: (file: File, pageCount: number) => void;
  movePage: (activeId: string, overId: string) => void;
  reorderPages: (newPages: PdfPageInfo[]) => void;
  deletePages: (ids: string[]) => void;
  rotatePages: (ids: string[], degrees: number) => void;
  duplicatePages: (ids: string[]) => void;
  
  // Selection
  toggleSelection: (id: string, multi?: boolean, range?: boolean) => void;
  clearSelection: () => void;
  selectAll: () => void;
  
  // History
  undo: () => void;
  redo: () => void;
  pushHistory: (newPages: PdfPageInfo[]) => void;
  
  // Export
  exportPdf: () => Promise<Blob>;
  
  reset: () => void;
}

export const useOrganizeStore = create<OrganizeState>((set, get) => ({
  sourceFiles: {},
  pages: [],
  selectedIds: [],
  history: [],
  historyIndex: -1,
  arrangementVersion: 0,

  setInitialPdf: (file, pageCount) => {
    // Revoke old URLs if any (reset-like behavior)
    Object.values(get().sourceFiles).forEach(sf => URL.revokeObjectURL(sf.url));

    const fileId = crypto.randomUUID();
    const url = URL.createObjectURL(file);
    const initialPages: PdfPageInfo[] = Array.from({ length: pageCount }, (_, i) => ({
      id: crypto.randomUUID(),
      originalIndex: i,
      rotation: 0,
      sourceFileId: fileId,
    }));

    set({
      sourceFiles: { [fileId]: { id: fileId, file, url, name: file.name, pageCount } },
      pages: initialPages,
      history: [initialPages],
      historyIndex: 0,
      selectedIds: [],
      arrangementVersion: 1,
    });
  },

  addPdf: (file, pageCount) => {
    const fileId = crypto.randomUUID();
    const url = URL.createObjectURL(file);
    const newPages: PdfPageInfo[] = Array.from({ length: pageCount }, (_, i) => ({
      id: crypto.randomUUID(),
      originalIndex: i,
      rotation: 0,
      sourceFileId: fileId,
    }));

    const currentPages = get().pages;
    const updatedPages = [...currentPages, ...newPages];

    set((state) => ({
      sourceFiles: { 
        ...state.sourceFiles, 
        [fileId]: { id: fileId, file, url, name: file.name, pageCount } 
      },
      pages: updatedPages,
      arrangementVersion: state.arrangementVersion + 1,
    }));
    get().pushHistory(updatedPages);
  },

  movePage: (activeId: string, overId: string) => {
    const pages = [...get().pages];
    const oldIndex = pages.findIndex((p) => p.id === activeId);
    const newIndex = pages.findIndex((p) => p.id === overId);

    if (oldIndex !== -1 && newIndex !== -1) {
      const [removed] = pages.splice(oldIndex, 1);
      pages.splice(newIndex, 0, removed);
      set((state) => ({ pages, arrangementVersion: state.arrangementVersion + 1 }));
      get().pushHistory(pages);
    }
  },

  reorderPages: (newPages) => {
    if (arePagesEqual(get().pages, newPages)) return;
    set((state) => ({ pages: newPages, arrangementVersion: state.arrangementVersion + 1 }));
    get().pushHistory(newPages);
  },

  deletePages: (ids) => {
    const currentPages = get().pages;
    const currentSelection = get().selectedIds;
    const pages = currentPages.filter((p) => !ids.includes(p.id));
    const selectedIds = currentSelection.filter((id) => !ids.includes(id));

    let nextSelection = selectedIds;

    if (nextSelection.length === 0 && currentSelection.length > 0) {
      const anchorId = currentSelection[currentSelection.length - 1];
      const anchorIndex = currentPages.findIndex((page) => page.id === anchorId);

      if (anchorIndex !== -1) {
        const replacement =
          currentPages
            .slice(0, anchorIndex)
            .reverse()
            .find((page) => !ids.includes(page.id)) ??
          currentPages
            .slice(anchorIndex + 1)
            .find((page) => !ids.includes(page.id));

        if (replacement) {
          nextSelection = [replacement.id];
        }
      }
    }

    set((state) => ({ pages, selectedIds: nextSelection, arrangementVersion: state.arrangementVersion + 1 }));
    get().pushHistory(pages);
  },

  rotatePages: (ids, degrees) => {
    const pages = get().pages.map((p) => 
      ids.includes(p.id) ? { ...p, rotation: (p.rotation + degrees) % 360 } : p
    );
    set((state) => ({ pages, arrangementVersion: state.arrangementVersion + 1 }));
    get().pushHistory(pages);
  },

  duplicatePages: (ids) => {
    const currentPages = get().pages;
    const itemsToDuplicate = currentPages.filter(p => ids.includes(p.id));
    
    let lastIndex = -1;
    ids.forEach(id => {
        const idx = currentPages.findIndex(p => p.id === id);
        if (idx > lastIndex) lastIndex = idx;
    });

    const duplicates = itemsToDuplicate.map(p => ({ ...p, id: crypto.randomUUID() }));
    const updatedPages = [...currentPages];
    updatedPages.splice(lastIndex + 1, 0, ...duplicates);

    set((state) => ({ pages: updatedPages, arrangementVersion: state.arrangementVersion + 1 }));
    get().pushHistory(updatedPages);
  },

  toggleSelection: (id, multi, range) => {
    set((state) => {
      if (range && state.selectedIds.length > 0) {
        const lastSelectedId = state.selectedIds[state.selectedIds.length - 1];
        const lastIdx = state.pages.findIndex(p => p.id === lastSelectedId);
        const currIdx = state.pages.findIndex(p => p.id === id);
        
        const start = Math.min(lastIdx, currIdx);
        const end = Math.max(lastIdx, currIdx);
        
        const rangeIds = state.pages.slice(start, end + 1).map(p => p.id);
        const newSelection = Array.from(new Set([...state.selectedIds, ...rangeIds]));
        return { selectedIds: newSelection };
      }
      
      if (multi) {
        const isSelected = state.selectedIds.includes(id);
        return {
          selectedIds: isSelected 
            ? state.selectedIds.filter(i => i !== id)
            : [...state.selectedIds, id]
        };
      }
      
      return { selectedIds: [id] };
    });
  },

  clearSelection: () => set({ selectedIds: [] }),
  selectAll: () => set((state) => ({ selectedIds: state.pages.map(p => p.id) })),

  undo: () => {
    const { historyIndex, history } = get();
    if (historyIndex > 0) {
      set((state) => ({ 
        historyIndex: historyIndex - 1,
        pages: history[historyIndex - 1],
        arrangementVersion: state.arrangementVersion + 1,
      }));
    }
  },

  redo: () => {
    const { historyIndex, history } = get();
    if (historyIndex < history.length - 1) {
      set((state) => ({ 
        historyIndex: historyIndex + 1,
        pages: history[historyIndex + 1],
        arrangementVersion: state.arrangementVersion + 1,
      }));
    }
  },

  pushHistory: (newPages) => {
    set((state) => {
      const snapshot = [...newPages];
      const newHistory = state.history.slice(0, state.historyIndex + 1);
      const lastEntry = newHistory[newHistory.length - 1];

      if (lastEntry && arePagesEqual(lastEntry, snapshot)) {
        return state;
      }

      const nextHistory = [...newHistory, snapshot];
      const historyLimit = getHistoryLimit(snapshot.length);
      const trimmedHistory =
        nextHistory.length > historyLimit
          ? nextHistory.slice(nextHistory.length - historyLimit)
          : nextHistory;

      return {
        history: trimmedHistory,
        historyIndex: trimmedHistory.length - 1
      };
    });
  },

  exportPdf: async () => {
    const { pages, sourceFiles } = get();
    if (pages.length === 0) throw new Error('No pages to export');

    const formData = new FormData();
    const sourceFileIds = Array.from(new Set(pages.map((page) => page.sourceFileId))).filter(
      (id) => !!sourceFiles[id]
    );
    const sourceFileIndexMap = new Map(sourceFileIds.map((id, index) => [id, index]));
    
    // Add all unique source files to the form
    sourceFileIds.forEach((id) => {
      formData.append('files', sourceFiles[id].file);
    });

    // Instructions tell the backend how to build the result
    const instructions = pages.map((p) => ({
      fileIdx: sourceFileIndexMap.get(p.sourceFileId) ?? -1,
      pageIdx: p.originalIndex,
      rotation: p.rotation,
    }));

    if (instructions.some(i => i.fileIdx === -1)) {
      throw new Error('One or more pages reference a missing source file. Please re-upload and try again.');
    }

    formData.append('instructions', JSON.stringify(instructions));

    try {
      const response = await axios.post(organizePdf, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      // Check if the response is actually a JSON error
      if (response.data.type === 'application/json') {
        const text = await response.data.text();
        const json = JSON.parse(text);
        throw new Error(json.error || 'Server error');
      }

      // Ensure the return is explicitly labeled as PDF with a filename hint
      return new File([response.data], 'organized.pdf', { type: 'application/pdf' });
    } catch (err: unknown) {
      console.error('Export failed:', err);
      if (axios.isAxiosError(err) && err.response?.data instanceof Blob && err.response.data.type === 'application/json') {
        const text = await err.response.data.text();
        try {
          const json = JSON.parse(text) as { error?: string };
          throw new Error(json.error || 'Export failed');
        } catch {}
      }
      throw err;
    }
  },

  reset: () => {
    const { sourceFiles } = get();
    Object.values(sourceFiles).forEach(sf => URL.revokeObjectURL(sf.url));
    set({
      sourceFiles: {},
      pages: [],
      selectedIds: [],
      history: [],
      historyIndex: -1,
      arrangementVersion: 0,
    });
  },
}));
