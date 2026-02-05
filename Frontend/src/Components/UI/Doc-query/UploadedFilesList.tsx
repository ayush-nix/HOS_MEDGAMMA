import React from 'react';
import { Button } from '../Button';
import { FileText, X, Loader2, Eye } from 'lucide-react';
import { UploadedFile } from '@/lib/stores/docQueryStore';
import { URL } from '@/lib/constants';
import axios from 'axios';
import ConfirmDialog from '@/Components/UI/ConfirmDialog';

interface UploadedFilesListProps {
  files: UploadedFile[];
  onRemoveFile: (fileId: string) => void;
  onFileSelect?: (file: UploadedFile) => void;
  selectedFileId?: string;
  chatId: number;
}

const UploadedFilesList: React.FC<UploadedFilesListProps> = ({
  files,
  onRemoveFile,
  onFileSelect,
  selectedFileId,
  chatId,
}) => {
  const [confirmDialog, setConfirmDialog] = React.useState<{
    isOpen: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({
    isOpen: false,
    title: '',
    description: '',
    onConfirm: () => {},
  });

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed()) + ' ' + sizes[i];
  };

  const formatUploadTime = (date: Date): string => {
    return date.toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const handleDelete = async (id: string, name: string) => {
    setConfirmDialog({
      isOpen: true,
      title: 'Delete File',
      description: `Are you sure you want to delete "${name}"? This action cannot be undone.`,
      onConfirm: () => executeDelete(id, name),
    });
  };

  const executeDelete = async (id: string, name: string) => {
    try {
      onRemoveFile(id);
      const formData = new FormData();
      formData.append('filename', name);

      const response = await axios.post(`${URL}/api/backend/${chatId}/delete-file`, formData, {
        withCredentials: true,
      });

      console.log('Deleted from server:', response.data);
    } catch (error) {
      console.error('Failed to delete file:', error);
    }
  };

  return (
    <div className="space-y-2">
      <ConfirmDialog
        isOpen={confirmDialog.isOpen}
        onClose={() => setConfirmDialog({ ...confirmDialog, isOpen: false })}
        onConfirm={confirmDialog.onConfirm}
        title={confirmDialog.title}
        description={confirmDialog.description}
        variant="danger"
      />

      <h4 className="text-sm font-medium text-gray-700 mb-3">Uploaded Files</h4>
      {files.some(f => f.file.size === 0) && (
       <p className="text-xs text-red-500 mb-2">
      One or more files are empty or got refresehd. Please re-upload.
      </p>
      )}

      <div className="space-y-2 max-h-fit w-full max-w-xs">
        {files.filter(f => f.file.size > 0).length > 0 && files.filter(f => f.file.size > 0).map((uploadedFile) => (
          <div
            key={uploadedFile.id}
            className={`flex flex-col items-center justify-between p-1 rounded-lg border transition-colors max-w-xs w-full overflow-hidden ${
              selectedFileId === uploadedFile.id
                ? 'bg-brand-purple/10 border-brand-purple/30'
                : 'bg-muted/50 hover:bg-muted/70'
            }`}
          >
            <div className="flex gap-3 w-full min-w-0">
              <div className="flex-shrink-0 w-5 h-5 flex items-center justify-center">
                {uploadedFile.isProcessing ? (
                  <Loader2 className="h-4 w-4 text-brand-purple animate-spin" />
                ) : (
                  <FileText className="h-4 w-4 text-brand-purple" />
                )}
              </div>

              <div className="min-w-0 flex-1 overflow-hidden">
                <p className="font-medium text-sm truncate" title={uploadedFile.file.name}>
                  {uploadedFile.file.name}
                </p>
                <div className="flex items-center gap-1 text-xs text-muted-foreground">
                  <span>{formatFileSize(uploadedFile.file.size)}</span>
                  <span>• </span>
                  <span>{formatUploadTime(uploadedFile.uploadedAt)}</span>
                </div>
                {uploadedFile.isProcessing && (
                  <p className="text-xs text-popover-foreground">Processing...</p>
                )}
              </div>
            </div>

            <div className="flex gap-1 justify-end">
              {onFileSelect && uploadedFile.file.size > 0&& !uploadedFile.isProcessing && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onFileSelect(uploadedFile)}
                  className="h-8 w-8 p-0 hover:bg-brand-purple/10"
                  title="Preview file"
                >
                  <Eye className="h-3 w-3" />
                </Button>
              )}
              <Button
                variant="ghost"
                size="sm"
                onClick={() => handleDelete(uploadedFile.id, uploadedFile.file.name)}
                className="h-8 w-8 p-0 hover:bg-destructive/10 hover:text-destructive"
                title="Remove file"
              >
                <X className="h-3 w-3" />
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default UploadedFilesList;
