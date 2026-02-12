import React, { useRef } from 'react';
import { Button } from '../Button';
import { FileText, Upload } from 'lucide-react';
import { useSidebar } from '@/contexts/SidebarContext';
import { useToast } from '@/Hooks/useToast';

interface DocumentUploadZoneProps {
  onFileUpload: (files: File[]) => void;
  disabled?: boolean;
}

const DocumentUploadZone: React.FC<DocumentUploadZoneProps> = ({
  onFileUpload,
  disabled = false,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const { toast } = useToast();


  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (disabled) return;

    const allowedExtensions = ['pdf', 'txt', 'docx', 'doc', 'pptx', 'ppt'];
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const file = files[0];
    const ext = file.name.split('.').pop()?.toLowerCase();

    if (!ext || !allowedExtensions.includes(ext)) {
      toast({
        title: 'File type not allowed',
        description: `Only ${allowedExtensions.join(', ')} files are allowed.`,
        variant: 'destructive',
      });
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      return;
    }

    onFileUpload([file]);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (disabled) return;
    const files = e.dataTransfer.files;
    if (files && files.length > 0) {
      if (files.length > 1) {
        toast({
          title: 'Only one file allowed',
          description: 'Please drop a single file at a time.',
          variant: 'destructive',
        });
        onFileUpload([files[0]]);
      } else {
        onFileUpload([files[0]]);
      }
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
  };

  const { isCollapsed } = useSidebar();

  return (
    <div
      className={`border-2 border-dashed border-primary rounded-lg p-4 text-center transition-colors ${
        disabled ? 'opacity-50 cursor-not-allowed' : 'hover:border-army-olive/50'
      }`}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
    >
      <div className="flex flex-col items-center space-y-2">
        <div className="p-2 rounded-full bg-gradient-to-r from-army-olive/10 to-army-forest/10">
          <FileText size={20} className="text-primary" />
        </div>

        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-muted-foreground">Add Documents</h3>
          <p className="text-xs text-primary">Drag & drop or click to browse (single file)</p>
          <p className="text-xs text-primary">pdf, txt, docx, doc, pptx, ppt</p>
        </div>

        <Button
          onClick={() => !disabled && fileInputRef.current?.click()}
          disabled={disabled}
          className={`bg-gradient-to-r from-army-olive to-army-forest hover:opacity-90 transition-all ${
            isCollapsed ? 'w-full' : 'w-fit text-xs px-2 py-1'
          }`}
        >
          <Upload size={10} className={`mr-1 ${!isCollapsed ? 'w-3 h-3' : ''}`} />
          Choose File
        </Button>

        <input
          type="file"
          multiple={false}
          ref={fileInputRef}
          className="hidden"
          accept=".pdf,.txt,.docx,.doc,.pptx,.ppt"
          onChange={handleFileChange}
          disabled={disabled}
        />
      </div>
    </div>
  );
};

export default DocumentUploadZone;
