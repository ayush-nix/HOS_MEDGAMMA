
import { Button } from './Button';
import { Card } from './Card';
import { Input } from './Input';
import { Textarea } from './TextArea';
import { Sparkles, Upload, X } from 'lucide-react';
import { clampTextInput, validateUploadLimit } from '@/lib/utilityHelpers';
import { toast } from '@/Hooks/useToast';

interface Template {
  id: string;
  name: string;
  description: string;
}

interface PresentationFormProps {
  onGenerate: (data: { numOfSlides: number; tone: string; prompt: string; files: File[] }) => void;
  isGenerating: boolean;
  tone: string;
  promptPPT: string;
  setPromptPPT: (prompt: string) => void;
  setTemplate: (tone: string)=> void;
  numOfSlides: number;
  setNumOfSlides: (numOfSlides: number) => void;
  prompt: string;
  setPrompt: (prompt: string) => void;
  files: File[];
  setFiles: (files: File[] | ((prev: File[]) => File[])) => void;
}

const tones: Template[] = [
  { id: 'concise', name: 'Concise', description: 'Clean and simple design with focus on content' },
  {
    id: 'comprehensive',
    name: 'Comprehensive',
    description: 'Comprehensive approach to the topic',
  },
];

const PresentationForm: React.FC<PresentationFormProps> = ({
  onGenerate,
  isGenerating,
  numOfSlides,
  setPromptPPT,
  promptPPT,
  tone,
  setTemplate,
  setNumOfSlides,
  prompt,
  setPrompt,
  files,
  setFiles,
}) => {

  const MAX_TOPIC_CHARS = 120;
  const MAX_PROMPT_CHARS = 600;
  const MAX_FILE_BYTES = 25 * 1024 * 1024;
  const allowedExtensions = ['.pdf', '.txt', '.ppt', '.pptx'];

 const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFiles = Array.from(e.target.files || []);
    if (!selectedFiles.length) return;

    const allowedFiles: File[] = [];
    let hasRejected = false;
    let firstError: string | null = null;

    selectedFiles.forEach((file) => {
      const validation = validateUploadLimit(file, MAX_FILE_BYTES, allowedExtensions);
      if (!validation.valid) {
        hasRejected = true;
        if (!firstError) {
          firstError = validation.error || 'File upload not allowed.';
        }
        return;
      }
      allowedFiles.push(file);
    });

    if (hasRejected) {
      toast({
        title: 'File upload not allowed',
        description: firstError || 'File upload not allowed.',
        variant: 'destructive',
      });
      e.target.value = '';
    }

    if (!allowedFiles.length) return;
    setFiles((prev: File[]) => [...prev, ...allowedFiles]);
    e.target.value = '';
  };


  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;

    onGenerate({
      numOfSlides,
      tone,
      prompt: prompt.trim(),
      files,
    });
  };

  return (
    <Card className="p-6">
      <form onSubmit={handleSubmit}>
        <fieldset disabled={isGenerating}>
          <div className="mb-6">
            <label className="block text-md font-medium mb-2">Presentation Topic *</label>
            <Input 
              type='text'
              className="min-h-[60px] w-full overflow-x-auto"
              placeholder="Please enter the Topic for the presentation"
              value={prompt}
              onChange={(e) => setPrompt(clampTextInput(e.target.value, MAX_TOPIC_CHARS))}
              maxLength={MAX_TOPIC_CHARS}
              required
            />
            <p className="text-xs text-muted-foreground mt-1">
              {prompt.length}/{MAX_TOPIC_CHARS}
            </p>
          </div>

          <div className="mb-6">
            <label className="block text-md font-medium mb-2">
              Upload Supporting Files (Optional)
            </label>
            <div className="border-2 border-dashed border-border rounded-lg p-2">
              <input
                type="file"
                multiple
                accept=".pdf,.txt,.ppt,.pptx"
                onChange={handleFileUpload}
                className="hidden"
                id="file-upload"
              />
              <label
                htmlFor="file-upload"
                className="flex flex-col items-center justify-center cursor-pointer"
              >
                <Upload className="h-8 w-8 text-muted-foreground mb-2" />
                <span className="text-sm text-muted-foreground">Click to upload files</span>
                <span className="text-xs text-muted-foreground mt-1">
                  PDF, TXT, PPT files supported
                </span>
                <span className="text-xs text-muted-foreground mt-1">
                  Max file size: 25MB per file
                </span>
              </label>
            </div>

            {files.length > 0 && (
              <div className="mt-3 space-y-2">
                {files.map((file, index) => (
                  <div
                    key={index}
                    className="flex items-center justify-between bg-secondary p-2 rounded-md"
                  >
                    <span className="text-sm truncate">{file.name}</span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => removeFile(index)}
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="mb-4">
            <label className="block text-md font-medium mb-2">Number of Slides</label>
            <div className="flex items-center">
              <input
                type="range"
                min={3}
                max={20}
                value={numOfSlides}
                onChange={(e) => setNumOfSlides(parseInt(e.target.value))}
                className="w-full mr-4"
              />
              <span className="bg-secondary px-3 py-1 rounded-md min-w-[40px] text-center">
                {numOfSlides}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">Recommended: 10-15 slides.</p>
          </div>

          <div className="mb-6">
            <label className="block text-md font-medium mb-2">Presentation Tone</label>
            <div className="grid grid-cols-1 gap-1" >
              { tones.map((t) => (
                <div
                  key={t.id}
                  className={`border rounded-lg p-2 cursor-pointer transition-all ${
                    tone === t.id
                      ? 'border-primary bg-primary/5 ring-1 ring-primary'
                      : 'hover:border-primary/30'
                  }`}
                  onClick={() => setTemplate(t.id)}
                >
                  <div className="flex items-center justify-between mb-1">
                    <p className="font-medium text-sm">{t.name}</p>
                    <div
                      className={`w-4 h-4 rounded-full border ${
                        tone === t.id ? 'bg-primary border-primary' : 'border-muted-foreground'
                      }`}
                    >
                      {tone === t.id && (
                        <div className="w-2 h-2 bg-background rounded-full m-auto mt-1"></div>
                      )}
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{t.description}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="mb-6">
            <label className="block font-medium mb-2 text-md">Prompt for the presentation (Optional)</label>
            <Textarea
              placeholder="Please instruct the AI for any specific requirements or preferences,"
              value={promptPPT}
              onChange={(e) => setPromptPPT(clampTextInput(e.target.value, MAX_PROMPT_CHARS))}
              maxLength={MAX_PROMPT_CHARS}
              rows={4}
              className="mt-2"
            />
            <p className="text-xs text-muted-foreground mt-1 text-right">
              {promptPPT.length}/{MAX_PROMPT_CHARS}
            </p>
          </div>

          <div className="mt-8">
            <Button type="submit" className="w-full" disabled={!prompt.trim() || isGenerating}>
              {isGenerating ? (
                <div className="flex items-center animate-pulse">
                  Generating Presentation...
                </div>
              ) : (
                <div className="flex items-center">
                  <Sparkles size={16} className="mr-2" />
                  Generate Presentation
                </div>
              )}
            </Button>
          </div>
  
        </fieldset>
      </form>
    </Card>
  );
};

export default PresentationForm;
