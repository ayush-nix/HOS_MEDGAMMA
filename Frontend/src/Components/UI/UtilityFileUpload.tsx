import React, { useRef, useEffect } from 'react';
import { Upload, X, FileText } from 'lucide-react';
import { Button } from './Button';
import { Input } from './Input';

interface UtilityFileUploadProps {
  selectedFile: File | null;
  onFileSelect: (file: File | null) => void;
  acceptedFormats?: string;
  title?: string;
  description?: string;
}

const UtilityFileUpload: React.FC<UtilityFileUploadProps> = ({
  selectedFile,
  onFileSelect,
  acceptedFormats = '.pdf',
  title = 'Upload Document',
  description = 'Select a file to process',
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!selectedFile && fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  }, [selectedFile]);

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      onFileSelect(file);
      event.target.value = '';
    }
  };

  const removeFile = () => {
    onFileSelect(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  return (
    <div className="border-2 border-dashed border-muted-foreground/25 rounded-lg p-8 text-center space-y-4 bg-muted/30 dark:bg-army-olive/10">
      <div className="mx-auto w-16 h-16 rounded-full bg-army-olive/10 flex items-center justify-center">
        <Upload className="h-8 w-8 text-army-olive" />
      </div>
      <div className="space-y-2">
        <h3 className="text-lg font-medium">{title}</h3>
        <p className="text-sm text-muted-foreground">{description}</p>
        <p className="text-xs text-muted-foreground">Max file size: 50MB</p>
      </div>
      <div className="space-y-4">
        <Input
          id="file-upload"
          type="file"
          accept={acceptedFormats}
          onChange={handleFileChange}
          className="hidden"
          ref={fileInputRef}
        />
        <div className="flex items-center justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="text-xs"
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload size={14} className="mr-1" /> Upload File
          </Button>
          {selectedFile && (
            <div className="bg-army-olive/20 dark:bg-army-olive/30 p-2 rounded text-xs flex items-center gap-2">
              <FileText size={14} className="text-army-olive dark:text-black" />
              <span className="max-w-[200px] truncate font-medium text-foreground">
                {selectedFile.name}
              </span>
              <X
                onClick={removeFile}
                className="cursor-pointer text-red-600 dark:text-red-500 flex-shrink-0"
                size={16}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default UtilityFileUpload;
