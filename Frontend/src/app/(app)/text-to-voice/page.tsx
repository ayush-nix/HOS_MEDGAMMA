'use client';
import React, { useState, useRef } from 'react';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Button } from '@/Components/UI/Button';
import { Card } from '@/Components/UI/Card';
import { Headphones, Download, Upload, X } from 'lucide-react';
import axios from 'axios';
import { textToVoice, textToVoiceFile } from '@/lib/constants';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';
import { clampTextInput, validateUploadLimit } from '@/lib/utilityHelpers';
import { toast } from '@/Hooks/useToast';

const TextToVoice = () => {
  const MAX_TEXT_CHARS = 5000;
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const AUDIO_EXTENSIONS = ['.wav', '.mp3', '.m4a', '.ogg', '.mpeg'];
  const TEXT_FILE_EXTENSIONS = ['.txt', '.pdf', '.csv', '.doc', '.docx'];
  const [text, setText] = useState('');
  const [voice, setVoice] = useState('indian_female');
  const [voiceOption, setVoiceOption] = useState<'preset' | 'custom'>('preset');
  const [voiceFile, setVoiceFile] = useState<File | null>(null);
  const [inputMethod, setInputMethod] = useState<'text' | 'file'>('text');
  const [textFile, setTextFile] = useState<File | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);
  const textFileInputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const validation = validateUploadLimit(file, MAX_FILE_BYTES, AUDIO_EXTENSIONS);
      if (!validation.valid) {
        toast({
          title: 'File upload not allowed',
          description: validation.error || 'File upload not allowed.',
          variant: 'destructive',
        });
        if (e.target) e.target.value = '';
        return;
      }

      setVoiceFile(file);
    }
  };

  const removeVoiceFile = () => {
    setVoiceFile(null);
    if (inputRef.current) inputRef.current.value = '';
  };

  const handleTextFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const validation = validateUploadLimit(file, MAX_FILE_BYTES, TEXT_FILE_EXTENSIONS);
      if (!validation.valid) {
        toast({
          title: 'File upload not allowed',
          description: validation.error || 'File upload not allowed.',
          variant: 'destructive',
        });
        if (e.target) e.target.value = '';
        return;
      }

      setTextFile(file);
    }
  };

  const removeTextFile = () => {
    setTextFile(null);
    if (textFileInputRef.current) textFileInputRef.current.value = '';
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null); // Clear any previous errors

    // Validate input based on method
    if (inputMethod === 'text' && !text) {
      toast({
        title: 'Text required',
        description: 'Please enter text to convert.',
        variant: 'destructive',
      });
      return;
    }
    if (inputMethod === 'file' && !textFile) {
      toast({
        title: 'Text file required',
        description: 'Please upload a text file.',
        variant: 'destructive',
      });
      return;
    }

    // Validate based on voice option
    if (voiceOption === 'custom' && !voiceFile) {
      toast({
        title: 'Voice sample required',
        description: 'Please upload a voice sample or switch to preset voices.',
        variant: 'destructive',
      });
      return;
    }

    setIsProcessing(true);
    setAudioUrl(null);
    const formData = new FormData();

    // Add content based on input method
    if (inputMethod === 'text') {
      formData.append('text', text);
    } else {
      formData.append('file', textFile!);
    }

    // Add voice parameters
    if (voiceOption === 'preset') {
      formData.append('preset_speaker', voice);
    } else {
      formData.append('speaker', voiceFile!);
    }

    try {
      // Use appropriate endpoint based on input method
      const endpoint = inputMethod === 'text' ? textToVoice : textToVoiceFile;
      const response = await axios.post(endpoint, formData, {
        responseType: 'blob',
        withCredentials: true,
      });

      const audioBlob = new Blob([response.data], { type: 'audio/mpeg' });
      const url = URL.createObjectURL(audioBlob);
      setAudioUrl(url);
    } catch (err: unknown) {
      console.error('Text-to-voice conversion failed', err);
      const errorMessage = err instanceof Error ? err.message : 'Unknown error occurred';
      setError(`Failed to convert text to voice. Please try again. ${errorMessage ? `(${errorMessage})` : ''}`);
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <DashboardLayout
      title="VACHAK"
      description="Convert your text into natural-sounding speech with AI voices"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Generating Audio"
        description="Converting your text into natural-sounding speech..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-8 items-stretch min-h-[80vh] mt-8">
        <Card className="p-6 h-full">
          <form onSubmit={handleSubmit}>
            <div className="mb-10">
              <label className="block text-sm font-medium mb-2">Input Method</label>
              <div className="inline-flex mb-4 rounded-lg border border-input bg-background dark:bg-army-forest/20 overflow-hidden">
                <button
                  type="button"
                  onClick={() => setInputMethod('text')}
                  className={`${inputMethod === 'text' ? 'bg-army-olive text-white' : 'text-foreground hover:bg-muted'} px-4 py-2 text-sm font-medium transition-colors`}
                >
                  Enter Text
                </button>
                <button
                  type="button"
                  onClick={() => setInputMethod('file')}
                  className={`${inputMethod === 'file' ? 'bg-army-olive text-white' : 'text-foreground hover:bg-muted'} px-4 py-2 text-sm font-medium transition-colors`}
                >
                  Upload File
                </button>
              </div>

              {inputMethod === 'text' ? (
                <div>
                  <label className="block text-sm font-medium mb-2">Text to Convert</label>
                  <textarea
                    className="w-full h-[30dvh] max-h-[30dvh] overflow-y-auto custom-scrollbar p-4 border border-input bg-background dark:bg-army-forest/20 text-foreground rounded-lg focus:ring-2 focus:ring-army-olive focus:border-army-olive placeholder:text-muted-foreground"
                    placeholder="Enter the text you want to convert to speech..."
                    value={text}
                    onChange={(e) => setText(clampTextInput(e.target.value, MAX_TEXT_CHARS))}
                    maxLength={MAX_TEXT_CHARS}
                    required={inputMethod === 'text'}
                  />
                  <p className="text-xs text-muted-foreground text-right mt-1">
                    {text.length}/{MAX_TEXT_CHARS}
                  </p>
                </div>
              ) : (
                <div>
                  <label className="block text-sm font-medium mb-2">Upload Text/PDF File</label>
                  {!textFile ? (
                    <div className="border-2 border-dashed border-input rounded-lg p-6 text-center">
                      <Upload className="mx-auto h-8 w-8 text-muted-foreground mb-2" />
                      <p className="text-sm text-muted-foreground mb-2">
                        Upload your text file (TXT, PDF, CSV, DOC, DOCX)
                      </p>
                      <p className="text-xs text-muted-foreground mb-3">Max file size: 10MB</p>
                      <input
                        type="file"
                        accept=".txt,.pdf,.csv,.doc,.docx"
                        onChange={handleTextFileUpload}
                        className="hidden"
                        id="text-file-upload"
                        ref={textFileInputRef}
                      />
                      <label htmlFor="text-file-upload">
                        <Button type="button" variant="outline" className="cursor-pointer" onClick={() => textFileInputRef.current?.click()}>
                          Choose File
                        </Button>
                      </label>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between p-3 bg-background dark:bg-army-forest/20 border border-input rounded-lg">
                      <div className="flex items-center space-x-2">
                        <Upload className="h-4 w-4 text-army-olive" />
                        <span className="text-sm font-medium">{textFile.name}</span>
                        <span className="text-xs text-muted-foreground">
                          ({(textFile.size / 1024 / 1024).toFixed(2)} MB)
                        </span>
                      </div>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={removeTextFile}
                        className="p-1 h-8 w-8"
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="mt-8 mb-6">
              <label className="block text-sm font-medium mb-2">Voice Options</label>
              <div className="space-y-4">
                {/* Voice Type Selection */}
                <div className="inline-flex rounded-lg border border-input bg-background dark:bg-army-forest/20 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setVoiceOption('preset')}
                    className={`${voiceOption === 'preset' ? 'bg-army-olive text-white' : 'text-foreground hover:bg-muted'} px-4 py-2 text-sm font-medium transition-colors`}
                  >
                    Preset Voices
                  </button>
                  <button
                    type="button"
                    onClick={() => setVoiceOption('custom')}
                    className={`${voiceOption === 'custom' ? 'bg-army-olive text-white' : 'text-foreground hover:bg-muted'} px-4 py-2 text-sm font-medium transition-colors`}
                  >
                    Upload Voice Sample
                  </button>
                </div>

                {/* Preset Voice Selection */}
                {voiceOption === 'preset' && (
                  <select
                    className="w-full p-2 border border-input bg-background dark:bg-army-forest/20 text-foreground rounded-lg focus:ring-2 focus:ring-army-olive focus:border-army-olive"
                    value={voice}
                    onChange={(e) => setVoice(e.target.value)}
                  >
                    <option value="indian_female">Female</option>
                    <option value="indian_male">Male</option>
                  </select>
                )}

                {/* Custom Voice Upload */}
                {voiceOption === 'custom' && (
                  <div className="space-y-3">
                    {!voiceFile ? (
                      <div className="border-2 border-dashed border-input rounded-lg p-6 text-center">
                        <Upload className="mx-auto h-8 w-8 text-muted-foreground mb-2" />
                        <p className="text-sm text-muted-foreground mb-2">
                          Upload your voice sample (WAV, MP3, M4A, OGG)
                        </p>
                        <p className="text-xs text-muted-foreground mb-3">Max file size: 10MB</p>
                        <input
                          type="file"
                          accept="audio/*"
                          onChange={handleFileUpload}
                          className="hidden"
                          id="voice-upload"
                          ref={inputRef}
                        />
                        <label htmlFor="voice-upload">
                          <Button type="button" variant="outline" className="cursor-pointer" onClick={() => inputRef.current?.click()}>
                            Choose File
                          </Button>
                        </label>
                      </div>
                    ) : (
                      <div className="flex items-center justify-between p-3 bg-background dark:bg-army-forest/20 border border-input rounded-lg">
                        <div className="flex items-center space-x-2">
                          <Headphones className="h-4 w-4 text-army-olive" />
                          <span className="text-sm font-medium">{voiceFile.name}</span>
                          <span className="text-xs text-muted-foreground">
                            ({(voiceFile.size / 1024 / 1024).toFixed(2)} MB)
                          </span>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={removeVoiceFile}
                          className="p-1 h-8 w-8"
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {error && (
              <div className="mb-4 p-3 bg-destructive/10 border border-destructive/20 rounded-lg">
                <p className="text-destructive text-sm font-medium">{error}</p>
              </div>
            )}

            <div className="flex justify-between items-center">
              <div className="text-sm text-muted-foreground">
                {inputMethod === 'text' 
                  ? `Character count: ${text.length}/${MAX_TEXT_CHARS}` 
                  : textFile 
                    ? `File: ${textFile.name}` 
                    : 'No file selected'
                }
              </div>
              <Button
                type="submit"
                disabled={
                  (inputMethod === 'text' && !text) || 
                  (inputMethod === 'file' && !textFile) || 
                  isProcessing || 
                  (voiceOption === 'custom' && !voiceFile)
                }
                className="px-6"
              >
                {isProcessing ? (
                  <>
                    <span className="mr-2 animate-spin text-muted-foreground">◌</span>
                    Processing...
                  </>
                ) : (
                  <>
                    <Headphones className="mr-2 h-4 w-4" />
                    Generate Speech
                  </>
                )}
              </Button>
            </div>
          </form>
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-medium text-lg">Audio Preview</h3>
            <div className="text-sm text-muted-foreground">
              {audioUrl ? 'Ready to play' : 'No audio generated yet'}
            </div>
          </div>

          {audioUrl ? (
            <div className="flex flex-col items-center justify-center h-full space-y-4">
              <audio controls src={audioUrl} className="w-full" />
              <a href={audioUrl} download="output.wav">
                <Button variant="outline" className="w-full">
                  <Download className="mr-2 h-4 w-4" />
                  Download Audio
                </Button>
              </a>
            </div>
          ) : (
            <div className="text-center py-12 h-[90%] border border-dashed border-input rounded-lg flex flex-col items-center justify-center">
              <Headphones size={32} className="mx-auto text-muted-foreground mb-2 " />
              <p className="text-muted-foreground">Generate speech to see audio preview</p>
            </div>
          )}
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default TextToVoice;
